#!/usr/bin/env python3
"""Check a GitHub release against a locally approved contract."""

import argparse
import json
import re
import signal
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

API = "https://api.github.com/repos/"
SHA = r"[0-9a-f]{40}"
DIGEST = r"sha256:[0-9a-f]{64}"
LIMIT = 2_000_000


class NoRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def deadline_expired(_signum, _frame):
    raise ValueError("The release check exceeded its 45-second time limit.")


def read_contract(path):
    contract = json.loads(path.read_text())
    if not isinstance(contract, dict):
        raise ValueError("Contract must be a JSON object.")
    repo, tag, sha, assets = [
        contract.get(key) for key in ("repository", "tag", "commit", "assets")
    ]
    if not isinstance(repo, str) or not re.fullmatch(r"[A-Za-z0-9][\w-]*/[A-Za-z0-9_.-]+", repo, flags=re.ASCII):
        raise ValueError("repository must be an owner/name pair.")
    if repo.rsplit("/", 1)[1] in {".", ".."}:
        raise ValueError("Invalid repository name.")
    if not isinstance(tag, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._/+\-]{0,127}", tag):
        raise ValueError("tag must contain 1–128 supported characters.")
    if not isinstance(sha, str) or not re.fullmatch(SHA, sha):
        raise ValueError("commit must be a full lowercase Git SHA.")
    if not isinstance(assets, dict) or not 1 <= len(assets) <= 40:
        raise ValueError("Name between 1 and 40 required assets.")
    for name, digest in assets.items():
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._+\-]{0,179}", name):
            raise ValueError("Invalid asset name.")
        if digest is not None and (not isinstance(digest, str) or not re.fullmatch(DIGEST, digest)):
            raise ValueError("Asset values must be a SHA-256 digest or null.")
    return repo, tag, sha, assets


def fetch_json(url, trace):
    opener = build_opener(NoRedirects())
    request = Request(url, headers={"Accept": "application/vnd.github+json",
                                    "User-Agent": "release-watch/0.1"})
    for attempt in range(1, 4):
        status = None
        try:
            with opener.open(request, timeout=5) as response:
                status = response.status
                body = response.read(LIMIT + 1)
                event = {"action": "github_get", "url": url, "status": status, "attempt": attempt}
                if len(body) > LIMIT:
                    trace.append({**event, "decision": "stop", "reason": "response_too_large"})
                    raise ValueError("GitHub response exceeds the configured size limit.")
                try:
                    data = json.loads(body)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    trace.append({**event, "decision": "stop", "reason": "invalid_json"})
                    raise ValueError("GitHub response was not valid JSON.") from None
                trace.append(event)
                return data
        except HTTPError as error:
            status = error.code
            retry = status in {500, 502, 503, 504} and error.headers.get("Retry-After") is None
            error.close()
        except (URLError, TimeoutError):
            retry = True
        trace.append({"action": "github_get", "url": url, "status": status,
                      "attempt": attempt, "decision": "retry" if retry and attempt < 3 else "stop"})
        if not retry or attempt == 3:
            raise ValueError("GitHub API request could not be verified.")
        time.sleep(attempt)


def compare_release(contract, trace):
    repo, tag, expected_commit, required_assets = contract
    base = API + repo
    tag_ref = quote(tag, safe="")
    release = fetch_json(f"{base}/releases/tags/{tag_ref}", trace)
    if not isinstance(release, dict) or release.get("tag_name") != tag or release.get("draft") is not False:
        raise ValueError("GitHub did not return a matching published release.")
    commit = fetch_json(f"{base}/commits/{quote('tags/' + tag, safe='')}", trace)
    sha = commit.get("sha") if isinstance(commit, dict) else None
    if not isinstance(sha, str) or not re.fullmatch(SHA, sha):
        raise ValueError("GitHub did not return a full commit SHA for the tag.")
    records = release.get("assets")
    if not isinstance(records, list) or any(not isinstance(row, dict) for row in records):
        raise ValueError("GitHub did not return a valid release asset list.")
    observed = {row.get("name"): row for row in records}
    checks = [{"check": "tag_commit", "pass": sha == expected_commit,
               "expected": expected_commit, "observed": sha}]
    for name, expected_digest in required_assets.items():
        row = observed.get(name, {})
        uploaded = (row.get("state") == "uploaded" and
                    isinstance(row.get("size"), int) and row["size"] > 0)
        digest = row.get("digest")
        checks.append({"check": "artifact", "name": name,
                       "pass": uploaded and (expected_digest is None or digest == expected_digest),
                       "uploaded_and_nonempty": uploaded, "expected_digest": expected_digest,
                       "observed_digest": digest if isinstance(digest, str) and re.fullmatch(DIGEST, digest) else None})
    return checks


def write_report(path, report):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as output:
            temporary = Path(output.name)
            json.dump(report, output, indent=2)
            output.write("\n")
        temporary.replace(path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("contract", type=Path)
    parser.add_argument("--report", required=True, type=Path)
    args = parser.parse_args()
    if args.contract.resolve() == args.report.resolve():
        parser.error("Choose a report path separate from the contract.")

    trace = []
    report = {"started_at": utc_now(), "trace": trace}
    signal.signal(signal.SIGALRM, deadline_expired)
    signal.alarm(45)
    try:
        contract = read_contract(args.contract)
        report.update(repository=contract[0], tag=contract[1])
        trace.append({"action": "read_contract", "decision": "check_release_and_tag"})
        checks = compare_release(contract, trace)
        report["checks"] = checks
        report["result"] = "pass" if all(check["pass"] for check in checks) else "attention"
    except (OSError, ValueError) as error:
        report.update(result="unverified", error=str(error))
    except KeyboardInterrupt:
        report.update(result="stopped", error="Stopped by the operator.")
    finally:
        signal.alarm(0)
    report["finished_at"] = utc_now()
    trace.append({"action": "write_report", "decision": report["result"]})
    write_report(args.report, report)
    print(f"{report['result']}: {args.report}")
    return {"pass": 0, "attention": 2, "unverified": 3, "stopped": 130}[report["result"]]


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    raise SystemExit(main())

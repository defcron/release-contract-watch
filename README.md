# Release Contract Watch

Check a GitHub release before citing it in a change log or shipping it to customers. Supply the repository, release tag, expected commit, and required assets. One run resolves the published tag, compares the commit and artifact metadata, and writes a JSON decision with a trace of its GitHub calls.

## Run a live check

Use Python 3.10+ on macOS or Linux. No packages, credentials, or paid services are required.

```sh
python3 release_watch.py example.json --report report.json
jq '{result, checks, trace}' report.json
```

The sample checks [jq 1.8.1](https://github.com/jqlang/jq/releases/tag/jq-1.8.1), with one pinned asset digest and one required filename. The digest check compares GitHub’s reported value with the approved contract. Downloading and hashing the binary is outside this check’s scope.

Use exit code 0 to continue a release workflow. Exit code 2 means a requirement differs, 3 means evidence was unavailable, and 130 means the operator stopped the run. Send Ctrl+C or SIGTERM to stop a check. The trace records whether a request was retried and why the run stopped. The program writes the report to the path you provide.

GitHub API limits apply. The tool works with public repositories and published releases. Contact [Jeremy Carter](mailto:jeremy@jeremycarter.ca).

## Support maintenance

If this tool helps your work, you can make a one-time contribution or support ongoing maintenance through [GitHub Sponsors](https://github.com/sponsors/defcron).

[Near Miss build write-up](docs/near-miss.md)

# Agent behavior

The release watcher uses deterministic rules at runtime. Codex assisted with development. No model, chat transcript, or AI provider account is required to run the check.

The input is a locally approved JSON file. The agent validates it, queries GitHub for the published release and tag commit, retries a bounded set of transient failures, checks asset metadata, and writes a pass, attention, unverified, or stopped report.

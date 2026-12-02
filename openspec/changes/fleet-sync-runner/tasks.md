# Tasks

- [x] `--runner` fast-forwards a clean fleet clone and leaves a dirty one, and does not write the host script
- [x] `make fleet-sync-tick-runner` is the workflow's command
- [x] The workflow is dispatch-only (no `on.schedule:`, per the CI-discipline allowlist #2701) and carries the shared actor guard

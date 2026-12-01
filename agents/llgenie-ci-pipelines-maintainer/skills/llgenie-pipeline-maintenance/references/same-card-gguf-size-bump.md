# A same-card GGUF size bump is not a re-render

`ci-hf-live` on main keeps exiting 2 on `cuda/48/32` and `rocm/48/32` because DeepSeek-V4-Flash's smallest GGUF moved from 77 GB to 96 GB. Both sizes stay above the same 65 GB budget of a 48 GB card with 32 GB of RAM. The integer in `smallest GGUF is N GB` (or `smallest TensorFold MLX is N GB`) changed. The host budget did not. That is not a stale trend cell, and it is not a `make render-trend-list-matrix` job.

Measured runs: 46425682895, 46430986593, and 46462180247 (sha `51b17786170c33b47343e3cbaaa730e2a1d7f521`). Each printed the two cells, wrote `build/trend-staleness-drift.json`, and exited 2. The script's own exit for a named drift is 1. GNU make turns every failed recipe into process status 2. The workflow on main files only when that status is 1, so the filer never runs.

The step files when `build/trend-staleness-drift.json` exists. Exit 2 with no handoff is an unreadable read and stays red. A filing failure stays exit 3. A real drift still fails the read. Do not make a named drift exit 0 with no filed issue.

A host-budget change, a model add, a model drop, or a row that starts or stops fitting is still drift, and it is still the re-render from issue #2901.

The vehicle is issue #3498 and PR #3499. Do not open a second PR. Do not tick an acceptance box. Do not merge a red or queued head. Do not push main. `ci-hf-live` runs on merge to main, so a green unit job on the pull request does not prove the live Hub step.

The planner does not load this skill. The same dispatch rule is `agents/llgenie-planner/skills/llgenie-bot-orchestration/references/same-card-gguf-size-bump.md`. A later fleet sync from main drops a host-only edit, so both copies live in the tree.

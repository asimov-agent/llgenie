# A same-card GGUF size bump is not a re-render

When `ci-hf-live` names `cuda/48/32` and `rocm/48/32` only because `smallest GGUF is N GB` (or `smallest TensorFold MLX is N GB`) changed and the host budget stayed the same, do not dispatch `make render-trend-list-matrix`. Measured shape: 77 GB then 96 GB against the same 65 GB budget, runs 46425682895, 46430986593, and 46462180247.

The script exits 1 and writes `build/trend-staleness-drift.json`. GNU make then exits 2. The step files when that file exists. Exit 2 with no handoff is an unreadable read and stays red. A filing failure stays exit 3. A host-budget change, a model add, a model drop, or a fit flip is still drift (issue #2901).

The vehicle is issue #3498 and PR #3499. Do not open a second PR. Do not tick an acceptance box. Do not merge. Do not push main. A green unit job does not prove `ci-hf-live`, because that workflow runs on merge to main.

The pipeline copy of this rule is `agents/llgenie-ci-pipelines-maintainer/skills/llgenie-pipeline-maintenance/references/same-card-gguf-size-bump.md`. The planner does not load that skill, so this file is the copy the cron reads. A later fleet sync from main drops a host-only edit, so both copies live in the tree.

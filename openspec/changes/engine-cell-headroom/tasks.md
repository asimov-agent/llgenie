# Tasks: engine-cell-headroom (issue #6341)

- [x] Derive each producer cell's disk floor from the base image it pulls (`scripts/engine_cell_headroom.py`), report-only target prints, check target reddens on an undeclared base
- [x] Emit `floor_gb` + `runner` in the matrix and place the build job on the derived runner, only a label the probe observed
- [x] Report a runner-side ENOSPC in the job output as an explicit capacity finding, not an empty failed log
- [x] Route an oversized cell's LOCAL build to the docker driver (no export+load tar), keeping the
      container driver for pushed builds - the free lever, since larger hosted runners are billed even
      for public repositories
- [x] Prove it: `make check-engine-headroom rc=0`, `make engine-headroom-report rc=0`, `pytest tests/test_engine_cell_headroom.py rc=0`, `make check-workflows rc=0`
- [x] Wire the gate into the battery and classify it (`scripts/ci_unit.py`, `scripts/issue_bot_gates.py`), record the landing in `agent-wiki/`

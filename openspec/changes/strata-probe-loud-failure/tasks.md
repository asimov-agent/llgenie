# Tasks

- [x] Write the OpenSpec change (proposal, spec with Given/When/Then, this list)
- [x] Extract the probe into `strata_probe_script(src)` and the parser into `parse_strata_probe(stdout, tag)` in `tests/test_engine_version.py`
- [x] Make the stamp check first in the chain and exit 1 with `MISSING-BUILD-STAMP` when the file is absent
- [x] Add the two hermetic tests that run the exact script through `bash` in a temp directory (stamp present, stamp absent)
- [x] Record the lane in `agent-wiki/2026-12-06-strata-probe-loud-failure.md` plus its `docs/changes.d/` fragment, and regenerate `CHANGES.md`
- [x] Prove locally: `pytest tests/test_engine_version.py -k "probe or strata"`, `make -s check-docs`, `make -s check-wiring`, `make -s lint`, `make -s openspec-validate NAME=strata-probe-loud-failure`, `make lane-preflight`

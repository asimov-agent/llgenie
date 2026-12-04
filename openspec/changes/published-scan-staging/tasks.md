# Tasks

- [x] Reproduce the gap on live data: `make -s security-published-reports STAGING=<scratch> REPO=asimov-agent/llgenie` then `make -s security-scan-coverage` — 19/27, eight cells `MISSING` while their publish runs still hold artifacts (issue #5866)
- [x] Bound `run_ids` by the artifact retention window (30 days) and raise the ceiling to 500 runs in `scripts/fetch_published_scans.py`
- [x] Test the walk through the fake `gh` seam: pages past the newest 60 runs, stops at the retention boundary, still names a genuinely missing cell (`tests/test_fetch_published_scans.py`)
- [x] Pin the walk bound to the publish lane's `retention-days: 30` with a test that reads `engine-build.yml`
- [x] Verified on live GitHub (REPO=asimov-agent/llgenie, head measured here): the walk now folds 23 published cells / 92 reports where it previously reached 19 — llama.cpp/rocm, llama.cpp-laurentzuijdwijk/rocm and ollama/rocm (runs 46958154405, 46958176005, 46522734583) are now inside the walk
- [x] Makefile gates run on this tree: `make lint` (LINT OK), `make openspec-validate NAME=published-scan-staging` (valid), `make changes-index` + `make check-docs` (1174 fragments index every note), `make lane-preflight`

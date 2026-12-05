# Tasks

- [x] Pin strata to a release whose engine binary answers `--help`: `v0.2.23` / `3cc9d598dcf98b7e7efd3cc706d818c97fceb292` (verified: `make -s engine-bump-plan ENGINE=strata` lists v0.2.28 as newest, and `curl` of `generate.cpp` at v0.2.28 carries the unescaped `%` help line while v0.2.23 does not).
- [x] Rewrite the install, binary, pre_launch and launch steps for the `terminal/` layout (verified: `pytest tests/test_engine_skills.py -k strata` rc=0).
- [x] Pass the AMD arch as `-DCMAKE_HIP_ARCHITECTURES=` and override `container.rocm.gpu_targets` to drop `gfx942` (verified: `pytest tests/test_engine_skills.py -k strata` rc=0).
- [x] Vendor a setup.py sibling that lives in `tools/`, and run the vendor probe with the checkout roots off `sys.path` (verified: `make -s sync-strata-models` rc=0 then `make -s check-strata-models` rc=0).
- [x] Allowlist the vendored `*_TOKEN = <int> / 1e9` arithmetic shape in `.gitleaks.toml` (issue #3530).
- [x] Regenerate the strata params and Dockerfiles: `make -s generate-engine-params ENGINE=strata` rc=0; `make -s check-engine-skill-flags` rc=0 (22 flags emitted or marked operator-only).
- [x] Record the lane in `agent-wiki/` and index it in `docs/changes.d/` (gate: `make -s check-docs`, `make -s changes-index`).
- [x] Run the hermetic gates locally on this tree: `make -s lint`, `make -s check-docs`, `make -s check-wiring`, `make -s openspec-validate NAME=strata-terminal-layout` all rc=0.
- [x] Lock the pin hold in a test and fix the fixtures that still read the root layout (verified: `pytest tests/test_engine_skills.py -k strata` rc=0; `pytest tests/test_strata_download.py -k launch_line` rc=0).

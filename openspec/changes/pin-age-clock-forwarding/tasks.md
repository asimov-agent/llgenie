# Tasks: pin-age-clock-forwarding

- [x] Forward `age_clock` from `check_committed` to `_probe` in `scripts/check_engine_pins_published.py`. (proven: `pytest tests/test_check_engine_pins_published.py -q` rc=0, 79 passed)
- [x] Add the two-clock regression control in `tests/test_check_engine_pins_published.py`. (proven: `test_the_age_census_measures_the_injected_clock_not_the_runner_day` passes; pre-fix the same fixture reds with `oldest 10d`)
- [x] Prove: `pytest tests/test_check_engine_pins_published.py -q` rc=0 at the fix head; pre-fix red line quoted. (proven: 79 passed rc=0; CI jobs 145451325597/145452161643 showed `assert 'oldest 9d' in ... oldest 10d`)
- [x] Prove: `make lane-preflight` rc=0; `make openspec-validate NAME=pin-age-clock-forwarding` rc=0. (proven: run recorded in the PR write-back)

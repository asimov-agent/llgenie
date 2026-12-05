# Tasks

- [x] Extract the #2288 live-run judgement into `_run_citation_findings` shared by both gates (verified: the issue-side controls still pass, `pytest tests/test_check_pr_acceptance.py -q` rc=0, 109 passed)
- [x] Wire the live `run_lookup`/`job_lookup` seam + `--repo`/`--gh` args into the `body` subcommand (verified: CLI controls `test_cli_body_gate_holds_on_a_failed_cited_run` reds and `test_cli_body_gate_passes_a_green_run_at_the_measured_head` greens, same run rc=0 suite)
- [x] Add the negative controls: failed-run red, green-at-head green, non-ancestor red, unreadable red, unfinished non-blocking (verified: 6 new tests in `tests/test_check_pr_acceptance.py`, 109 passed rc=0 at this head)
- [x] Document `acceptance_head_flag.py`'s run-id-only SKIP as out-of-scope with the body gate as the enforcing path (verified: docstring/line 89 already states "A marker with only a run id is left as SKIP"; the spec names the gate as the enforcing path)
- [x] Pre-push proofs: `make -s lint` rc=0 "LINT OK"; `make openspec-validate NAME=sole-vehicle-body-live-runs` rc=0; `make lane-preflight` rc=0 "preflight: OK"

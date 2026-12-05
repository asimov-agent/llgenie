## 1. Reproduce the defect from the wire

- [x] Measure the shape the issue names: issue #3422 body read 4/4 `- [x]` while its open closing PR #3434 (head `621066e9648ccab110533f2e7b3e9e40eac336cb`) had completed run `46440659548` with `linux / lint` job `142145688869` failed (`make[1]: *** [mk/security.mk:40: _secret-scan-history] Error 1`). Proven: `gh pr checks 3434 --repo asimov-agent/llgenie --json name,bucket` and `gh api repos/asimov-agent/llgenie/actions/runs/46440659548` read at this lane's start.

## 2. Write the guard in the seam

- [x] `open_closing_prs` / `head_of_pr` / `head_red_check_runs` / `assert_vehicle_green` added to `scripts/acceptance_writeback.py`; the refusal names PR, head and each red check. Proven: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_acceptance_writeback.py tests/test_review_finalize.py -q` → `48 passed in 1.97s`, rc=0 at this head.
- [x] The live `writeback` calls the guard after the #2288 run proof and before any PATCH; `review_finalize.finalize` calls it too, so every producer that ticks inherits it. Proven: the refusal test asserts `"PATCH" not in calls.read_text()` and the store body stayed byte-identical (rc=0, same run as above).

## 3. Prove the negative control

- [x] An `in_progress` check at the head does NOT fire the guard: `test_an_unjudged_head_is_not_a_red` / `test_an_in_flight_check_at_the_head_is_not_a_red` both tick and PATCH. Proven: pytest rc=0, 48 passed.
- [x] Only the newest attempt of a check name counts (`test_only_the_newest_attempt_of_a_check_decides_the_vehicle`, older `failure` id 5 vs newer `success` id 9/21). Proven: pytest rc=0.
- [x] No open closing PR means nothing to guard (`test_an_issue_with_no_open_closing_pr_has_no_vehicle_to_guard`). Proven: pytest rc=0.

## 4. Gates and documentation

- [x] `make -s lint` rc=0 on the changed files.
- [x] `make -s openspec-validate NAME=acceptance-tick-green-head` rc=0.
- [x] `make -s check-docs` rc=0 with the dated note in `agent-wiki/` + the `docs/changes.d/` index row, both naming #3528 and the PR.

## 5. Nothing else moved

- [x] No merge, no push to `main`, no tick hand-written, no gate weakened: the change adds a refusal path only; a green vehicle still ticks exactly as before (`test_finalize_lands_when_the_cited_run_is_green_at_the_judged_head` still passes untouched).

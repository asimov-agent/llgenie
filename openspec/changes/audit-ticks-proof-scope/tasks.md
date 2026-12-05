# Tasks: the tick audit reads proof tokens only from the proven marker

## 1. Spec first

- [x] OpenSpec change `audit-ticks-proof-scope` created via `make openspec-new` with
      proposal, spec delta and this checklist before any code edit.

## 2. Fix the parser

- [x] `proof_run_ids` extracts cited runs from the `(proven: ...)` marker segment,
      excluding inline-code quotes and red-labelled mentions; legacy ticks without a
      marker fall back to the whole line.
- [x] `audit` and `collect_stale` use `proof_run_ids` instead of `RUN_RE.findall(line)`;
      module docstring and `COUNTING_METHOD` state the new method.

## 3. Prove it (before push)

- [x] Regression tests added: quoted expected-output token not stale; "first red"
      narrative not stale; proven-marker citing only failures still stale; legacy
      whole-line tick still stale. Direct `proof_run_ids` assertions cover all shapes.
- [x] New tests fail on the pre-fix parser (2 failed, 8 passed) and pass after the fix
      (10 passed), `tests/test_audit_acceptance_ticks.py`.
- [x] `make -s audit-ticks` on the live corpus at the fix head reports 0 stale ticks,
      465 cited ticks, 164 superseded — issues #2665 and #3358 untouched.
- [x] `make -s lint` and `make -s check-wiring` exit 0.

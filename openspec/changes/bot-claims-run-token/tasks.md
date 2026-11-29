# Tasks

- [x] 1. Widen `CLAIM_RE` and `DEFER_RE` to one shared `[A-Za-z0-9_.-]+` `run=` token; keep `run=` optional and decimal ids valid.
- [x] 2. Emit the token verbatim in `claim_comment()`/`defer_comment()` (ValueError on anything that is not one token) and keep it a string in `claims()`/`_decide()`.
- [x] 3. Accept either shape in `run_is_live()`, its cache and its type hints; the liveness/unknown rule is unchanged. Dedupe `bot-defer` markers by token in `surface_deferrals()` so the widened `DEFER_RE` has a reader that cannot crash.
- [x] 4. Two-case regression test (decimal + `t_<id>`) over publish -> `CLAIM_RE` -> `claims()` -> `occupied()` -> `done`/TTL/run-end release, plus an injection guard; prove it REDs at `b6b404309` and GREENs after.
- [x] 5. `make test-unit`, `make check-claim-reader` and `make check-wiring` green at the changed head, no gate weakened; one atomic commit on one branch, ready for review only.

## Why

Every recurring refactoring mistake this repository makes is fixed in the lane that noticed it and then
lost. The corpus in `agent-wiki/` holds 1,282 dated landing records, but there is no page or data file
that keeps the *pattern*: which gate caught it, what the root cause was, and which guard now prevents it.
Four lanes in one sweep reddened `check-docs` for the identical reason - a census pointer re-stamped to
the main tip without re-counting - and each lane had to rediscover the cause from scratch. Karpathy's
wiki rule is that knowledge is compiled once and kept current; an error ledger is the part of that
corpus this repo does not have (issue #6551).

## What Changes

- `data/error-ledger.json` becomes the ledger of record: one row per mistake class with `id`, `gate`,
  `symptom`, `root_cause`, `guard`, `status` (`resolved` or `open`), `observed` date, and the rule that
  stops it recurring.
- `scripts/error_ledger.py` reads it and provides `report` (prints, exits 0) and `check` (fails RED on a
  missing field, an unknown status, a guard that is not a make target, an open row past the 14-day
  grace window, or a row the entity page does not carry).
- `make error-ledger-report` and `make check-error-ledger` are added to `mk/gates.mk`, wired into
  `scripts/ci_unit.py`, and `check-error-ledger` joins `FAST_GATES` so `make lane-preflight` runs it
  before every host push.
- `agent-wiki/entities/error-ledger.md` is the human-readable face of the ledger, cross-linked into the
  graph so `make wiki-graph` and `make check-wiki-graph` see it.
- Tests in `tests/test_error_ledger.py` cover the report/checked pair and each finding class.

## Impact

A recurring mistake costs one gate run instead of one lane per lane. A lane cannot merge with an
unresolved ledger entry past its grace window, and the guard a row promises must actually exist as a
make target - so the ledger cannot rot into folklore.

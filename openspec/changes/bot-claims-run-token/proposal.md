# bot-claims-run-token — proposal

Issue: [#3358](https://github.com/asimov-agent/llgenie/issues/3358)

## Why

`scripts/bot_claims.py` is the fleet's one machine-readable claim reader. Its `CLAIM_RE` accepted
only a decimal `run=` token, but the reviewer's live verdict claims carry kanban task ids
(`run=t_8d737592`). Measured at `origin/main@b6b4043090925d2132e16da9e016feda9588e539`, all 12
live verdict markers carried `run=t_<id>` and none parsed: `claims()` returned `[]`,
`occupied()` saw a free PR, and `claim_comment(..., run_id='t_8d737592')` raised
`ValueError: invalid literal for int()`. A published claim the protocol rejects is worse than no
claim: the reviewer believes the verdict is protected while the rebase reader is not.

## What Changes

- The `run=` token grammar in `CLAIM_RE` and `DEFER_RE` is widened to `[A-Za-z0-9_.-]+` and shared
  with the writers, so a decimal workflow run and a kanban `t_<id>` both parse and round-trip.
- `claim_comment()` and `defer_comment()` emit the token verbatim (with the same one-token
  restriction) instead of coercing it to `int`; `claims()` and `_decide()` keep it as a string.
- `run_is_live()` and its cache accept either shape; the liveness/unknown rule is unchanged, and
  the `is_live=` seam still proves release on run completion for both shapes.
- `scripts/rebase_bot_sweep.py::surface_deferrals()` dedupes `bot-defer` markers by comparing token
  spellings instead of `int()`, so a kanban token cannot crash the reader of a marker the widened
  `DEFER_RE` now accepts.
- A two-case regression test (decimal + `t_<id>`) REDs on the old grammar and GREENs after it;
  a second test refuses tokens that could inject a marker through `run=`.

## Not covered

- The reviewer's publication policy (#3272, #3282), rebase-bot's `occupied()` wiring, any PR
  rebase, any acceptance-tick write-back, and any merge or auto-merge arm.
- No gate is removed, renamed or weakened, and no workflow is edited.

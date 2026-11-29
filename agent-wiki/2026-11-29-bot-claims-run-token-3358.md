# Bot claims accept kanban run ids in `run=` — 2026-11-29 (issue #3358)

Measured at canonical `origin/main@b6b4043090925d2132e16da9e016feda9588e539` (AGENTS.md 109563
bytes / 1602 lines). This note records the change carried by the branch
`fix/3358-bot-claims-run-token`, which closes issue #3358.

## The defect

`scripts/bot_claims.py` is the fleet's one machine-readable claim reader. Its `CLAIM_RE` accepted a
decimal-only `run=` token, while the reviewer's live verdict claims use a kanban task id, e.g.
`<!-- bot-claim: pr-reviever 2026-11-29T17:17:33Z verdict ttl=45m run=t_8d737592 -->` (comment
`7259575162`, PR #3326). The audit counted 26 formal markers since 14:00Z, 12 verdict claims, all
12 with `run=t_<id>`: none parsed. A published verdict claim was therefore invisible to
`claims()`/`occupied()` — the exact collision #3270/#3272 were meant to prevent — and
`claim_comment(..., run_id='t_8d737592')` raised `ValueError: invalid literal for int()`.

## Negative control (before the fix)

In a fresh detached worktree at the base sha, with ONLY the new test file copied in:

- `python -m pytest tests/test_bot_claims.py -q` → **1 failed, 16 passed**; the kanban case runs
  first and fails at `claim_comment(..., run_id='t_8d737592')` with `ValueError: invalid literal
  for int() with base 10: 't_8d737592'` — the marker the reviewer actually posts cannot even be
  published through the helper at the old shape.
- Direct probe at the base tree: `claims([live_marker])` → `[]`, and `claim_comment(...,
  run_id='t_8d737592')` → `ValueError: invalid literal for int() with base 10: 't_8d737592'`.

## What changed

- `scripts/bot_claims.py`: one shared opaque token grammar, `[A-Za-z0-9_.-]+`, is used by
  `CLAIM_RE`, `DEFER_RE`, `claim_comment()` and `defer_comment()`. `run=` stays optional, so legacy
  markers without it still parse. `_run_token()` rejects anything that is not exactly one
  allowlisted token, so widening cannot inject whitespace, a second marker or a `bot-done:` line.
- `scripts/rebase_bot_sweep.py`: `surface_deferrals()` dedupes `bot-defer` markers by comparing the
  `run=` spellings as strings. The widened `DEFER_RE` would otherwise hand the sweep a kanban token
  that its old `int()` comparison crashed on; decimal dedupe is unchanged.
- `tests/test_rebase_bot_sweep.py`: a kanban-token defer marker is not reposted by the same run.
- `claim_comment()` / `defer_comment()` write the token verbatim; `claims()` and `_decide()` keep it
  as a string. Decimal run ids stay valid; kanban ids are no longer coerced into `int`.
- `run_is_live()`, its one-per-process cache and the type hints accept `int | str`. The liveness
  rule is unchanged: an unreadable run state is *unknown* and never releases a claim.
- `tests/test_bot_claims.py`: the verdict test is a two-case table (decimal `327001` and
  `t_8d737592`) covering publish → `CLAIM_RE` → `claims()` → `occupied()` → release on the
  reviewer's done marker, TTL expiry and run end; a second test refuses injection-shaped tokens.
- `docs/BOTS.md`: the marker contract now states the opaque token and names both shapes.

## Proof at the changed head

- Focused suite: `python -m pytest tests/test_bot_claims.py -q` → **17 passed**.
- Gate results and the full `make test-unit` count are recorded in the PR body and the finishing
  comment on issue #3358; no gate was removed, renamed or weakened.

## Unchanged

No workflow, no gate, no `enforce_events`, no security policy, no image pin, and no merge or
auto-merge arm. The reviewer's publication policy (#3272, #3282) and rebase-bot's `occupied()`
wiring remain their own issues; this change only makes the published marker readable.

# Claim-reader `--repo` exemption is scoped to the probe's own call (#3313)

Branch `fix/3313-claim-reader-scope`, cut from freshly fetched canonical main at
`a708c909c6fb4546dd028b6fc319fcb6a1a71d6e` (AGENTS.md 109563 b / 1602 l). The work implements
against the active `claim-lifecycle` change — the #291/#292 one-reader, one-cache, one-TTL
invariant this guard exists to protect. Closes #3313.

## What was measured

At the cut, `scripts/claim_reader_guard.py::is_claim_read` exempted a whole file whenever the
literal `"--repo"` appeared anywhere in it. On a scratch tree, the exact claim probe
`gh run view <id> --json status,conclusion` plus an unrelated `gh api ... --repo` call was judged
`[claim-reader] OK` (rc=0), while the same probe alone was `REFUSED` (rc=1). A live leg could
re-implement `bot_claims.run_is_live` next to any ordinary repo-scoped call and still pass
`make check-claim-reader`.

## What changed

`is_claim_read` now walks every probe occurrence and scopes the `--repo` exemption to the
tightest balanced argument span containing that probe (new `_probe_arg_list` helper). A `--repo`
in a different call no longer exempts the probe; a genuinely repo-scoped single call still does.
The module docstring and the constant's comment now state the scoped rule, so the docs and the
gate agree. A full-file negative-control test in `tests/test_claim_reader_guard.py` covers the
probe-plus-unrelated-`--repo` shape and keeps a no-probe control.

## Negative control

The new test was run twice in `llgenie/test:latest` with `python -m pytest --noconftest
tests/test_claim_reader_guard.py -q`: with the guard stashed back to HEAD it reported
`1 failed, 3 passed` (the unrelated-`--repo` case was judged clean); with the fix restored it
reported `4 passed`. The scratch CLI reproduction changed from rc=0 to rc=1 for the same file.

## Gates

`make check-claim-reader` rc=0, `make check-wiring` rc=0, `make check-docs` rc=0,
`make check-pr-hygiene`/`check-pr-agents-line`/`check-pr-commit-checkboxes`/`check-pr-closing`/
`check-pr-authors` rc=0. Ready for review; no hand merge and no push to main.

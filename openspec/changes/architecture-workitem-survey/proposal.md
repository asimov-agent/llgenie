# Proposal: one umbrella per architecture scan

## Why

`make check-issue-producer-survey` classifies `scripts/architecture_bot.py` as a per-scan
producer: every run that finds drift calls `gh issue create` with a title keyed on the scan
stamp, `docs(architecture): refresh docs/ARCHITECTURE.md for the tree at <stamp>`. Measured
2026-12-08 against `origin/main` `a4a50c7c5`: 45 issues match that title, all closed, and 100
issues carry an `architecture-bot` body marker. That is the #2600 storm shape: the same
condition, reported once per scan, drowning the board.

## What changes

- The architecture leg files ONE umbrella issue keyed on a class marker
  (`<!-- architecture-bot-refresh -->`) and appends one dated row per scan, each row carrying
  its own stamp marker (`<!-- architecture-bot:<stamp> -->`) so every existing read of the
  stamp still matches.
- The leg reuses `scripts/issue_batch.py` (landed for issue #6549) instead of calling
  `gh issue create`.
- `issue_batch._umbrella`/`umbrella_number` gain `allow_closed`, defaulting to `True`. The
  architecture leg passes `allow_closed=False`: its umbrella is a live work item its own PR
  closes, and re-opening a resolved issue to stack a second refresh onto it would attach a new
  PR to an issue GitHub already resolved.
- Before ticking the acceptance criteria, the publish path re-renders the prose for THIS scan
  and re-attaches the accumulated rows, so the three mirrors always describe the commit the PR
  carries (issue #2632) while the body keeps the history.
- `data/issue-producer-baseline.json` drops `scripts/architecture_bot.py`: the leg is paid off.

## Not covered

Nothing deferred: the survey already baselines `scripts/security_issues.py` on issue #6558,
which is its own lane.

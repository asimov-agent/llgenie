## Why

`make check-pr-agents-line` (issue #845) requires a bot PR body to carry exactly
`BASE: <sha> (== origin/main at open)`. When a body carries that line with a
duplicated annotation — `BASE: <sha> (== origin/main at open) (== origin/main at open)`
— the strict `BASE_LINE` regex finds no match, and the gate reports **"no `BASE:` line"**.
Measured on 2026-12-08: 13 open agent PRs were red on `check-pr-agents-line` with that
message while a `BASE:` line was plainly present in the body. The finding names the wrong
defect, so the lane fixes the wrong thing: it goes looking for a missing line instead of
repairing a malformed one.

## What Changes

- The gate distinguishes a **missing** `BASE:` line from a **malformed** one: when a body
  has a line that starts with `BASE:` but does not satisfy `BASE_LINE`, the finding names
  the offending line and says what the line must read.
- The malformed line is diagnosed before the commit-identity comparison, so a body with a
  duplicated or garbled annotation gets the precise finding rather than "no BASE line".
- The repair path is unchanged and remains the stamp authority
  (`scripts/bot_preflight.py::stamp_body`, issue #2050), which drops any existing
  `AGENTS:`/`BASE:` line and re-emits the measured pair.

## Impact

- Modified: `main-ruleset-status-checks` is unrelated; this change modifies the
  `pr-body-hygiene` behaviour of `scripts/check_pr_hygiene.py::agents_line_findings`.
- No new capability; one existing gate gains a precise finding key and detail.
- Affected surfaces: `scripts/check_pr_hygiene.py`, `tests/test_pr_hygiene_agents_line.py`,
  `docs/` note in `agent-wiki/`.

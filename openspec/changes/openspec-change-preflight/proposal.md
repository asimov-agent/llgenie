# openspec-change-preflight

## Why

`make check-pr-openspec-change` (issue #1807) is enforced only in CI. Measured on run `46382147090`, job `141723557879` (head `fbb14b30f17d949a724bb6af13c722ff9495c0b4`, 2026-11-30T08:40Z), the guard refused PR #3462 with: `[check-pr-hygiene] PR diff: this PR changes product code but adds no file under openspec/changes/ and names no existing change — AGENTS.md requires every change to start as an OpenSpec change: run make openspec-new NAME=<kebab-name> before implementing, or add a OPENSPEC: <name> body line naming the active change this PR implements against`, then `make: *** [mk/gates.mk:155: check-pr-openspec-change] Error 1`.

`make bot-preflight BODY=<file>` already surfaces the CI body-gate verdicts for `check-pr-sync-line` (#1724/#2097) and `check-pr-agents-line` (#792/#1790) before the push, so a lane can fix its prospective body locally. It has no equivalent for the OpenSpec-presence gate: a lane can preflight green, open a product-code PR with no `openspec/changes/` file and no `OPENSPEC:` body line, and learn about it only from the failing CI job — the exact shape tracked by #3465 and the 20 PRs audited in #3352.

## How

- `scripts/bot_preflight.py` gains `openspec_change_verdict(root, head, base, body)`, which calls `check_pr_hygiene.pr_openspec_change_findings` — the same entry point CI's `make check-pr-openspec-change` uses (including its bot-range scope). The CI rule is imported, not restated, so the two cannot drift.
- With `--body-file`, a violating body is REFUSED (exit 1) with the gate name, issue #1807 and the remedy, next to the existing `profile-sync` / `agents-line` findings. Without a body file the verdict is a loud `WARN` (exit 0), matching the existing pre-body behaviour of the other body gates.
- The verdict is silent for a pure docs/regen range and for a human-authored range (`BOT_EMAILS`), mirroring CI's scope. No weakening of the CI gate and no change to `check_pr_hygiene.py`.

## Benefits

- The producer hears this defect before pushing the PR, while the prospective body can still be edited; the CI guard stops being the first place the mistake is discovered.
- One rule, one implementation: a future change to the presence gate applies to preflight and CI together.
- The pre-existing `WARN` behaviour for a not-yet-drafted body is preserved, so preflight stays usable early in a lane.

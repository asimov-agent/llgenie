# 2026-11-29 — a prose `CI run <id>` tick can no longer launder a failed run (#3253)

## What was verified

- Baseline measured at freshly fetched `origin/main` = `5edfb92fb612ea3fe757ed625eefa3101aae467f`:
  the live #3170 issue body and #3186 PR body each carry five ticked criteria whose `(proven: …)`
  clauses cite `CI run 46219794192` at head `d9eee116`. `acceptance_verdict(..., run_lookup=live,
  rev_sha=d9eee116)` returned `0` findings; replacing ONLY the five spellings with
  `run=46219794192` returned five blocking `tick-cites-red-run` findings. The cited run is
  `completed/failure` at head `cb8cedfcf161170228bc8fd68f211d0a55f8d392`; its `linux / lint` job
  (id `141211800178`) succeeded, which is why the failure was easy to describe as green.
- `RUN_ID` previously accepted only `run=<id>`. It now detects canonical `run=<id>` plus prose
  `run <id>`, `CI run <id>` and `run #<id>`; the tail is numeric and bounded to real GitHub run-id
  width, so a 40-hex sha or a bare `#<n>` issue cite cannot become a run id. Every detected id goes
  through the same `live_run_state` path (red / unreadable / unfinished / green at measured head or
  ancestor / stale green). Repeating the live measurement after the fix returns five blocking
  findings for the untouched #3170 prose body — the same five the canonical spelling produces.
- A red run whose clause names a job now names that job's real id and live conclusion as
  **job-level proof**, via the lazy cached `job_lookup` seam; a job that concluded green inside a
  failed run never becomes "run `<id>` green". The sole-vehicle PR-body subcommand has no live
  lookup, so it remains canonical-only: a prose-only tick there stays `acceptance-body-tick-unprovable`
  rather than being silently accepted by the broadened detector.
- Regression coverage in `tests/test_check_pr_acceptance.py` reproduces the #3170/#3186 five-tick
  negative control, all four spellings, bare-cite/sha exclusions, green run at the measured head
  and at an ancestor, the job-id/conclusion detail, the body-only control and an end-to-end CLI
  case through the real `live_run_state` seam. Focused run: 97 passed, 1 red only under a mounted
  linked worktree (`git rev-parse HEAD` cannot resolve there); standalone-clone run is the verdict.

## Decision

Broaden detection, keep the verdict strict. `run=` remains the emitted spelling; the emitted
finding is unchanged for canonical citations. No author allowlist, no #2288 red-conclusion roster,
no #3108 ancestor rule and no gate severity was changed. The five #3170 ticks and their five #3186
mirrors are NOT rewritten here: `llgenie-security` owns those surfaces and must re-measure them at
a genuinely green current head. No CI run was re-run to manufacture proof.

## Not covered

No manual merge, no self-tick, no rebase of another lane's branch, and no history rewrite. This
change fixes the reader; it does not retroactively prove or disprove any existing tick's work.

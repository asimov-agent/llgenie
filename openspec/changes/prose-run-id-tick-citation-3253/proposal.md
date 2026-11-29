# Change: prose run-id citations in acceptance ticks (#3253)

## Why

At `origin/main@5edfb92f` the live #3170/#3186 pair carries five ticked
criteria, each claiming `CI run 46219794192` as proof at head `d9eee116`. The
cited run actually concluded `failure` at head `cb8cedfc`. Measured before this
change: `acceptance_verdict(#3170 body, #3186 body, 3170, run_lookup=live,
rev_sha=d9eee116)` returns 0 findings; replacing only the five spellings with
`run=46219794192` returns five blocking `tick-cites-red-run` findings. The
gate's `RUN_ID` regex accepted only `run=<id>`, so a one-character spelling
change laundered a failed, superseded run into proof of the current tree.

## What Changes

- Recognise every spelling of a run id inside a `(proven: …)` clause:
  `run=<id>` (canonical, still the emitted spelling), `run <id>`,
  `CI run <id>` and `run #<id>`. The id stays numeric and bounded to real
  GitHub run-id width, so a neighbouring 40-hex sha or a bare `#<n>` issue
  cite is not mistaken for a run.
- Pass EVERY detected id through the existing `live_run_state` path: red
  conclusions, unreadable runs, unfinished runs and green-head/stale-head
  checks behave identically whichever spelling the tick used.
- When a failed run's clause names a job (for example `linux / lint job`), the
  blocking finding names that job's id and its live conclusion as a **job-level
  proof** — a green job never becomes "run <id> green".
- Keep the PR-body-only acceptance gate at least as strict as before: a
  sole-vehicle PR body still requires the canonical `run=<id>` or a
  command+`rc`+`sha` proof, because that subcommand has no live-run lookup.
- Add #3170/#3186-shaped regression tests: negative control (prose 0 → fixed
  5 blocking findings), all spellings, green run at the measured head and at
  an ancestor staying clean, and a green job inside a failed run named by job
  id and conclusion.
- No gate is loosened, no author allowlist is changed, and no CI run is
  re-run to manufacture proof.

## Benefit

Every run id in a ticked criterion can be followed to the run that actually
measured the claimed head, whatever spelling the author used. A stale or red
run can no longer be laundered into proof by dropping one character.

## Not covered

- Rewriting the five ticks on #3170 and their five mirrors on #3186, and
  re-measuring them at a current green head: owned by `llgenie-security`
  (the issue's own routing), not this gate-fix lane.
- No manual merge, no self-tick, no change to the #3108 ancestor rule or the
  #2288 red-conclusion roster.

# Proposal: the sole-vehicle body gate judges `run=<id>` citations live

## Why

Issue #3476 measured PR #3375 (self-vehicle, `closesIssuesReferences: []`) merging with
three ticked acceptance criteria citing run `46334032573` — a run whose LIVE conclusion
is `failure` at head `21e456f83d55…`, a NON-ancestor of both the merge head `87ec3668…`
and main `955695d03`. The genuine green proof (run `46393354425`, job `141764063353`,
head `87ec3668…`, "4751 passed") was never named. The gate let it through because
`check_pr_acceptance.py` live-reads a cited run only when a `run_lookup` seam is present
(`if cited and run_lookup is not None:`), and the `body` subcommand — the sole acceptance
gate for a PR that closes no issue — was written with no such seam ("sole-vehicle body
has no live lookup (#3253)"). The #2288/#3108 head-binding rule is therefore bypassed
exactly where a self-vehicle PR asserts its own criteria.

## What Changes

- Extract the #2288 live-run judgement into a shared helper
  `_run_citation_findings` used by both the issue-side gate and the body-side gate.
- Give `check-pr-acceptance body` a live `run_lookup`/`job_lookup` seam: a canonical
  `run=<id>` token in a sole-vehicle PR body now REDS as `tick-cites-red-run` when the
  run concluded red, as `tick-run-unreadable` when the API has no record, and as
  `tick-stale-head-unflagged` when the green run was measured at a head that is neither
  the measured `--rev` nor an ancestor of it.
- `scripts/acceptance_head_flag.py`'s handling of run-id-only markers is documented as
  out of scope: the helper deliberately SKIPs them, and the now-live body gate is the
  enforcing path that rejects them.
- Regression tests: failed-run citation reds, green-at-head citation greens,
  non-ancestor green run reds, unreadable run reds, unfinished run is non-blocking.

## Not covered

- The correction comment naming the real proof on the already-merged PR #3375 — a
  reviewer write-back action on a merged PR, filed separately.
- The next canonical-main tester audit re-reading #3375's ticks — the standing audit
  lane (#1245) owns recurring audits, filed separately.

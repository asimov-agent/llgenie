# Proposal: acceptance-writeback-real-gate

## Why

Issue #3422 built the narrow write-back re-evaluation: after a verdict-gated write-back lands,
`scripts/acceptance_writeback_reeval.py` re-runs `make -s check-pr-acceptance` at the exact head
the verdict cited and publishes the gate's own conclusion as a check run. Its acceptance criteria
are all ticked except one, which the issue itself still marks `- unproven:`:

> 4. A matched write-back still runs the UNCHANGED `make check-pr-acceptance` at the exact head;
> an unticked box and a non-ancestor head remain RED.

Nothing in the suite proves that the seam hands the LIVE body and the cited head to the real gate
and reports whatever the gate says. `test_gate_rc_decides_the_verdict_and_the_item_is_named` stubs
`run` with a canned `Result(1, ...)`, so it proves the seam's plumbing but never touches
`scripts/check_pr_acceptance.py` at all. A criterion that names the acceptance gate's own footprint
cannot be proven by a fake return value (#2094, #3402): the proof has to run the gate.

Measured at `origin/main` (`92e6f1922`), the gate is reachable exactly the way CI calls it:
`mk/gates.mk:163` is `python3 scripts/check_pr_acceptance.py check --body-file "$PR_BODY"
--base "$PR_BASE" --rev "$PR_HEAD"`, i.e. the seam's env (`PR_BODY`/`PR_BASE`/`PR_HEAD`) is the
gate's whole input. GitHub issue: #3422.

## What Changes

- `tests/test_acceptance_writeback_reeval.py` gains one test that drives the seam through the
  **unchanged** gate: the seam's `run` boundary is executed with the same flags `mk/gates.mk`
  passes, against `scripts/check_pr_acceptance.py` itself, on a scratch three-commit history
  (base, head, sibling-fork) so the ancestor rule is measured on commits rather than prose.
- Only the gate's one external read (the LIVE linked issue) is stubbed, by a fixture `gh` script
  the test writes; the gate's decision logic runs unchanged (#796: stub the service, never the
  product).
- The test asserts the three states AC4 names: an unticked box is RED and names the item, a tick
  whose proof names a non-ancestor head is RED, and only a proof at the cited head comes back
  SUCCESS — the seam never forces a green.
- Issue #3422's AC4 is ticked with the replayable measurement, and the docs trio records the change.

## Not covered

- The run-liveness read for kanban task ids stays open on #5027; this change touches neither the
  claim grammar nor `scripts/bot_claims.py`.

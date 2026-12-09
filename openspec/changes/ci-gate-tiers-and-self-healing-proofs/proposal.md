## Why

Measured on the live board 2026-12-09 against `origin/main` 2bd3162c3637c67291b8bf2adf948ea4cd187c67: 30 open pull requests, 29 of them with at least one failing check. The red is not spread over the code - it is concentrated in a few gates: `guard` 26 PRs, `scope` 20, `scope/check-pr-acceptance` 17, `scope/check-pr-closing` 15, `ci-images` 10, `linux / unit` 9.

Two mechanisms cause it, and neither is a defect in the change under review.

1. **Head-bound proofs.** Every ticked acceptance criterion carries `(proven: <cmd> rc=<n> <sha>)`, and the sha must be the live head or an ancestor of it (#2288, #3108, #3359). Any further commit on the branch - a review fix, a rebase, a squash - breaks that ancestry. Across the open PRs there are 107 proof tokens and 64 of them (60%) name a head that is no longer the head, so each rebase forces a manual re-measurement of 3-10 commands.
2. **Ambient denominators in a fail-fast roster.** `make ci-unit` is one roster of 79 gates, most of which measure repo-wide derived artefacts: the registry, the trend matrix, the wiki index and graph, the fleet documents' asserted counts, the architecture census, the instruction-corpus budget. When another lane merges to main, the denominator moves; a lane cut from an older main carries the old artefact and reddens on a gate whose input it never touched. Because the battery is fail-fast, the first ambient red stops the run before the gates that do belong to the diff are reached.

## What Changes

- **The `ci-unit` roster is split into tiers.** A gate is **PR-local** when its inputs are inside the lane's own diff (unit tests, hygiene, wiring, workflow shape, PR-body rules). A gate is **ambient** when it measures repo-wide derived artefacts that other lanes re-render.
- **Main always runs the full battery**, and `make main-freshness` runs the ambient set alone, so drift is caught by the main pipeline - the place the owner's rule puts it: read the red, file the issue, fix it in its own lane.
- **A PR lane runs the PR-local gates plus only the ambient gates whose scope its diff touches.** Scope is derived mechanically from the gate's recipe and the scripts it runs (the repo path literals they open), never hand-written.
- **Proofs re-seat themselves.** `make reseat-proofs PR=<n>` re-runs every proven command at the live head, writes the measured rc and sha into the PR body and the linked issue bodies, and exits 1 when a measured rc differs from the claimed one. A rebase is one command, and the proof stays a measurement rather than a label.
- **The classification is guarded.** `make check-gate-tiers` fails RED on an unclassified gate in the roster, on an ambient entry that is no longer in the roster, or on a lane wiring that no longer passes the tier.
- **Merge safety is unchanged**: auto-merge still requires a green run and `mergeStateStatus == CLEAN`. This change moves gates between lanes; it does not weaken what counts as mergeable.

## Out of Scope

- Making the fleet documents' asserted counts fully derived (no committed stamp at all). That is the deeper fix for the stamp churn and is its own work item; the gate that reads them today is `make check-fleet-docs-freshness` (issue #6217).
- Any change to the auto-merge gate (green + CLEAN) or to the post-merge live check.
- Rerunning or re-queueing pipelines: the agent still never pumps the queue (issue #2701).

# A runtime kill keeps a failed pipeline card on its lane (issue #3508)

## What was verified

- `agents/llgenie-planner/scripts/ci_failure_requeue.py` selects a blocked card whose title contains `red-head` or `check-pr-` and whose last error is `elapsed Ns > limit Ns` or `managed_worker_failed`. Dry-run prints `requeued=0` and calls no unblock. `--apply` unblocks only those cards.
- A READ-ONLY MIRROR, the owner-only required_status_checks card, and a title with neither token stay blocked. A docs card killed at the same runtime limit is in that last set.
- `stall_reclaim.py` reclaims a pipeline card that already reached the churn cap and still blocks a non-pipeline card. `bin/stall_reclaim.sh` execs that python, which is the program the planner tick runs.
- The planner tick prompt names `ci_failure_requeue.py --apply` and says the gateway enforces `max_runtime_seconds`. The planner skill and the CI skill both say a runtime block does not retire the card.
- OpenSpec change `pipeline-card-stays-on-lane` carries the same rules. The fleet model pin is unchanged. Same-card GGUF drift stays on issue #3498.

## Current status

Issue #3508 is the record. The acceptance boxes on the issue stay unticked until a run proves them. The live planner prompt and the versioned prompt both carry the new paragraph and are still not byte-identical, because the live prompt has other host-only sentences.

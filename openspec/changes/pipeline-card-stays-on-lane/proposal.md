# pipeline-card-stays-on-lane

## Why

A failed main pipeline and a failed pull-request check were leaving the owning lane. Hermes kills a worker that runs past `max_runtime_seconds` and then sets the card `blocked` (`elapsed Ns > limit Ns` or `managed_worker_failed`). The live stall shell also blocks a card after three reclaims and calls that a human stop. The card stops. The red check stays red.

## What changes

1. `agents/llgenie-planner/scripts/ci_failure_requeue.py` selects blocked cards whose title contains `red-head` or `check-pr-` and whose last error is a runtime kill or `managed_worker_failed`. Dry-run changes nothing. `--apply` unblocks only those cards. A READ-ONLY MIRROR, the owner-only required_status_checks card, and every other title stay blocked.
2. `stall_reclaim.py` reclaims a pipeline card that already hit the churn cap. A card whose title cannot be read, and a non-pipeline card, still block at that cap.
3. `bin/stall_reclaim.sh` execs that python. The tick calls the shell.
4. The planner tick prompt, the planner skill, and the CI skill say the gateway enforces the limit and a runtime block does not retire the pipeline card.

## Change-first

This is its own issue and pull request. It does not fold into the GGUF vehicle. The fleet model pin is not changed.

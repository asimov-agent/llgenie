# pipeline-card-stays-on-lane — tasks

- [x] `ci_failure_requeue.py` selects a blocked `red-head` or `check-pr-` card whose last error is `elapsed Ns > limit Ns` or `managed_worker_failed`
- [x] A READ-ONLY MIRROR, the owner-only required_status_checks card, and a title with neither token are not selected
- [x] Dry-run prints `requeued=0` and calls no unblock; `--apply` unblocks only the selected cards
- [x] `stall_reclaim.py` reclaims a pipeline card at the churn cap and still blocks a non-pipeline card
- [x] The tick prompt names `ci_failure_requeue.py --apply` and says the gateway enforces `max_runtime_seconds`
- [x] The planner skill and the CI skill say a runtime block does not retire a `red-head` or `check-pr-` card
- [x] `bin/stall_reclaim.sh` execs the versioned python

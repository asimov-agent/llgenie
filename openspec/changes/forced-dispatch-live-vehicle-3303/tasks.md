# Forced dispatch with a live vehicle — tasks

- [x] add `cap_state`/bounded cap reporting to `scripts/issue_implementer.py`
- [x] detect a live vehicle (lane branch, bot-claim marker, BOT claim) for a forced issue
- [x] return `action=skipped-forced` with one `skip-reason=live-vehicle` line and exit 0
- [x] keep the #3116 nonzero refusal with one `refusal-reason=cap` line for no vehicle
- [x] teach the workflow the `skipped-forced` verdict without weakening the loud refusal
- [x] add negative-control tests in both directions (old shape reds, new shape greens)
- [x] mirror the make help line in `docs/BOTS.md` (the make-help fixture has its own shorter shape and needed no change)
- [x] prove the new tests fail on the old tree and pass on the fix
- [x] run `make check-workflows check-wiring check-docs check-issue-bodies lint openspec-tasks-check`
- [x] one atomic commit, ready-for-review PR closing #3303, never merged

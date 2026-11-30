# Tasks

- [x] `scripts/rebase_diff_guard.py` measures before/after commit and changed-file counts against the same base ref and fails a 0-commit or 0-file result
- [x] `scripts/rebase_bot.sh` runs the guard before the force-with-lease push and posts the measured counts instead of pushing on a collapsed diff
- [x] A unit test proves the guard rejects a collapse with measured counts and accepts a preserved non-empty diff
- [x] #3386 and #3384 are resolved on their existing vehicles with the landing sha and carrying files quoted on each PR
- [x] `make lane-preflight` is green and `make test-unit` ran with the run id recorded in the finish comment

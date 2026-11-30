# Tasks

- [x] `scripts/acceptance_head_flag.py` leaves a current or ancestor sha unchanged
- [x] A stale sha is rewritten only when the recorded command exits with the recorded rc
- [x] A marker that still names only a non-ancestor stays stale, and `make acceptance-head-flag-install` copies the script onto the host paths

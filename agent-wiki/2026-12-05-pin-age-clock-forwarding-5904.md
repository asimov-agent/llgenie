# 2026-12-05 — the pin-age census honors its injected clock (issue #5904)

Verified against the OpenSpec change `pin-age-clock-forwarding` (validated rc=0).

**What was verified.** `scripts/check_engine_pins_published.py::check_committed`
declared `age_clock` but never passed it to `_probe`, so `age_days` used wall-clock
`now`; the fixture-pinned assertion `oldest 9d` (published `2026-11-25`, clock
`2026-12-04`) aged one day per calendar day and reddened the unit battery — CI jobs
`145451325597` (#5899) and `145452161643` (#5902), `1 failed, 5127+ passed`. The fix
forwards the clock and adds a two-clock control (9d vs 15d on one fixture date).
Battery: `pytest tests/test_check_engine_pins_published.py -q` rc=0, 79 passed.

**Key decision.** No behavioural change for live callers (they pass no clock, so the
wall-clock fallback stays); only the plumbing that tests already relied on is repaired.

**Status.** PR open from `feat/pin-age-clock-forwarding`; merge left to CI/humans.

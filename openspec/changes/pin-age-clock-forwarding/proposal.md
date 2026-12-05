# Proposal: pin-age-clock-forwarding

## Why

Issue #5904: `scripts/check_engine_pins_published.py::check_committed` accepts an
`age_clock` but never forwards it to `_probe`, so `age_days` falls back to wall-clock
`now`. The fixture-pinned census test asserts `oldest 9d` against a frozen clock and
reds every day the calendar moves — measured on CI unit jobs 145451325597 (#5899) and
145452161643 (#5902), each `1 failed, 5127+ passed`. A test that injects a clock must
be deterministic; the dropped parameter makes the whole unit battery calendar-fragile.

## What changes

- `check_committed` forwards `age_clock` to `_probe` (the same seam `age_fetch` already
  threads through).
- A regression control asserts the injected clock — not the runner's day — drives the
  reported age: two clocks on the same fixture date report two ages.
- No behaviour change for real callers (no clock is passed there today, so the
  wall-clock fallback stays); the gate's publish-gap semantics are untouched.

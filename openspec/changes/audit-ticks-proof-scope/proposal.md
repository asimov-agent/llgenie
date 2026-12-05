# Change: the tick audit reads proof tokens only from the proven marker

## Why

`make audit-ticks` (issues #2288/#2631) counts a criterion as citing proof when any
`run=<digits>` token appears anywhere on the tick line. `RUN_RE.findall(line)`
(`scripts/audit_acceptance_ticks.py:47,236,248`) therefore reads quoted literals and
narrative mentions as proof. Measured on the closed corpus at `origin/main`
`161b30ef22ab613604adc84f436baf6a2d65a587` (issue #3425, fresh fetch): 371 ticked
criteria cite runs, 2 are flagged stale, and both are false reds — issue #3358 AC2
quotes `run=327001` as the expected output of the code under test, and issue #2665 AC3
names `run=42608937982` as the *first red* of a lane that is red by design, with its
unblock condition recorded in the proof marker. Neither criterion has a missing
current-head verdict; the audit exits 1 anyway.

## What Changes

- Proof extraction in `scripts/audit_acceptance_ticks.py` is restricted to the
  `(proven: ...)` marker segment of a tick (falling back to the whole line when no
  marker exists, as legacy ticks do), and inside that segment a run token is not a
  proof if it is quoted as inline code or labelled as a red run ("first red run=...").
- A genuinely stale tick (a proven marker whose cited runs are all non-green and that
  no SUPERSEDE-2288 note covers) still reds — the negative controls are tested.
- Regression tests in `tests/test_audit_acceptance_ticks.py` cover both false-red
  shapes and both negative controls through the existing fake-`gh` fixtures.

No issue body is edited to make the count green; no gate is weakened.

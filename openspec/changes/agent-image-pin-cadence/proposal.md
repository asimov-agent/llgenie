# Proposal: agent-image-pin-cadence

## Why

`containers/agent/Dockerfile` pins the Hermes installer to a sha256 of bytes fetched from an
unversioned URL (issue #2958), and that pin is only re-measured when a lane happens to run
`make agent-image-installer-sha`. On 2026-12-07 the pin sat against bytes the URL no longer served and
three lanes that had nothing to do with the agent image went red on `linux / unit` for it: #6389,
#6385, #6363. The fleet documents already carry a census gate (`make check-fleet-docs-freshness`,
issue #6217) that re-derives every asserted count from the tree; the installer pin is the one
fleet-relevant measurement that gate never reads, so an aged pin is invisible until a build dies.

## What Changes

- `scripts/fleet_docs_freshness.py` reads `containers/agent/Dockerfile`'s installer pin and the
  `Measured <date> against <url>` stamp beside it: `installer_pin`, `pin_findings`, `pin_age_days`.
- `make fleet-docs-freshness-report` prints the pin, its sha, its measurement date and its age, and
  names `installer-pin-aged` with the re-measure command when the stamp is older than
  `PIN_MAX_AGE_DAYS` (7 days).
- `make check-fleet-docs-freshness` fails RED only when the pin has no provenance (no pin declared,
  no measurement stamp, or an unparseable date). Age alone never blocks a merge: a cadence gate that
  reddens every lane once a week would trip the unrelated lanes this report exists to spare.

## Not covered

The report never touches the network: the live re-measure of the URL stays `make
agent-image-installer-sha`, which the engine lanes already run before an image build. The report only
makes the pin's provenance and age visible, so this change ships no new network call.

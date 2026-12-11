# 2026-12-07 — the fleet report reads the agent image's installer pin (#6444, PR #6494)

## What was verified against the spec

`openspec/changes/agent-image-pin-cadence/specs/agent-image/spec.md` adds the requirement "the fleet
freshness report states the agent image's installer pin and its age". Verified on this tree at the
branch head: `make -s fleet-docs-freshness-report` prints
`installer pin: 834210f073bf44b4 measured 2026-12-07 (0 day(s) ago) against
https://hermes-agent.nousresearch.com/install.sh`, and `make -s agent-image-installer-sha` exits 0 with
the same sha, so the pin in `containers/agent/Dockerfile` is not aged against the live URL.

## Key decision

Age is a report finding, never a blocking one. A gate that reddens every lane because nobody re-measured
an unversioned URL this week would trip exactly the unrelated lanes the report exists to spare; the
check only fails when the pin has no provenance at all (no `Measured <date> against <url>` stamp, or an
unparseable one). The cadence threshold is `PIN_MAX_AGE_DAYS = 7`.

## Current status

Implemented in `scripts/fleet_docs_freshness.py` (`installer_pin`, `pin_findings`, `pin_age_days`) and
proven by `tests/test_fleet_docs_freshness.py` (four new cases: young pin GREEN, unstamped pin RED,
30-day-old pin report-only finding, missing pin RED); targeted pytest 10 passed rc=0. Filed against
issue #6444 and shipped through PR #6494.

Related record: [[2026-10-16-agent-image-push-check]]

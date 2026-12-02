# Change: a GitHub runner that syncs the fleet the same way as the host cron

## Why

`llgenie-fleet-sync-tick` is a host cron. A GitHub runner never fast-forwards a clean checkout or syncs `llgenie-*` profiles, so the sync exists only on the machine that holds `~/.hermes`.

## What Changes

- `scripts/fleet_sync_tick.py --runner` fast-forwards the runner checkout when it is clean and behind, fast-forwards a runner-local fleet clone, and syncs each `llgenie-*` profile with no `--force`.
- It does not replace the host copies of `scripts/fleet_sync_tick.py`.
- `.github/workflows/fleet-sync-runner.yml` runs `make fleet-sync-tick-runner` at minutes 15 and 45 UTC.

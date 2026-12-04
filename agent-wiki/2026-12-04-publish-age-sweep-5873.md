# 2026-12-04 — the fleet gate stopped sweeping, and published cells started ageing

Issue: [#5873](https://github.com/asimov-agent/llgenie/issues/5873) (also
[#2190](https://github.com/asimov-agent/llgenie/issues/2190),
[#2561](https://github.com/asimov-agent/llgenie/issues/2561),
[#2579](https://github.com/asimov-agent/llgenie/issues/2579),
[#2592](https://github.com/asimov-agent/llgenie/issues/2592),
[#5867](https://github.com/asimov-agent/llgenie/issues/5867),
[#5868](https://github.com/asimov-agent/llgenie/issues/5868))

## What was verified

**The regression, measured on live runs.** `make check-engine-pins-published ALL=1`
is the fleet gate in `registry-liveness.yml`. On head `606164eb66` (run
`47282719087`) it printed the 29-cell committed sweep and `fleet_rc=0`. On head
`c02cded8db` (run `47288163186`) it printed
`[pins] no engine this change repins; nothing to check` and `fleet_rc=0`. `git show
c02cded8d` shows the deleted lines `-    if args.all:` / `-        return
check_committed()` — the git-ref-pin lane moved `--all` handling into the
`check-sources` branch and left the `check` command with the repin diff. A gate that
verifies nothing cannot red, cannot emit `[select]`, and cannot dispatch a rebuild.

**The second half: age is invisible.** The restored sweep asks only "is this tag
published?". Measured live with the census on:

```
[pins] publish age: 29 committed cell(s) measured against the 30-day window;
       oldest 21d (sglang/rocm) (issue #5873)
[pins] every committed engine image (29) is published and every arch alias and
       engine :latest matches its committed tag
```

rc=0. The window is `PUBLISH_FRESHNESS_DAYS = 30`, asserted in a test against
`retention-days: 30` in `engine-build.yml` — the same anchor as the walk bound
(#5866) and the report-age census (#5868), so "fresh" cannot mean two things.

**The dispatch path.** `registry-liveness.yml` greps `[aged]` before its "nothing to
dispatch" green exit (an aged cell is published, so the early exit would drop it), and
dispatches a coalesced `push=true` sweep through the one `dispatch_sweep()` function the
#2579 publish-gap sweep uses, under the #2592 publisher guards and a 7-day cooldown,
because the lane fires three times a day.

## Decisions

- **The age probe's `gh api` call routes through the ONE subprocess seam** (`scripts/proc.py::run_ok`,
  issue #797): `make check-proc-gate` (mk/gates.mk:194) reddened `ci-unit` step 31/57 on run
  `47300890313` because the probe used a bare `subprocess.run` in `scripts/`.
- **Age is report-only.** Only a manifest-unknown reddens the gate. Reddening on age
  would turn a scheduled run red for a fact no lane can fix inside that run, and would
  invite exactly the wrong remedy — skipping a scan to make a number green.
- **Opt-in knob.** `ENGINE_PINS_AGE` is set only by registry-liveness; every other lane
  keeps today's registry reads.
- **Never weaken a scan to fix a coverage number** (`mk/security.mk`, #3157) — the age
  sweep rebuilds the cell, it does not skip it.

## Current status

`tests/test_check_engine_pins_published.py`: 78 passed. The live census runs and reports;
today no committed cell is outside the window, so no sweep fires. The four cells nobody
ever scans (sglang/cuda, sglang/rocm, strata/rocm, tensorrt-llm/cuda) are #5867's
business, not this lane's.

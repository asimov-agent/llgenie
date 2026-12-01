# trend-freshness-gate — proposal

Issue: [#3700](https://github.com/asimov-agent/llgenie/issues/3700), context #2901 / #2900

## Why

The `ci-hf-live` staleness step branches on `rc == 1` to ticket a drift, but GNU Make wraps *any*
recipe failure with exit 2: `scripts/trend_list_matrix.py --staleness` exits 1 on drift, yet
`make check-trend-list-fresh` returns 2 (measured: direct python rc=1, `make -s check-trend-list-fresh`
rc=2, main CI run 46753089757 job 143021286240 ended `Process completed with exit code 2`). The drift
branch is therefore unreachable: every live drift takes the "unreadable read" path, reddens the
battery, and never files its deduped refresh issue — the exact failure that repeats on every main
run between re-pins (#2900 burned six runs this way).

## What Changes

- **A `gate` mode in `scripts/trend_staleness_issue.py`**: one live staleness read; exit 0 when fresh
  OR when a named drift has been ticketed (filed or already open), exit 2 only when the read could
  not run, exit 3 when the drift is named but the issue did not land. The decision lives in Python,
  not in inline workflow bash, so make's exit-code wrapping cannot misclassify it again.
- **The `ci-hf-live` step becomes `make trend-freshness-gate`** — no rc branching in YAML.
- **Regression tests** assert the three exit codes with a stubbed read and a stubbed filing path.

## Not covered

Nothing deferred; the filing producer, marker dedupe, and drift handoff already exist (#2901, #3057).

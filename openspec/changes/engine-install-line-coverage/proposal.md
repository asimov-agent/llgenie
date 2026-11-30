# Proposal: engine-install-line-coverage

## Why

`make check-security-scan` is the admission gate for the scan's own inputs. Its
`scripts/engine_pins.py::check()` claims `21/21 install line(s) classified`, but that
denominator is produced by a whole-line `_EBUILD_SKIP` substring filter: any install line
containing `cd /opt`, `-e '`, or `-c /tmp` is dropped *before* the pip/uv installer is tested.
At canonical `origin/main=45a4a9913b31d47ffd182f79c596c5aa7cdefce8` a direct enumeration of
`containers/engines/params/*.json` finds 27 lines that run pip/uv; 6 are silently skipped and
reach neither the exact-pin inventory, the declaration file, nor the SBOM trivy/grype match.
The gate's subset assertion `installer_lines ⊆ (pins ∪ declarations)` was evaluated over 21
of 27 lines. Measured with `python3 scripts/engine_pins.py check` (rc=0, `21/21`) and a scratch
enumerator (27 raw / 21 seen / 6 skipped). GitHub issue: #3494.

## What Changes

- `scripts/engine_pins.py` — replace the substring skip with installer-command detection: one
  shared `is_installer_line()` helper, used by both inventory and coverage, that sees pip/uv
  install commands through `cd /opt/... &&` and env-assignment prefixes. Genuinely non-install
  build lines (git clone, cmake, ...) carry no pip/uv install command and stay out of scope.
- `containers/engines/pin_exceptions.json` — six new rows for the previously skipped lines,
  each with the exact line, a non-empty reason and the owning image. The declaration set stays
  a reason+owner tracker, not a blank carve.
- `tests/test_engine_pins.py` — a regression test that enumerates the raw installer surface
  *independently* of `installer_lines()` and asserts `raw ⊆ (inventory ∪ declarations)`, plus a
  negative control proving an unclassified line reds both bare and with a `cd /opt` prefix.
- A dated `agent-wiki/` note and one-row `docs/changes.d/` fragment, indexed in `CHANGES.md`.

## Not covered

#3268 / #3277 (closed, the earlier "15 of 21" gap), #3319 (standing audit tracker) and #3485
(rule-count parity) keep their own scope; they are named, not re-implemented. No change to
`data/security-policy.json`, scanner images, digests or workflow triggers; no allowlist entry,
widened severity set, `require_fix: false`, emptied `fail_on`, or inline `# nosemgrep:` carve.

## Acceptance criteria

- [ ] `python3 scripts/engine_pins.py check` at the fixed head prints `N/N install line(s) classified` with N equal to the count of every pip/uv installer line in the committed params (N >= 27 at `9879e68cc5`).
- [ ] Each of the six previously skipped lines is an exact `==` pin or a `pin_exceptions.json` row with non-empty `reason` and `owner`.
- [ ] A scratch negative control reds for an unclassified bare `uv pip install ...` line and for the same line prefixed with `cd /opt/... &&`, with no declarations covering either.
- [ ] `make check-security-scan check-wiring check-docs lint` exit 0; the assertion stays `installer_lines ⊆ pins ∪ declarations`, never list equality.
- [ ] `data/security-policy.json` is unchanged (`fail_on=["critical","high"]`, `pr_fail_on=[]`, `enforce_events=["schedule","workflow_dispatch"]`, `require_fix=true`).

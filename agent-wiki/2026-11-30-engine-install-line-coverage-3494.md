# 2026-11-30 — the engine-pin gate now classifies prefixed installers, not just bare ones

Issue: [#3494](https://github.com/asimov-agent/llgenie/issues/3494)
OpenSpec: `openspec/changes/engine-install-line-coverage`

## What was wrong

`make check-security-scan` runs `scripts/engine_pins.py::check()`, whose claim is a subset:
every pip/uv installer line in `containers/engines/params/*.json` must be an exact `==` pin in
the committed inventory or a declared exception. Both `inventory_params()` and
`installer_lines()` first dropped any line containing one of the whole-line `_EBUILD_SKIP`
substrings (`cd /opt`, `-e '`, `-c /tmp`, ...). Real installers are written that way in this
tree — `cd /opt/... && ... uv pip install -e .`, `cd /opt/... && python3 -m pip install
-c /tmp/... -e ...` — so the gate never saw them.

At canonical `origin/main=45a4a9913b31d47ffd182f79c596c5aa7cdefce8` the baseline was:
`python3 scripts/engine_pins.py check` rc=0 with `21/21 install line(s) classified`; a raw
enumeration over the params found 27 pip/uv installer lines. Six were skipped. The subset
assertion was therefore evaluated on 21 of 27 lines, and the six editable/source installs
reached neither the SBOM match nor the declaration tracker. The issue was filed at
`9879e68cc5d68a00b693bf4aabc84555eaee7259` with dispatch base `5aaf45ce9` and independently
re-measured at the fresh main sha before this change.

## What changed

- **`scripts/engine_pins.py`** — one `is_installer_line()` detector, used by both the
  inventory and the coverage assertion. It tests for the pip/uv install command in the line
  instead of discarding whole lines by substring, so a `cd /opt` or env prefix cannot hide an
  installer. Non-install build lines (git clone, cmake, `pip list`) carry no installer command
  and stay out of scope. The `_EBUILD_SKIP` tuple is gone.
- **`containers/engines/pin_exceptions.json`** — six new rows for the previously skipped
  lines, generated from the exact params text. Each carries a non-empty reason (source build
  pinned by git checkout, or `-r` requirements resolved at image build time) and the owning
  image. The file remains a reason+owner tracker, not a blank carve.
- **`tests/test_engine_pins.py`** — an independent raw installer enumerator (no shared skip
  filter) asserts the raw surface is contained in pins ∪ declarations and that the OK line
  prints the raw count; a paired negative control reds both bare and `cd /opt`-prefixed
  unclassified installers with the same verdict.

## Evidence

At the fixing head: `python3 scripts/engine_pins.py check` rc=0 printing
`6 engine pin(s) … 27/27 install line(s) classified (6 exact pin(s) + 21 declared exception(s))`
(an intermediate control with the detector fixed but before the declarations reds rc=1 with
six unclassified lines). `make test-unit` rc=0, `4787 passed`. `make check-security-scan
check-wiring check-docs lint`, `make openspec-validate NAME=engine-install-line-coverage` and
`python3 scripts/changes_index.py check` rc=0. `data/security-policy.json` is byte-unchanged.

## Decisions

The detector is shared by inventory and coverage — a line cannot be inventoried yet invisible
to the gate. The assertion stays `installer_lines ⊆ (pins ∪ declarations)`; no allowlist
entry, widened severity set, `require_fix: false`, emptied `fail_on` or inline `# nosemgrep:`
carve. #3268 / #3277 (closed), #3319 and #3485 keep their own scope and are named, not
re-implemented.

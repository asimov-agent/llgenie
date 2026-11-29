# Change: every engine install line is classified by the SBOM inventory gate (issue #3268)

## Why

At canonical `origin/main` `24d4effaf8d25772a6799e511947d15724c2fa18`, the security
scan's engine-pin inventory holds 6 of the 21 pip/uv installer lines in
`containers/engines/params/*.json`. The other 15 resolve packages at image build
time (range pins, bare wheels, `-r requirements` files, local source builds, a
GitHub-release wheel) and never enter `security-reports/engine-pins/requirements.txt`
or the SBOM. `scripts/engine_pins.py::check()` only fails on an EMPTY inventory, so
it prints `OK: 6 engine pin(s) inventoried` while 71% of the install surface is
unaccounted for.

## What Changes

- A committed declaration file under `containers/engines/` names every install line
  that cannot carry an exact `==` pin: params file, variant, the exact line, why,
  and the owning image.
- `engine_pins.check()` asserts the SUBSET
  `installer_lines ⊆ (inventoried_pins ∪ declared_exceptions)` and names any
  unclassified line by params file + variant; the existing one-way
  `inventoried pins ⊆ SBOM components` assertion stays intact.
- Hermetic tests cover the pass case, an added unlisted line, a removed exact pin,
  and the subset property (a new pin or declaration needs no test edit).
- Real gate runs prove the pre-fix tree and the negative control; the fixing head's
  `make check-security-scan` / `make check-wiring` / unit results are recorded.

## Capabilities

- `engine-install-line-coverage`: the inventory gate's classification contract.

## Impact

`scripts/engine_pins.py`, `tests/test_engine_pins.py`, a tracked declaration under
`containers/engines/`, and the change's dated wiki note + changes.d fragment. No
engine params or launchers change; no scanner policy, digest, allowlist, rule pack,
`fail_on`, `require_fix` or severity set is weakened.

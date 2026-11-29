# 2026-11-29 — every engine install line is now inventoried or declared, not silently skipped (#3268)

Measured at canonical `origin/main` `24d4effaf8d25772a6799e511947d15724c2fa18`: the repo's own
classifier (`_EBUILD_SKIP` + `_INSTALLER` + `PIN` over `containers/engines/params/*.json`) found 21
pip/uv install lines, of which 6 carried an exact `==` pin. The other 15 — range pins, bare
`setuptools`/`wheel`/`setuptools-scm`, `-r requirements` files, local source builds and a wheel
fetched by URL — never entered `security-reports/engine-pins/requirements.txt` or the SBOM.
`engine_pins.check()` failed only when `inventory()` was empty, so it printed
`OK: 6 engine pin(s) inventoried` while 71% of the install surface was unaccounted for.

The fix adds a git-tracked declaration file under `containers/engines/` naming each of those 15
cells with its exact line, reason and owning image, and changes `check()` to assert the subset
`installer_lines ⊆ (inventoried_pins ∪ declared_exceptions)`, naming any unclassified line by
params file + variant. It is a containment check, never roster equality: a new pin or a new
exception does not require a test edit. The one-way `inventoried pins ⊆ SBOM components` assertion,
the manifest staleness check, the policy, digests, allowlists, rule pack and severity sets are
unchanged.

The negative control is `tests/test_engine_pins.py`: an added unlisted install line and a removed
exact pin both red the real gate with the cell and line named; a new pin or declaration stays green.
Focused run at the fixing head: `11 passed`; `python3 scripts/engine_pins.py check` reports
`21/21 install line(s) classified (6 exact pin(s) + 15 declared exception(s))`. Evidence and the
negative-control run id are on issue #3268.

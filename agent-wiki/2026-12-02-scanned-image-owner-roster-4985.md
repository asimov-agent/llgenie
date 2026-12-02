# Scanned-image owner roster (issue #4985, PR #5002)

**Verified against:** `openspec/changes/scanned-image-owner-roster` (validated:
`make openspec-validate NAME=scanned-image-owner-roster` rc=0).

**What was verified.** `make engine-build-matrix` publishes 27 engine x variant cells;
`containers/scanned-images.json` carried 2 allow-list entries with owners, so every other
published image resolved to "names no owner yet" (measured in #4201 `surogate:3b8d8789-f617e205-cuda`,
#4703 `freetoken:94938a6a-09b4bc0a-rocm`, #4696 `edge0:31cd70cf-c338c096-cuda`). The change adds an
`owners` roster with one entry per cell naming the Dockerfile (and the params file behind the pin),
a `check-roster` command wired as `make check-scanned-roster` and run in `security-scan.yml`, and an
`image_owner` fallback so a publish-time finding names that file.

**Key decision.** The roster is deliberately *separate* from the `images` scan allow-list: the
allow-list is what the daily lane scans by digest, and `security-scan-coverage` (#3157) measures
published cells against allow-list scans plus publish artifacts. Putting all 27 cells in the
allow-list would green that gate with no scan in hand, so ownership lives in its own array.

**Status.** Tests `test_the_owner_roster_covers_every_published_cell` and
`test_image_owner_falls_back_to_the_roster_for_publish_scanned_images` pass; the shipped roster
covers all 27 published cells. The lane's secret scan reddened on the tag it names
(`freetoken:94938a6a-09b4bc0a-rocm`, 3 `generic-api-key` findings), so `.gitleaks.toml` allowlists
the `<8 hex>-<8 hex>-<variant>` build-stamp shape and `test_ghcr_engine_tags_are_allowlisted_and_a_live_key_shape_is_not`
keeps a provider-prefixed key out of it.

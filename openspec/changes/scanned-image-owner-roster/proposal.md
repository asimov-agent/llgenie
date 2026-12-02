# Change: name an owner for every published engine image the security lane judges

## Why

`containers/scanned-images.json` carries only 2 scan entries (agent, llama-cpp-cuda) while the engine-build lane publishes 27 engine x variant cells (measured: `make engine-build-matrix` -> 27 include cells). A finding inside any other published image therefore resolves to "The allow-list entry ... names no owner yet" (issue #4985, measured in #4201 for `surogate:3b8d8789-f617e205-cuda`, #4703 for `freetoken:94938a6a-09b4bc0a-rocm`, #4696 for `edge0:31cd70cf-c338c096-cuda`): the acceptance criterion names no file a reviewer can change, so an auto-fixable CVE stays open through every scan.

Adding all 27 cells to the `images` array is not the fix — that array is the set the daily lane itself scans by digest, and `security-scan-coverage` (issue #3157) counts it as coverage. Putting every cell there would green the coverage gate with no publish artifact in hand.

## What Changes

- `containers/scanned-images.json` gains an `owners` roster: one `{engine, variant, owner}` entry for every cell of `make engine-build-matrix`, the owner naming the Dockerfile and the params file that publishes that image.
- `scripts/security_scan.py::image_owner` falls back to the `owners` roster when no `images` entry matches, so a publish-time finding names the file that can change it.
- `scripts/security_scan.py::roster_gaps()` + `make check-scanned-roster` fail while a published matrix cell has no owner entry or an empty owner, so the gap cannot recur.
- `make security-scan-coverage` keeps its published-vs-scanned semantics unchanged; the roster is an ownership map, not a scan allow-list.
- The security lane runs `make check-scanned-roster` in `security-scan.yml`.
- `.gitleaks.toml` recognises a published engine tag (`<8 hex>-<8 hex>-<variant>`) as a build stamp: naming the tag of an image the lane scans is not naming a credential, and the secret scan reddened the lane on it (measured: 3 `generic-api-key` findings for `freetoken:94938a6a-09b4bc0a-rocm` in the roster, its proposal and its test).

## Not covered

- Rebuilding the base/engine images with patched apt packages is issue #4984.
- Draining the per-CVE backlog is issue #4983 and its siblings.

# Grype baked-Syft pin coherence (issue #3292)

Branch `agent/issue-3292-grype-baked-syft`, cut from freshly-fetched `origin/main@a560253b4f2e39239d7100b9424260377fb18f5e`. Ready-for-review PR #3299.

## Verified against the spec (`openspec/changes/grype-baked-syft-coherence/`)

- The premise was re-measured at the fetch sha: `containers/scanners/grype/Dockerfile` still baked
  `ARG SYFT_VERSION=1.57.1-r2` while `containers/scanners/syft/Dockerfile` and
  `containers/scanners/digests.json`'s `syft.version` both pinned `1.57.2-r0`. `scanner_image.py::check()`
  compared only each Dockerfile's OWN tool ARG, so the bundled copy was ungated; #2708's
  `grype.syft_version` record was removed when Syft got its own image (#746).
- `scripts/scanner_image.py::check()` now compares every baked `ARG <TOOL>_VERSION` in a scanner
  Dockerfile with that tool's authoritative `digests.json` pin. The inverse map is derived from
  `SCANNERS`, so the rule is a subset over ARGs that are present — an added scanner, an added ARG,
  or an ARG naming no scanned tool needs no edit here. The failure names the Dockerfile, the ARG,
  the baked version and the recorded version.
- `containers/scanners/grype/Dockerfile` now bakes `ARG SYFT_VERSION=1.57.2-r0`, matching the
  `syft` pin, and its stale "share this image on purpose" comments are corrected. The digest-pinned
  Wolfi base and `ARG GRYPE_VERSION=0.122.1-r0` are untouched.
- The new grype content-hash tag `075106faf4ba` was published from this tree as
  `ghcr.io/asimov-agent/llgenie/grype:075106faf4ba` through the scanner pipeline build+push path,
  and its real manifest digest `sha256:459a5727c1248d4716dc51433bb135d551302610699378d9066763e199dea872`
  was recorded by `make pin-scanner-image-digests SCANNER=grype`. No fabricated digest. PR #3299.

## Negative control (real tree, only the baked ARG changed)

Mutating ONLY `ARG SYFT_VERSION=1.57.2-r0` to the stale `1.57.1-r2` in the grype Dockerfile, with
tag/ref refreshed so the integrity checks stay satisfied:

- pre-fix `scanner_image.py` from `origin/main@a560253b4f`: `check all` rc=0 (the mutation passes).
- fixing-head `scanner_image.py`: `check all` rc=1 with
  `grype: bakes 'ARG SYFT_VERSION=1.57.1-r2' but containers/scanners/digests.json pins syft at '1.57.2-r0'`.
- `tests/test_scanner_images.py` also proves it parametrically for `1.57.1-r2` and `1.57.0-r1`,
  plus the unbaked-tool and unknown-ARG cases that keep the rule a subset rather than a roster.

## Gates at this head

- `make check-security-scan` rc=0 — policy/severity/fail_on unchanged
  (`fail_on=['critical','high']`, `require_fix=True`, 4 pinned scanner refs).
- `python3 scripts/scanner_image.py check` rc=0 — 4 scanner images pinned by digest, exact
  version, matching `digests.json`.
- `make scanner-freshness` rc=0 against the live Wolfi x86_64 APKINDEX — 4 pins, none lags past
  the 7-day grace. The grace and baseline were NOT touched.
- `python3 -m pytest tests/test_scanner_images.py` rc=0 — 34 passed.
- `make test-scanner-image SCANNER=grype` rc=0 — the rebuilt image prints `grype 0.122.1`.

## Status

Fix shape 2 from #3292 (coherence gate), not shape 1: the bundled binary stays for compatibility
but is no longer a second authoritative pin. No allowlist, severity set, baseline, grace window,
policy data or digest/content-hash strength was changed — the only new behaviour is the coherence
assertion and the inherited pin bump. Ready for review; never merged, never pushed to main.

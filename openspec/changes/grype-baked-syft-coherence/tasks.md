# Tasks — grype baked-Syft coherence (#3292)

- [x] Add a subset coherence assertion to `scripts/scanner_image.py::check()`: every baked
  `ARG <TOOL>_VERSION` in a scanner Dockerfile that names a known scanner matches that tool's
  `version` in `containers/scanners/digests.json`; the failure names the Dockerfile, ARG, baked
  version and recorded version.
- [x] Bump `containers/scanners/grype/Dockerfile` `ARG SYFT_VERSION` from `1.57.1-r2` to
  `1.57.2-r0` and correct the stale "share this image" comment; leave the base digest and
  `ARG GRYPE_VERSION` untouched.
- [x] Add tests to `tests/test_scanner_images.py`: real-tree coherence plus a negative control
  changing only the baked Syft ARG that reddens the gate naming both versions, and an
  unbaked-tool case proving the check is a subset, not an equality roster.
- [x] Run `make scanner-digests`; publish the new grype content-hash image through the scanner
  pipeline and run `make pin-scanner-image-digests SCANNER=grype`.
- [x] Verify the negative control at the pre-fix tree: the same baked-version mutation passes the
  pre-fix gate, and reddens the gate at the fixing head (both versions named).
- [x] Prove green at the fixing head: `make check-security-scan`,
  `python3 scripts/scanner_image.py check`, `make scanner-freshness`, and
  `pytest tests/test_scanner_images.py`; record the gate run id and fixing sha.
- [x] Write the `agent-wiki/` record and `docs/changes.d/` index fragment, then `make check-docs`
  and `make openspec-validate NAME=grype-baked-syft-coherence`.

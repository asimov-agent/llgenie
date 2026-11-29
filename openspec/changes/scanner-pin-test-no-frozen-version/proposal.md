# Change: keep the scanner-pin real-tree test free of a frozen version

## Why

Issue #3302: at canonical `origin/main@938e027f` (and still at `c33b1ed9`), the real-tree test
`tests/test_scanner_images.py::test_grype_baked_syft_matches_the_authoritative_pin` asserts
`baked["SYFT_VERSION"] == data["syft"]["version"] == "1.57.2-r0"`. The third operand freezes a
moving data value. Measured at `938e027f`: a temp tree whose grype baked ARG, syft Dockerfile ARG
and `digests.json syft.version` all moved coherently to `1.58.0-r0` (tags/ref refreshed) made
`scanner_image.check('all')` return rc=0, while that test raised AssertionError. A correct bump is
rejected and the next implementer is taught to edit the test to match the data — the exact habit
the subset/behaviour assertion rule exists to prevent. #3292 (fixed by merged PR #3299) owns the
original coherence gate defect; this change fixes only the residual test-maintenance mechanism.

## What Changes

- `tests/test_scanner_images.py`: extract the real-tree assertion body into a helper parameterised
  by a tree root. The real-tree test calls it on `REPO` and asserts that grype's baked
  `SYFT_VERSION` equals `digests.json syft.version`, with **no frozen version literal**.
- Add a control test that runs the same assertion, plus `scanner_image.check('all')`, against a
  temp tree where the grype baked ARG, the syft Dockerfile ARG and the authoritative `digests.json`
  entry all moved coherently to a new version with tags/ref refreshed. This proves a future bump
  passes without any test edit.
- Extend the `_baked_tree` fixture with a `syft_version` parameter so it can build the coherent
  bump tree; the existing stale-baked-ARG negative controls keep their fixed fixture values and
  still require the gate to fail naming both versions.
- No change to `scripts/scanner_image.py::check()`, the scanner policy, baselines, allowlists,
  digests, workflow triggers or any scanner Dockerfile/pin in the committed tree.

## Benefit

The next Syft bump lands on its own data change, with the coherence contract still asserted, while
a real divergence between a baked pin and the authoritative pin keeps failing loudly with both
versions named.

## Not covered

- The original grype baked-Syft coherence defect: already fixed by #3292 / PR #3299.
- Bumping any committed scanner pin or publishing scanner images: no committed pin moves here.

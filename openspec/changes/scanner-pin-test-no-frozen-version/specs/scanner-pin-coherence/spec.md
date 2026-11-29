# Spec: scanner pin test without a frozen version

## ADDED Requirements

### Requirement: the real-tree test asserts coherence, not today's number

The real-tree scanner pin test SHALL compare the Syft version baked into the grype Dockerfile with
the authoritative `syft.version` in `containers/scanners/digests.json`, and SHALL NOT assert any
fixed version literal. The assertion body SHALL be callable against an arbitrary tree root so the
same body can be exercised on the committed tree and on a coherently bumped temp tree.

#### Scenario: the committed tree is coherent at whatever pin it carries

Given the committed grype Dockerfile and `containers/scanners/digests.json`,
When  the real-tree assertion reads the baked ARGs and the authoritative entry,
Then  the baked `SYFT_VERSION` equals `syft.version`, with no hardcoded version involved.

- **Test:** `tests/test_scanner_images.py::test_grype_baked_syft_matches_the_authoritative_pin`

#### Scenario: a coherent bump passes with no test edit

Given a temp tree whose grype baked `SYFT_VERSION`, syft Dockerfile `ARG SYFT_VERSION` and
`digests.json syft.version` all moved together to a newer version with tag and ref refreshed,
When  `scanner_image.check('all')` and the same real-tree assertion read that tree,
Then  the gate returns 0 and the assertion passes without editing any test.

- **Test:** `tests/test_scanner_images.py::test_a_coherent_bump_passes_the_real_tree_test`

### Requirement: a real divergence still reddens the gate

The scanner-image gate SHALL keep reddening when only the baked ARG is stale, naming the ARG, the
baked version and the authoritative version. Removing this frozen test literal SHALL NOT weaken
that negative control.

#### Scenario: only the baked ARG is stale

Given an otherwise coherent tree whose grype baked `SYFT_VERSION` alone names an older version,
When  `scanner_image.check('grype')` reads it,
Then  it returns 1 and the output names `SYFT_VERSION`, the baked version and the authoritative
version.

- **Test:** `tests/test_scanner_images.py::test_a_stale_baked_syft_reddens_the_gate`

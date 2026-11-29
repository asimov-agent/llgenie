# Real-tree scanner pin test no longer freezes a version (#3302)

Branch `agent/issue-3302-scanner-pin-test`, cut from freshly fetched canonical
`origin/main@c33b1ed9e2dfe7346098ec792218e2b9d90b619c` (API main and local `origin/main` agreed;
the issue's `938e027f` is one merge older). OpenSpec change `scanner-pin-test-no-frozen-version`
was created with `make openspec-new` and driven to validation before the fix shipped. Closes #3302.

## Verified against the spec (`openspec/changes/scanner-pin-test-no-frozen-version/`)

- The premise was re-measured in the worktree: `tests/test_scanner_images.py` asserted
  `baked["SYFT_VERSION"] == data["syft"]["version"] == "1.57.2-r0"`. The third operand froze a
  moving data value; the coherence gate itself (`scripts/scanner_image.py::check`) was already
  correct at the fix of #3292 / PR #3299 and was not touched.
- The real-tree assertion body is now `_baked_syft_and_authoritative(root)`, parameterised by tree
  root. `test_grype_baked_syft_matches_the_authoritative_pin` calls it on `REPO` and asserts only
  that the baked version equals the authoritative one. No version literal remains in that test.
- `_baked_tree` gained a `syft_version` parameter: it moves the syft Dockerfile ARG and the
  `digests.json` entry together, and the content hash (hence tag/ref) is recomputed from the new
  bytes. `syft_arg` stays independent so the stale-baked-ARG controls can still diverge.
- New control `test_a_coherent_bump_passes_the_real_tree_test` builds a tree at `1.58.0-r0` with
  grype's baked ARG, syft's ARG and the authoritative entry all moved, then runs BOTH
  `scanner_image.check('all')` and the same real-tree assertion body on it. It passes with no test
  edit.

## Negative control (the frozen assertion is the defect)

Probe run in the pinned `llgenie/test:latest` image against the coherent-bump tree built by the
same fixture helper:

```text
bumped=1.58.0-r0 baked=1.58.0-r0 authoritative=1.58.0-r0
old_frozen_assertion_passed=False new_helper_pair=('1.58.0-r0', '1.58.0-r0') gate_rc=0
PROBE OK
```

The pre-fix assertion reds while the gate and the new assertion pass. The existing
`test_a_stale_baked_syft_reddens_the_gate` control (two stale values, only the baked ARG changed)
still passes and requires the gate to fail naming `SYFT_VERSION`, the baked value and the
authoritative value.

## Gates at this head

- `make check-scanner-images` rc=0 — 4 scanner images pinned by digest, exact version, matching
  `digests.json`.
- `make check-security-scan` rc=0 — `fail_on=['critical','high']`, `require_fix=True`, 4 pinned
  scanner refs, gitleaks pinned by digest.
- `make check-docs` rc=0 — 1038 fragments index every note, 397 user-facing targets documented.
- `make check-issue-bodies` rc=0.
- `python3 -m pytest tests/test_scanner_images.py` in `llgenie/test:latest` rc=0 — 35 passed.

## Status

No committed pin moved: no Dockerfile, `digests.json`, policy, baseline, allowlist, severity set,
`fail_on` or digest-strength check changed. The only edits are the test assertion/fixture, the
OpenSpec change and this record. Ready for review; no hand merge, no push to main.

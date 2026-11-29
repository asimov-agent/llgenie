# Tasks — scanner-pin real-tree test without a frozen version (#3302)

- [x] Extract the real-tree baked-Syft assertion into a helper parameterised by tree root; the real-tree test asserts baked version equals authoritative `digests.json` version with no frozen literal.
- [x] Extend `_baked_tree` with a `syft_version` parameter so tag/ref are refreshed from the bumped Dockerfile bytes.
- [x] Add a coherent-bump control that runs `scanner_image.check('all')` and the same assertion on a temp tree moved coherently to a new version, proving no test edit is needed.
- [x] Prove the stale-baked-ARG negative control still returns rc=1 naming the ARG and both versions.
- [x] Run `make check-scanner-images check-security-scan check-docs check-issue-bodies` at the fixing head, all rc=0.
- [x] Write the `agent-wiki/` record and `docs/changes.d/` index fragment, then `make openspec-validate NAME=scanner-pin-test-no-frozen-version` rc=0.

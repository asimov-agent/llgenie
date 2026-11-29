# Tasks: host-launcher-serving-drift (#3172)

- [x] `scripts/check_engine_launchers.py`: add `drift` subcommand which names every stale launcher
      as `SERVING DRIFT <engine> <old-tag> -> <new-tag>` on stdout, prints a `0 stale` clean verdict,
      checks registry manifests, and exits 1 on stale/unpublished/required-missing.
- [x] `Makefile` / `mk/engines.mk`: add the `.PHONY` host target `check-engine-serving-drift`, wired
      to `check_engine_launchers.py drift`; keep it OUT of `ci-unit`.
- [x] `tests/test_check_engine_launchers.py`: hermetic tests for drift naming (stale/clean), registry
      failure, single-formula reuse, and the host-only make wiring.
- [x] `docs/ENGINES.md`: document the host gate, its exact command, and why a CI run cannot prove
      host launcher freshness.
- [x] Refresh the physical host launchers from committed tags with the installer's writer
      (`make engine-launchers ENGINES=all ARCH=cuda` would pull the same tags; five multi-GB pulls
      were still in flight, so local-image availability was bridged to the freshness gate's
      registry-manifest probe). Old→new pairs and green output in #3172.
- [x] Re-run `scripts/check_engine_pins_published.py check --all` at the PR head (29/29 published).
- [x] Record the work in `agent-wiki/` and one `docs/changes.d/` row; regenerate CHANGES.md.
- [x] Gates green locally: `make lint`, `make check-wiring`, `make openspec-validate
      NAME=host-launcher-serving-drift`, the launcher unit test file, `make check-docs`.
- [x] Open ONE ready-for-review PR closing #3172 carrying `closes #3172` with a mirrored ticked
      `## Acceptance criteria` section and AGENTS/BASE lines; never merge.

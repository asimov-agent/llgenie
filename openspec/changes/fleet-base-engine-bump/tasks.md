# Tasks: fleet-base-engine-bump

- [ ] Move `DEFAULT_BASE`/`RUNTIME_BASE` to the newest upstream tags and write the live digests into `containers/base-pins.json`
- [ ] Emit the distro-refresh layer in every generated engine Dockerfile, before its install layer
- [ ] Apply the daily bump to every engine the plan reports as moved, holding strata below the release whose `--help` crashes (#5944)
- [ ] Add `scripts/registry_tag_gc.py` and the `make registry-tag-gc` seam (dry by default, `GC=1` deletes)
- [ ] Keep the GC seam a host-side action, never a workflow step (registry deletion is human-side, #746/#2914), and report the superseded tags it would prune
- [ ] Add `make check-engine-distro-refresh` and put it in the CI unit sequence
- [ ] Cover every spec scenario with a test that carries `# Given / # When / # Then` markers
- [ ] Record the landing in `agent-wiki/` and index it in `docs/changes.d/`
- [ ] Prove, on this tree: `make lint`, `make check-docs`, `make check-wiring`, `make check-base-pins`, `make check-engine-params`, `make check-engine-distro-refresh`, `make check-pr-hygiene`, `make openspec-validate NAME=fleet-base-engine-bump`, `make test-unit`

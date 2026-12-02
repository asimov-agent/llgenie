# Tasks: registry-tag-prune

- [x] Write `scripts/registry_tag_prune.py` (enumerate, classify, delete only under `--gc`)
- [x] Wire `registry-tag-prune` as a make target (DRY default, `GC=1` deletes) with `.PHONY` and a README row
- [x] Add hermetic tests `tests/test_registry_tag_prune.py` proving the rule and the dry-run default
- [x] Add the #1123 docs pair (agent-wiki note + docs/changes.d row) naming the issue and the PR
- [x] Verify gates at the head: `make lint`, `make check-wiring`, `make check-docs`, `make openspec-validate NAME=registry-tag-prune`, `pytest tests/test_registry_tag_prune.py` all exit 0

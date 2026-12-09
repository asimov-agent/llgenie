# Tasks: lane-derived-artifacts

- [x] `scripts/lane_derived.py` owns the canonical render order (change index → wiki index → wiki graph → bot-target table) and runs it, one verdict line per stage, stopping on the first failure.
- [x] The rebase path resolves a conflict only when every conflicted file is in the derived set (base side + re-render), and exits non-zero naming the files when any other file conflicts.
- [x] The lane-setup path fetches the upstream main, cuts or attaches the worktree at that tip, renders in the new tree, and exits non-zero when the fetch fails.
- [x] Make targets `lane-derived-render`, `lane-derived-rebase`, `lane-derived-setup` exist, are `.PHONY`, and are documented in prose outside the generated table.
- [x] `scripts/lane_derived.py` is registered in `scripts/package-layers.json` with its cross-module imports declared.
- [x] `tests/test_lane_derived.py` pins the render order (graph after index), the derived-only resolution, the refuse-to-guess exit, and the loud setup failure; it runs in the unit roster.
- [x] An `agent-wiki/` note and its `docs/changes.d/` fragment exist, and `make changes-index` renders CHANGES.md from them.
- [x] Pre-push proofs at the final head: targeted pytest rc=0, `make lane-preflight` rc=0 printing `preflight: OK`, `make openspec-validate NAME=lane-derived-artifacts` rc=0, and the wiki gates rc=0.

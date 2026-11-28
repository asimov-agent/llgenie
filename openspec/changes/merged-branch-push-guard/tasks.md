# Tasks: merged-branch-push-guard

- [x] 1. Add `scripts/push_target_guard.py` with live PR-state lookup, merged/closed refusal, open/no-PR allowance and fail-closed API reads.
- [x] 2. Add `.githooks/pre-push` calling the guard for every `refs/heads/*` ref.
- [x] 3. Wire `make check-push-target` / `make install-push-guard` and hook installation into `bot-preflight` and `lane-preflight`.
- [x] 4. Add `tests/test_push_target_guard.py` reproducing the merged-head + late-push race against a local bare remote, with open/no-PR/API-failure controls.
- [x] 5. Prove the guard refuses the old tree's shape and allows the fixed shape; run the local gate battery.
- [x] 6. Update `docs/ARCHITECTURE.md`, add the dated change note + fragment, open one ready-for-review PR closing #3146 and report head sha + run ids.

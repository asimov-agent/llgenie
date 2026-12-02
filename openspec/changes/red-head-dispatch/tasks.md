# Tasks: red-head-dispatch

- [x] 1. Add `agents/llgenie-planner/bin/red_head_dispatch.py` with longest-first matching, one action per pull request and check, and completion only when every `PR #N` in the title is merged.
- [x] 2. `tests/test_red_head_dispatch.py` covers the body-versus-acceptance split, two pull requests with the same step, a merged-only title, a retry key after a done card, and both prompts naming the script.
- [x] 3. Append the dispatcher command to the versioned tick prompt and the versioned rebase prompt.
- [x] 4. State the four-check exception in the versioned planner skill without replacing the shared-assertion case.
- [x] 5. OpenSpec change, agent-wiki note, and `docs/changes.d` row. `changes_index.py write` regenerates the index.

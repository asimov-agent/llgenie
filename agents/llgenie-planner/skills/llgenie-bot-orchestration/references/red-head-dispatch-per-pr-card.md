# One red card per pull request (`check-pr-closing` and the acceptance gates)

`check-pr-closing` is one card per pull request. Each pass runs

```bash
python3 "$HOME/.hermes/profiles/llgenie-planner/bin/red_head_dispatch.py" --apply
```

and keeps every row — a per-PR red is never folded into a board-wide sweep.

`check-pr-acceptance`, `check-pr-acceptance-body`, `check-pr-commit-checkboxes`, and
`check-pr-closing` are never the shared-cause case. The same make target is not a shared
gate. Measured 2026-11-30: #3408 and #3378 both failed `make check-pr-acceptance-body` and
the unticked item text differed. Do not replace that table with one tracker.

- A card whose pull request has merged is completed with the merge sha.
- The planner does not tick a box and does not push main.
- A shared assertion that fails the same way on the default branch stays one card on its
  existing vehicle.

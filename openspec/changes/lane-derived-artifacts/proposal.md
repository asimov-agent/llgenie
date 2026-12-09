# Proposal: lane-derived-artifacts

## Why

Issue #6589. Measured 2026-12-09 on main `7d9942b17`: PR #6587 rebased cleanly (zero conflicts) yet
shipped red — `make check-wiki-graph` exited 2 ("records 1286 nodes / 1489 edges, the tree has 1287
nodes / 1489 edges") and `make check-wiki-index` exited 2 ("index-stale ... index-unlisted"). The
render order is load-bearing and undocumented: writing the graph before the index render leaves the
graph stale again (measured — the graph wrote 1491 edges, the index render added one, 1492, and the
gate stayed red until the graph was re-written). On the board 30 of 34 open PRs are DIRTY and the
files that conflict on every rebase are exactly the derived ones: `data/wiki-graph.json`,
`data/wiki-graph-baseline.json`, `agent-wiki/index.md`, `agent-wiki/log.md`, `CHANGES.md` and the
four fleet-document stamps. No human edits those files; the agent hand-resolves them per lane.

## What Changes

- **One module owns the canonical render order.** `scripts/lane_derived.py` renders CHANGES.md, then
  the wiki index, then the wiki graph, then the bot-target table — the order that keeps each render
  consuming the previous one's output, so the graph is never written before the index that adds its
  last edge.
- **A rebase path that resolves derived conflicts and refuses to guess.** Conflicts confined to the
  known derived set are resolved by taking the base side and re-rendering; ANY other conflict is
  reported by naming its files and exiting non-zero, never resolved by invention.
- **A lane-setup path that starts coherent.** It fetches the upstream main, cuts or attaches the
  worktree off that tip, and renders in the new tree, so a lane never begins stale.
- **Each capability is a make target** (`lane-derived-render`, `lane-derived-rebase`,
  `lane-derived-setup`), `.PHONY`, documented, and the module is registered in the layer registry.

## Impact

- Affected specs: `lane-derived-artifacts` (ADDED: canonical render order; derived-conflict
  auto-resolution with refuse-to-guess; coherent lane setup).
- Affected code: `scripts/lane_derived.py`, `tests/test_lane_derived.py`, `mk/gates.mk`,
  `scripts/package-layers.json`, `docs/BOTS.md` prose + rendered target table.
- Out of scope (separate linked issue): re-measuring a PR's proven clauses after a rebase — already
  its own open lane (#6579 folds the two duplicate re-seaters).
- After merge, a lane that adds a wiki note no longer needs a hand re-render, and a rebase whose only
  conflicts are derived files resolves itself.

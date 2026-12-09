# The lane's derived artifacts now have one owner: render order, conflict rule, setup (issue #6589, PR #pending)

## Verified against the spec

`openspec/changes/lane-derived-artifacts` — capability `lane-derived-artifacts` (see
[[2026-12-06-wiki-graph-nodes-and-gate]] and [[2026-12-07-wiki-graph-stem-only-6344]]). Three
requirements ADDED: one module owns the canonical derived-render order; a rebase resolves a conflict
only when every conflicted file is derived and refuses to guess on any other; lane setup cuts at the
fetched upstream tip and renders in the new tree.

## The root cause, not the symptom

The wiki files were treated as hand-maintained text. Measured 2026-12-09 on main `7d9942b17`: PR
#6587 rebased with **zero** conflicts and still shipped red — `make check-wiki-graph` exited 2
("records 1286 nodes / 1489 edges, the tree has 1287 nodes / 1489 edges") and `make check-wiki-index`
exited 2 ("index-stale … index-unlisted"). Nothing conflicted; the lane simply committed a stale
render. The order that fixes it is load-bearing and was found by measurement, not by reading the
code: `wiki-index-build` is what adds the graph's last edge, so writing the graph BEFORE the index
render leaves the graph stale again — the graph wrote 1491 edges, the index render added one (1492),
and the gate stayed red until the graph was re-written.

## What changed

- `scripts/lane_derived.py` — the ONE owner. `RENDER_ORDER` = change index → wiki index → wiki graph
  → bot-target table; `render` prints one verdict line per stage and **stops at the first failure** so
  a half-rendered tree is never committed. `DERIVED_FILES` names the five rendered artifacts.
- `rebase` — resolves only a derived-only conflict (base side via `git checkout --ours`, then
  re-render); a foreign conflict is **named and exited 2**, never invented. A rebase that stops with
  no listed conflict is reported, not resolved.
- `setup` — fetches `origin/main`, cuts or attaches the worktree at that tip, renders **inside the new
  tree**; an unfetchable upstream exits non-zero and creates no worktree.
- Make targets `lane-derived-render`, `lane-derived-rebase`, `lane-derived-setup` (`.PHONY`,
  documented in `docs/BOTS.md` prose, recorded in `tests/fixtures/host-only-wiring.json` because a CI
  runner has no lane to cut or rebase).
- `scripts/package-layers.json` — `lane_derived` in *Bots and automation* with its `proc` edge stated
  (the ONE subprocess seam, issue #797).

## The decision that matters

Resolution is confined to the derived set on purpose. Guessing a resolution for a source file would
land a wrong tree silently; naming it and exiting non-zero keeps the rebase honest. The derived files
are regenerated from the tree, so taking the base side and re-rendering is not a compromise — it is
the same bytes the render would produce.

## The defect the end-to-end proof found

The unit tests alone would have passed a broken `setup`. Run against a real remote — a bare
upstream, a clone whose local `main` sits at `3851600`, and an upstream that then moves to
`f924578` — the first version cut the worktree off the **local** `main`, so the lane landed at the
stale tip: `lane sits at the upstream tip = False (3851600 vs f924578)`. A fetch moves
`refs/remotes/<repo>/<base>` and leaves the caller's local branch behind, which is exactly the
stale-tip lane this verb exists to prevent. `setup` now cuts off the ref the fetch moved
(`origin/main` when `base` is a bare branch name), and `tests/test_lane_derived.py` pins that the
cut never names the local branch. Re-measured after the fix: `lane sits at the upstream tip = True
(f924578 vs f924578)` and the render wrote `agent-wiki/index.md` inside the new tree.

The other two verbs were proven end-to-end the same way, with real git and stub render targets:
a genuine conflict on `data/wiki-graph.json` and `CHANGES.md` resolved on the base side, re-rendered
(`graph rendered`, `CHANGES rendered`, `index rendered`), rc=0, head containing main; and a conflict
on `scripts/hf_download.py` **refused** — rc=2, the file named, no `--ours`, no `--continue`, the
conflict markers left in the tree for a human.

## The second defect: `--continue` waited on an editor

The first real trial on a board lane (PR #6584, whose only conflicts were `data/wiki-graph.json` and
`data/wiki-graph-baseline.json`) **hung**: `git rebase --continue` opens an editor for the resolved
commit's message, so a non-interactive caller waited until the 300 s wall and the worktree was left
mid-rebase on a detached HEAD (`git status` → `## HEAD (no branch)`). Recovered with `git rebase
--abort` (rc=0, back on the branch), then fixed at the root: the `--continue` call now carries
`GIT_EDITOR=true` / `GIT_SEQUENCE_EDITOR=true` through the runner seam, merged with the inherited env
(`env=` replaces the child's environment, so `proc.bounded_env` carries it in — issue #3166).

Re-measured on the same lane after the fix: `rebase rc=0`, "resolved 2 derived conflict(s) on the base
side: data/wiki-graph-baseline.json, data/wiki-graph.json", all four render stages rc=0, `[rebase] OK`
— no hang, no detached HEAD. `tests/test_lane_derived.py` pins that the `--continue` call carries both
editors suppressed.

## Status

`tests/test_lane_derived.py` — 12 passed: the graph follows the index in `RENDER_ORDER`; render runs
all four stages in order; render stops at the first failure and never reaches `wiki-graph`; a
derived-only conflict resolves on the base side and re-renders; a foreign conflict exits 2 with no
`--ours` and no `--continue`; a clean rebase resolves nothing; a failed fetch creates no worktree;
setup renders inside the new tree; setup cuts off the fetched ref and never the local branch; an
existing branch is attached when the cut fails; `--continue` carries both editors suppressed; the
derived set covers all five artifacts.
`make lane-derived-render` exits 0 on this tree (all four stages rendered),
`make check-package-layers` OK (229 modules, 102 edges, 0 cycles), `make check-docs` and
`make check-wiring` green.

# 2026-12-07 — a bot PR body states which wiki pages it read (#6378, PR #6383)

## What was verified against the spec

`openspec/changes/pr-body-wiki-line/specs/wiki-orientation/spec.md` requires a bot PR body to carry a
line beginning `Wiki:` naming the `agent-wiki/` pages the lane consulted, or the honest negative
`Wiki: none — the corpus has no record of this area`. Proven on this tree at the branch head:
`tests/test_pr_hygiene_wiki_line.py` runs the RED/OK pair, the negative, the human-range skip, and the
retrieval against a fixture corpus; `make lane-preflight` prints the copy-ready line; `make
check-pr-wiki-line` is the target the `ci.yml` guard step calls with the live body.

## Key decision

Karpathy's corpus only pays when the read is visible. With 1,247 notes committed, a lane that
consulted it and one that ignored it looked identical: measured at `origin/main` `8dc5e591d`, 0 of the
open agent PR bodies carried a `Wiki:` line. The record is cheap and lexical — `scripts/wiki_line.py`
scans the corpus for the files the branch changed, ranks by distinct term hits, caps at five pages —
and the preflight prints the exact line so a lane copies a verdict instead of inventing one. The
preflight step is a record, not a gate: it can never red the run. The gate is bot-gated through the
existing `is_bot_pr` range read, so a human-only branch is skipped rather than failed.

## Current status

Implemented in `scripts/wiki_line.py` and `scripts/check_pr_hygiene.py`
(`pr_wiki_line_findings`, subcommand `wiki-line`), wired as `mk/gates.mk`'s
`check-pr-wiki-line` and a step in `.github/workflows/ci.yml`'s guard job, documented in
`docs/BOTS.md`, and proven by `tests/test_pr_hygiene_wiki_line.py`. Deferred from issue #6369, which
built the orientation itself.

## Links

Read alongside [[2026-12-06-wiki-schema-contract-6193]], the corpus contract this retrieval reads, and
[[2026-12-06-wiki-graph-nodes-and-gate]], the graph the same corpus feeds.


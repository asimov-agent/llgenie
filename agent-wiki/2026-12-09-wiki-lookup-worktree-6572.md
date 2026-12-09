# Retrieval is a make target now: the wiki answers a query from the worktree you are in (issue #6572)

## Verified against the spec

`openspec/changes/wiki-lookup-from-worktree/specs/wiki-retrieval/spec.md` adds four requirements: the
corpus is queryable from the Makefile, the lookup reads the checkout it runs in, the answer carries the
graph neighbourhood, and retrieval is gated. Measured on this tree at the branch head:
`make -s check-wiki-lookup` exits 0 ("OK - 1281 notes answer 3 probe queries through the committed graph
(1282 nodes)"), `make -s wiki-lookup QUERY="lane preflight"` exits 0 with
[[2026-10-30-lane-preflight]] ranked first, and `pytest tests/test_wiki_lookup.py -q` exits 0 with
9 passed.

## The root cause, not the symptom

`make -qp` on `origin/main` 2bd3162c3 lists 499 targets, 11 of them `wiki-*`, and none of them answer a
query: the corpus is compiled (see [[2026-12-06-wiki-index-render]] and
[[2026-12-07-wiki-graph-stem-only-6344]]) but never read back. Every lane therefore re-scans 1,283
notes with `grep`, which throws away the 1,484 edges the graph already carries - the opposite of the
Karpathy pattern the planner's `llm-wiki` skill states, where retrieval is compiled once.

`scripts/wiki_lookup.py` is the retrieval half: BM25 over the note text with the title weighted, then
one hop of `data/wiki-graph.json`, so a note linked from a match appears marked `via graph:<note>` at
half the match's score. The root comes from the working directory, so a lookup run inside
`../llgenie-wt/<lane>` reads that lane's corpus - which is where every lane lives (AGENTS.md, one
agent one worktree). `ENGINE=obsidian` hands the query to the vendored connector, the lane that ships
it being issue https://github.com/asimov-agent/llgenie/issues/6345; the graph walk is the path CI can
run.

## Current status

Landed as `make wiki-lookup`, `make wiki-orient`, `make wiki-neighbors` and `make check-wiki-lookup` in
PR https://github.com/asimov-agent/llgenie/pull/6574, wired into `scripts/ci_unit.py` after
`make check-wiki-index` and classified DEFERRED in `scripts/issue_bot_gates.py`. Deferred to their own
issues: the Obsidian-CLI engine leg (issue
https://github.com/asimov-agent/llgenie/issues/6573, blocked on the connector in PR
https://github.com/asimov-agent/llgenie/pull/6346), the BM25+RRF fusion and typed-edge walk of issue
https://github.com/asimov-agent/llgenie/issues/6368, and printing the wiki context inside
`lane-preflight` with the pages named in the PR body (issue
https://github.com/asimov-agent/llgenie/issues/6369).

## Mistakes this lane made, so the next one does not

- `df` in the BM25 index was seeded with `df.update(tokens)`, which sums term frequency instead of
  counting documents; the gate then reported "the probe query 'engine' returns nothing". A retrieval
  gate that fails RED on a correct corpus is the signal to read the scorer, not to widen the probe.
- The corpus walker skipped every path containing a hidden directory, which made a fixture corpus in
  the scratch dir invisible. Skip build artefacts *below* the root (`build`, `node_modules`,
  `__pycache__`), never ancestors of the root.
- Extra arguments after a make target name go to `make`, not to the script, so `make check-wiki-lookup
  --probe <term>` never reaches the probe override. Put overrides in make variables (`QUERY=`, `LIMIT=`,
  `NOTE=`), and prove the negative case by calling the script directly with a term the corpus
  genuinely does not contain - a probe term written into the note itself becomes part of the corpus and
  stops being a negative test.
- The documentation-maintainer skill is already at its 100,000-character ceiling (issue
  https://github.com/asimov-agent/llgenie/issues/6205), so adding a recall rule to it reddens
  `make check-agents-budget`. Name a new target in the skill that owns the capability instead.

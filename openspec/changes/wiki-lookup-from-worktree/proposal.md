## Why
`agent-wiki/` is the fleet's memory and `data/wiki-graph.json` is its compiled topology, but the Makefile never answers a question. Measured on `origin/main` 2bd3162c3: 499 make targets, 11 of them `wiki-*`, and `grep -riE 'wiki-lookup|wiki-search|wiki-context|wiki-orient'` over the tree returns 0 hits. Every lane therefore does its recall with `grep` across 1,283 notes, which ignores the 1,484 edges the graph already carries.

The Karpathy `llm-wiki` skill the planner profile carries states the method — knowledge is compiled once and retrieved by index and link, not re-scanned per question — but the repo exposes no callable entry point for the retrieval half (issue https://github.com/asimov-agent/llgenie/issues/6364, items 3 and 4).

## What Changes
- `scripts/wiki_lookup.py` ranks the corpus with BM25 and expands the answer by one hop of graph traversal, resolving the wiki root from the checkout the command runs in, so a lookup inside `../llgenie-wt/<lane>` reads that lane's corpus.
- `make wiki-lookup QUERY=<term>`, `make wiki-orient`, `make wiki-neighbors NOTE=<note>` become the retrieval targets; `make check-wiki-lookup` fails RED when the corpus answers nothing or the committed graph no longer matches the tree.
- `make check-wiki-lookup` joins the unit battery and is reachable from `make lane-preflight --gates check-wiki-lookup`.
- The `llm-wiki` skill names the targets, so `make check-agent-skills` proves the instruction corpus points at them. The documentation-maintainer skill is already at its #6205 character ceiling (100,000), so the recall rule is stated in the skill that owns retrieval rather than growing a file the budget gate would redden.

## Out of Scope

- Retrieval ranking beyond BM25 (issue https://github.com/asimov-agent/llgenie/issues/6368) and wiki context printed inside `lane-preflight` with the pages named in the PR body (issue https://github.com/asimov-agent/llgenie/issues/6369).
- The Obsidian-CLI engine leg: `make wiki-lookup QUERY=<term> ENGINE=obsidian` carries an opt-in route to the vendored connector that fails closed until PR https://github.com/asimov-agent/llgenie/pull/6346 lands, and answering from the vault itself is issue https://github.com/asimov-agent/llgenie/issues/6573.

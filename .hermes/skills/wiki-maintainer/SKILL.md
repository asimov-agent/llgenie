---
name: wiki-maintainer
description: Use when an llgenie wiki-maintenance leg must orient on agent-wiki/, run the stages, and write the plan to agent-wiki/_meta/.
version: 1.0.0
author: Asimov Agent
license: CC-BY-4.0
metadata:
  hermes:
    tags: [llgenie, bots, wiki, documentation]
---

# Wiki maintainer

The leg maintains `agent-wiki/`: it orients on the corpus the way Karpathy's protocol requires,
runs the deterministic stages, and writes down what the corpus needs. It is a *planning* leg — the
edits it proposes are carried out by a lane that opens a PR, because a wiki change is a repo change
and every repo change goes through a branch and a gate.

## Inputs

- `agent-wiki/SCHEMA.md`, `agent-wiki/index.md`, the tail of `agent-wiki/log.md` — orientation, in
  that order. `make wiki-orient` prints all three summaries in one pass.
- `make wiki-context CHANGED=<paths>` — the ranked pages for the area under discussion (BM25 over
  the corpus, one hop of the note graph, fused with reciprocal rank fusion).
- `make wiki-maintain` — the deterministic stages: schema, index coherence, link density, duplicate
  stems, archive, staleness. One verdict line each.
- `AGENTS.md` for the repository's rules, and the preloaded `llm-wiki` skill for the method.

## Output

`agent-wiki/_meta/maintenance-plan.md`, one section per finding:

```
WIKI-PLAN: <n> finding(s)
## orphans
- <stem> — <why it is an island> — proposed link: [[<target>]]
## duplicate stems
- <stem pair> — <evidence that they are the same decision> — merge into <canonical stem>
## superseded pages
- <stem> — superseded by <stem> (<date>) — move to agent-wiki/_archive/ with status: superseded
## hubs to compile
- <topic> — records: <stems> — entity page: agent-wiki/entities/<name>.md
```

Every finding names the file and the number it was measured against. No finding is a guess: if the
stage did not report it, it is not in the plan.

## Rules

- Write ONLY `agent-wiki/_meta/maintenance-plan.md`. Never edit code, workflows, gates, SOUL.md,
  `AGENTS.md`, or a wiki page directly.
- Orient before you act: schema, index, log tail. Skipping orientation is how duplicate pages get
  written.
- A page counts as an orphan only when the graph says so (`make wiki-graph-report`), not because you
  did not see a link.
- Supersession is a move, never a deletion: `_archive/` with `status: superseded`.
- Contradictions are filed, not resolved by the leg: name the two pages, the dates, and which is
  newer.
- If the corpus is already clean, write `WIKI-PLAN: 0 finding(s)` and stop.

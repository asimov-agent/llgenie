## ADDED Requirements

### Requirement: One module owns the canonical derived-render order

The repository SHALL render its derived artifacts through ONE module in ONE order: the change index,
then the wiki index, then the wiki graph, then the bot-target table. The wiki graph SHALL be written
only after the wiki index render, because the index render is what adds the graph's last edge; a
graph written before it is stale by construction. Every stage SHALL print one verdict line naming
what it wrote, and a stage that fails SHALL stop the sequence rather than continue into a
half-rendered tree. (`lane-derived-render`, issue #6589)

#### Scenario: A lane renders its derived artifacts in one pass

- **GIVEN** a worktree whose `agent-wiki/` note was added but whose graph and index are stale
- **WHEN** the render sequence runs
- **THEN** the change index, wiki index, wiki graph and bot-target table are each written in that
  order, each prints its own verdict line, and `make check-wiki-graph` and `make check-wiki-index`
  both exit 0 afterwards

#### Scenario: The graph is never written before the index that feeds it

- **GIVEN** the render order is defined by the module
- **WHEN** the order is read
- **THEN** the wiki graph stage appears after the wiki index stage, and a test pins that position

### Requirement: A rebase resolves derived conflicts and refuses to guess on real ones

A lane rebase SHALL resolve a conflict automatically only when EVERY conflicted file belongs to the
known derived set — taking the base side and then re-rendering — and SHALL exit non-zero, naming the
conflicted files, when any other file conflicts, instead of inventing a resolution. A rebase that
ends with unresolved conflicts SHALL leave the tree untouched rather than half-resolved.
(`lane-derived-rebase`, issue #6589)

#### Scenario: A derived-only conflict resolves itself

- **GIVEN** a lane whose rebase conflicts only on `data/wiki-graph.json`, `agent-wiki/index.md` or
  `CHANGES.md`
- **WHEN** the rebase path runs
- **THEN** those files take the base side, the derived renders run, and the wiki gates exit 0

#### Scenario: A real code conflict is named, not guessed

- **GIVEN** a lane whose rebase also conflicts on a source file
- **WHEN** the rebase path runs
- **THEN** it exits non-zero, names the conflicted files, and performs no resolution of them

### Requirement: Lane setup starts a lane coherent

A lane setup SHALL fetch the upstream main, cut or attach the worktree at that tip, and render the
derived artifacts in the new tree, so a lane never starts from a stale graph or index. A setup that
cannot fetch SHALL report the failure and exit non-zero rather than build a lane off a stale tip.
(`lane-derived-setup`, issue #6589)

#### Scenario: A new lane begins at the upstream tip with fresh derived artifacts

- **GIVEN** the upstream main has moved since the last lane was cut
- **WHEN** the lane setup runs
- **THEN** the worktree sits at the fetched main tip and its derived artifacts match that tree

#### Scenario: An unfetchable upstream is loud

- **GIVEN** the fetch of the upstream main fails
- **WHEN** the lane setup runs
- **THEN** it exits non-zero naming the failure and creates no worktree

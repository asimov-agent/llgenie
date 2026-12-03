## ADDED Requirements

### Requirement: Every issue-writing CI step is judged for its write scope

The write-token gate SHALL derive its roster from the tree: any workflow step that runs an
issue-writing `gh` command directly, or calls a make target whose recipe issues one (following
nested make targets and the scripts the recipe runs), SHALL be judged for `issues: write` at job or
workflow level. The roster SHALL be a subset check over discovered writers; it SHALL NOT be a fixed
exact list that fails on a legitimate new writer.

#### Scenario: A make-target writer has no write scope

- **WHEN** a workflow step calls a make target whose recipe posts with `gh issue comment` and the
  job/workflow declares no `issues: write`
- **THEN** the gate exits non-zero and names the workflow, job, step and make target

#### Scenario: The scope is restored

- **WHEN** the same workflow declares `issues: write` at job or workflow level
- **THEN** the gate exits zero for that writer

#### Scenario: A new writer is added

- **WHEN** a new workflow step issues an issue write through a make target
- **THEN** the gate judges it without any edit to a hand-curated roster

### Requirement: Token separation is preserved

Every discovered writer SHALL use an allowlisted credential, and no new secret SHALL be introduced;
push jobs SHALL keep the owner PAT and the reactor dispatch SHALL keep `github.token`.

#### Scenario: An undeclared secret appears on a writer

- **WHEN** a writer's `GH_TOKEN` names a secret outside the documented seams
- **THEN** the gate exits non-zero and names the writer and the credential

### Requirement: Negative controls prove the class

The gate SHALL include a fixture test where a direct issue writer without `issues: write` is named
and with it is green, and a fixture test built from the rebase-bot sweep recorder that reds when its
scope is stripped and greens when restored.

#### Scenario: Both controls run in one pass

- **WHEN** the write-token test module runs
- **THEN** both controls execute and neither is skipped or xfailed

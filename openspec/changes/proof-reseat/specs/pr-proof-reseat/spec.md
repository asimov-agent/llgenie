## ADDED Requirements

### Requirement: A stale proof is re-measured, not re-typed

A make target SHALL re-run every proven clause's command in the lane's worktree and rewrite its sha only
when the command reproduces the recorded rc.

#### Scenario: A clause that still reproduces

Given: a proven clause citing the pre-rebase head whose command still exits with the recorded rc
When: `make pr-proof-reseat PR=<n> WORKTREE=<path>` runs
Then: the clause cites the live head

#### Scenario: A clause that no longer reproduces

Given: a proven clause whose command now exits with a different rc
When: the re-seater runs
Then: the clause is reported as a failed proof and the command exits 1, leaving the citation untouched

#### Scenario: Re-seating twice changes nothing

Given: a body whose clauses already cite the live head
When: the re-seater runs again
Then: the body is unchanged and nothing is reported

### Requirement: The report never blocks a merge

`make pr-proof-report` SHALL print the stale clauses and exit 0.

#### Scenario: A report on a stale body

Given: a PR whose clauses cite an older head
When: `make pr-proof-report PR=<n>` runs
Then: each stale clause is printed and the exit code is 0

### Requirement: The guard job checks a PR's proven clauses against its live head
Every `(proven: <cmd> rc=<n> <sha>)` clause in a pull request body must cite either the head the PR carries or a commit still in the branch's history; a clause citing a sha the branch no longer carries is a finding. The check names the repair (`make pr-proof-reseat PR=<n> WORKTREE=<path>`) and never rewrites the body itself.

#### Scenario: A rebase leaves a clause citing a dead sha
- **Given** a PR whose proofs were measured on the pre-rebase head
- **When** the guard job runs `make check-pr-proofs`
- **Then** the run fails RED naming each clause and the re-seat command

#### Scenario: A push to main carries no PR number
- **Given** a run triggered by a push to `main`
- **When** the guard job runs `make check-pr-proofs`
- **Then** the step reports there is nothing to re-seat and exits 0

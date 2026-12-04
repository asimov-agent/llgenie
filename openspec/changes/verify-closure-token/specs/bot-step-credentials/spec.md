## ADDED Requirements

### Requirement: a workflow step that runs a make target whose recipe calls `gh` declares a credential

Every workflow step whose `run:` invokes a make target, and whose target's recipe reaches `gh`, MUST
declare a `GH_TOKEN` (or `GITHUB_TOKEN`) in its `env:` block. The credential is the job's own
`github.token` unless the step pushes a branch, which keeps the owner PAT (issue #493).

#### Scenario: the closure read of a landing

- GIVEN the `auto-merge` job's `verify the merged PR closed its issues (#5024)` step
- WHEN it runs `make verify-closure PR=<n> REPO=<owner/repo>`
- THEN its `env:` block declares `GH_TOKEN: ${{ github.token }}`
- AND the step reads the merged PR instead of dying on `gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable`

#### Scenario: a tokenless gh step is named, not silently passed

- GIVEN a workflow step that runs a make target whose recipe calls `gh`
- WHEN that step declares no token in its `env:` block
- THEN the credential test fails naming the workflow, the job and the make target

#### Scenario: a push step keeps the owner PAT

- GIVEN a step that pushes a branch to a remote
- WHEN it declares its credential
- THEN it uses `secrets.BUMP_TOKEN`, never the ambient job token (a `GITHUB_TOKEN` push does not re-trigger CI, issue #493)

#### Scenario: the PAT pin reads the merge step, not the whole file

- GIVEN `auto-merge.yml`'s `run: make auto-merge PR=...` step and the closure read step beside it
- WHEN the credential pin is read
- THEN the merge step carries `GH_TOKEN: ${{ secrets.BUMP_TOKEN }}` and no job token
- AND every step carrying `GH_TOKEN: ${{ github.token }}` is a read (its run is `make verify-closure`), never a merge (issue #5883)

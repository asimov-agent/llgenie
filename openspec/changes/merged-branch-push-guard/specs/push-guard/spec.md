## ADDED Requirements

### Requirement: push-time refusal for a merged PR branch

The system MUST refuse a push to `refs/heads/<branch>` when the live GitHub API answers that the
newest pull request whose head branch is `<branch>` is MERGED or CLOSED. The refusal MUST name the
branch, the PR number, its state, its recorded head sha and its merge/close time, and MUST advise
cutting a new branch. The refusal MUST happen BEFORE `git push` transmits the ref: the remote tip
MUST remain at the merged head.

#### Scenario: merged head plus a late push

- GIVEN a branch whose PR is MERGED at head `5b87d80e` and a local commit `ba8b795d` on top of it
- WHEN `git push` is attempted on that branch with the repository's pre-push guard installed
- THEN the push exits non-zero with `merged PR` and the branch name in stderr
- AND the remote branch tip is still `5b87d80e` (the orphan never reaches the remote)

#### Scenario: open pull request

- GIVEN the branch's only PR is OPEN
- WHEN the same guard runs
- THEN the push is allowed and the remote tip moves to the new commit

#### Scenario: no pull request yet

- GIVEN no PR names the branch
- WHEN the same guard runs
- THEN the push is allowed (a new branch has no dead vehicle)

#### Scenario: API read failure

- GIVEN `gh` exits non-zero or answers non-JSON
- WHEN the same guard runs
- THEN the push is refused with a loud reason and no verdict line is invented

### Requirement: guard is wired at the push boundary

The system MUST install the pre-push hook from `make bot-preflight` and `make lane-preflight`, the
two host pre-push surfaces, and `make check-push-target BRANCH=<b>` MUST run the same guard for a
branch by hand. The post-hoc `make check-orphan-commits` gate and its baseline file MUST stay
unchanged.

#### Scenario: hook installed by preflight

- GIVEN a lane worktree running `make bot-preflight` or `make lane-preflight`
- WHEN the preflight finishes successfully
- THEN `git config core.hooksPath` in that worktree resolves to the repository's `.githooks`

## ADDED Requirements

### Requirement: The conflict agent leg gets a writable checkout

Before the rebase-bot conflict leg runs inside the agent image, the mounted checkout SHALL be
chowned to the agent image's runtime uid/gid; after the leg — whether it succeeded or failed —
the checkout SHALL be restored to the invoking user's uid/gid. The chown runs in a short-lived
uid-0 container (a non-root uid cannot change a runner-owned checkout's owner); the agent leg
itself SHALL remain non-root. Other agent legs SHALL keep the image's non-root runtime user.
(`mk/bots.mk`, `scripts/rebase_bot.sh`, issue #3258)

#### Scenario: A uid-999 leg can stage a resolution in a 1001-owned checkout

- **WHEN** the agent image runs as its own uid against a checkout owned by the invoking user
- **THEN** the ownership target grants that uid write access before the leg and restores the
  invoking uid after the leg, and the agent can `git add` its verified resolution

#### Scenario: A failing leg still restores the checkout

- **WHEN** the conflict leg exits non-zero
- **THEN** the ownership restore still runs and the caller can abort the rebase as the invoking
  user

### Requirement: A published resolution is installed only after verification

The caller SHALL accept a handoff artifact only when it mirrors a path that is still unmerged,
contains no conflict markers, and — for `CHANGES.md` — equals `scripts/changes_index.py render`.
Only then SHALL it install the artifact, `git add` the path and continue the rebase. A tree with
no artifact, a marker-bearing artifact or a renderer-mismatched `CHANGES.md` SHALL abort with
nothing pushed. (`scripts/rebase_bot.sh`, issue #3258)

#### Scenario: A published artifact completes the rebase

- **WHEN** the agent publishes `.rebase-resolution/CHANGES.md` with both sides' rows and no
  markers and that file equals the renderer output
- **THEN** the caller installs it, stages it, continues the rebase and reaches the structural
  gates

#### Scenario: No artifact is a genuine abort

- **WHEN** the leg ends with the path still unmerged and no artifact was published
- **THEN** the run aborts, the PR is not pushed and the branch is returned to main

#### Scenario: An unverified artifact is refused

- **WHEN** a published artifact contains `<<<<<<<`/`>>>>>>>` markers or does not match the
  renderer
- **THEN** the caller refuses it, aborts and pushes nothing

#### Scenario: A restore leg cannot erase the failure cause

- **WHEN** the MODE=host restore runs through the same redaction seam and rewrites
  `hermes-run.scrubbed.log`
- **THEN** the caller has snapshotted the conflict leg's transcript before the restore, and the
  posted comment still names the agent's `Permission denied` line

### Requirement: A failure names its cause

When `rebase --continue` fails, the PR comment SHALL name the still-unmerged paths, the captured
git stderr and the first `Permission denied` line of the redacted agent transcript when one
exists. (`scripts/rebase_bot.sh`, issue #3258)

#### Scenario: A permission failure is named on the PR

- **WHEN** the agent transcript contains `Permission denied: /repo/...` and the rebase is still
  unmerged
- **THEN** the posted comment names the file, that transcript line and the `needs merge` git
  error, instead of only `did not complete`

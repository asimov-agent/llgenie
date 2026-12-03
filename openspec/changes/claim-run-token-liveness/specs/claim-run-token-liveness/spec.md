# Spec Delta: claim-run-token-liveness

## ADDED Requirements

### Requirement: A claim's run token shall be aged by the system that owns it

`scripts/bot_claims.py::run_is_live` SHALL age a claim's `run=` token by the system that can answer
for that token's kind: a decimal workflow run id by the GitHub probe
(`gh run view <id> --json status,conclusion`), and a non-decimal kanban task id by the kanban board
(`HERMES_KANBAN_DB`, default `~/.hermes/kanban.db`, `SELECT status FROM tasks WHERE id = ?` read
only). A task whose status is `done`, `archived`, `released`, `crashed`, `timed_out` or `failed` is
finished; any other status is still open. When the board cannot be read — the file is absent, the
table is missing, the task row does not exist, or the read fails — the answer SHALL be `None`: "we
could not check" never releases a claim. The probe result is cached per token, as it is today.

#### Scenario: a finished verdict task releases the claim before its TTL

- **Given** a `bot-claim: pr-reviever <at> verdict ttl=240m run=t_8d737592` marker inside its TTL
- **And** a board db in which task `t_8d737592` has status `done`
- **When** `occupied(comments, "rebase-bot", is_live=lambda rid: run_is_live(rid, board=db))` runs
- **Then** it returns `None`, and `released()` names the ended task instead of staying silent

#### Scenario: a running task still holds the subject

- **Given** the same marker, inside its TTL
- **And** a board db in which task `t_8d737592` has status `running`
- **When** `occupied(..., is_live=...)` runs
- **Then** it returns a reason naming `pr-reviever`

#### Scenario: an unreachable board never releases

- **Given** the same marker, inside its TTL
- **And** a `board=` path that does not exist
- **When** `run_is_live("t_8d737592", board=that_path)` runs
- **Then** it returns `None` and the claim still holds

#### Scenario: the decimal run id keeps using GitHub

- **Given** `run=327001` on a marker
- **When** `run_is_live(327001, gh_call=fake)` runs
- **Then** the fake gh is called with `["run", "view", "327001", "--json", "status,conclusion"]` and
  the board is not opened at all

#### Scenario: a task-id claim in CI is unchanged in behaviour

- **Given** a task-id marker read by a leg that has no kanban board on the runner
- **When** `occupied(..., is_live=lambda rid: run_is_live(rid, gh_call=gh))` runs
- **Then** the probe returns `None` and the TTL decides, exactly as before this change

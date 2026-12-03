# task-claim-end-state

## ADDED Requirements

### Requirement: a `bot-done` marker names the run it closes

`DONE_RE` MUST accept an optional `run=<token>` on a `bot-done` marker, using the same
`[A-Za-z0-9_.-]+` token grammar as `CLAIM_RE` and `DEFER_RE`, and `done_comment()` MUST emit that
token when the writer has one — passed explicitly, or from `GITHUB_RUN_ID` when the leg is itself a
workflow run. `scripts/bot_verdict.py`, the reviewer leg that writes the verdict claims, MUST stamp
its release with the token of that bot's newest live `bot-claim` on the subject (read from the thread,
or from `--run`). A marker written without `run=` MUST still parse and behave exactly as before, so a
release published before this change is not retroactively unreadable.

WHEN a leg posts its release THEN the published marker carries the run token its own claim used.

#### Scenario: the release names its own run

- **Given** `done_comment(bot_claims.REVIEWER, when, "done", run_id="t_8d737592")`
- **When** the marker is written and read back with `DONE_RE`
- **Then** it contains `run=t_8d737592` and `what` is still `done`
- **Test:** `tests/test_bot_claims.py::test_a_done_marker_can_name_the_run_it_closes`

#### Scenario: a legacy marker without a run token still parses

- **Given** `<!-- bot-done: refiner 2026-10-14T22:41:55Z refined -->`
- **When** `closed_runs()` reads the thread
- **Then** no end state is published for any token and the claim rules are unchanged
- **Test:** `tests/test_bot_claims.py::test_a_done_marker_without_a_run_token_publishes_no_end_state`

#### Scenario: the reviewer's release names the claim it came from

- **Given** a thread carrying `<!-- bot-claim: llgenie-pr-reviever <at> verdict ttl=45m run=t_85e4f6f2 -->`
- **When** `bot_verdict.done_cmd(gh, repo, pr, bot, "done")` writes its release
- **Then** the posted marker's `run` group is `t_85e4f6f2`, the token the claim used
- **Test:** `tests/test_bot_verdict.py::test_a_release_names_the_claim_it_closes`

### Requirement: a task-id claim ages from the published end state wherever it is read

`closed_runs(comments)` in `scripts/bot_claims.py` MUST be the only reader of published end states,
and it MUST return the run tokens a `bot-done` marker declares finished with the stamp of that
marker. `_decide()` MUST release a claim whose run token is closed by a `bot-done` stamped at or
after the claim, BEFORE probing any board or GitHub run. `run_is_live(run_id, gh_call=None,
board=None, comments=None)` MUST answer `False` for a task token that the thread's published state
closes without opening a sqlite file, and MUST fall back to the board read otherwise.

WHEN a CI lane with no kanban board reads a task-id claim whose run was published done
THEN the subject is free and the reader says why.

#### Scenario: a CI-side read releases a task-id claim with no board present

- **Given** a claim `run=t_5027_done` and a `bot-done` naming `run=t_5027_done` in the same thread,
  and a `board` path that names a database in which that task is still `ready`
- **When** `run_is_live("t_5027_done", comments=comments, board=that_path)` is called
- **Then** it returns `False`, and `occupied(..., is_live=...)` returns `None`
- **Test:** `tests/test_bot_claims.py::test_a_task_id_claim_is_released_by_its_published_end_state_without_a_board`

#### Scenario: nothing published and no board holds the claim

- **Given** a claim `run=t_5027_open` with no `bot-done` naming it and a board path that does not exist
- **When** `occupied()` and `released()` are called on that thread
- **Then** `occupied()` returns the claim reason and `released()` returns `None`
- **Test:** `tests/test_bot_claims.py::test_an_unpublished_end_state_still_holds_the_task_id_claim`

#### Scenario: a re-claim after a release is not released by the older release

- **Given** a `bot-done run=t_1` stamped before a later claim `run=t_1`
- **When** `_decide()` reads the thread
- **Then** the newer claim still holds the subject
- **Test:** `tests/test_bot_claims.py::test_a_published_end_state_never_releases_a_claim_written_after_it`

### Requirement: UNKNOWN never releases, and the TTL stays the backstop

The `ttl=`/TTL rule and the unknown-answer rule MUST be unchanged: a token whose published state is
absent and whose board cannot answer MUST read as `None`, and `_decide()` MUST keep holding the
claim in that case.

WHEN a reader cannot ask the board and nothing was published
THEN the claim holds for the TTL its marker announced.

#### Scenario: the board-absent case still cannot release

- **Given** a task-id claim with no published end state and `board` pointing at a missing file
- **When** `run_is_live(token, board=missing)` is called
- **Then** it returns `None` and the claim holds
- **Test:** `tests/test_bot_claims.py::test_a_board_that_cannot_answer_never_releases_a_claim`

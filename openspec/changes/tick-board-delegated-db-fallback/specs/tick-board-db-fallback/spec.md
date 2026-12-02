# tick-board-db-fallback — sections C/D of the board tick read the real board in a delegated shell (issue #3421)

## ADDED Requirements

### Requirement: Delegated shells read the board read-only from KANBAN_DB through KANBAN_JSON

When `HERMES_DELEGATED_CHILD_CONTEXT` is set, the Hermes CLI refuses `kanban list --json`. The tick
SHALL NOT print an all-zero board from that refusal: with no explicit `KANBAN_JSON` it SHALL fill the
same `KANBAN_SRC` seam from a `mode=ro` SQLite query of `KANBAN_DB`, emitting the CLI's
`[{"id","assignee","status","title","created_by"}]` shape so sections C and D keep their existing
counting and ownership logic. The query SHALL be read-only, SHALL tolerate a missing/unreadable DB as
an empty board (never a fabrication of busy lanes), and SHALL NOT change the CLI's delegated guard.

WHEN  a delegated shell runs `tick_board.sh` with a populated `KANBAN_DB` and no `KANBAN_JSON`
THEN  sections C and D report that DB's real running/ready/blocked counts, not zeros.

#### Scenario: delegated shell with a populated DB reports nonzero counts

Given a delegated context, no `KANBAN_JSON`, and a temporary SQLite board with 2 running, 1 ready
and 2 blocked tasks,
When  `tick_board.sh` prints sections C and D,
Then  section C prints the running lanes with nonzero counts and section D prints
       `running 2 / ready 1 / blocked 2`, naming the READY task.
- **Test:** `tests/test_tick_board.py::test_delegated_shell_reads_populated_db_in_sections_c_and_d`

#### Scenario: delegated shell with an empty board still reports zeros

Given a delegated context, no `KANBAN_JSON`, and an existing but empty SQLite board,
When  `tick_board.sh` prints section D,
Then  it prints `running 0 / ready 0 / blocked 0` and `board-ownership: planner_owned_ready=0`
       with `profiled_mismatch=0`.
- **Test:** `tests/test_tick_board.py::test_delegated_shell_with_empty_db_reports_zeros`

### Requirement: Non-delegated shells and explicit KANBAN_JSON are unchanged

The CLI SHALL remain the primary source when `HERMES_DELEGATED_CHILD_CONTEXT` is unset; a supplied
`KANBAN_JSON` SHALL outrank both sources. This keeps replay fixtures and the live non-delegated tick
byte-identical and prevents the fallback from masking a real CLI regression.

WHEN  a non-delegated shell runs with a populated `KANBAN_DB` but a CLI whose list differs
THEN  sections C/D report the CLI's board, and an explicit `KANBAN_JSON` still wins over both.

#### Scenario: normal shell still uses hermes kanban list --json

Given a non-delegated context, a populated `KANBAN_DB`, and a `HERMES_BIN` stub emitting a board
whose counts differ from the DB,
When  `tick_board.sh` prints sections C and D,
Then  the counts match the CLI stub and not the DB; the script exits 0.
- **Test:** `tests/test_tick_board.py::test_non_delegated_shell_still_uses_cli_source`

#### Scenario: explicit KANBAN_JSON outranks the DB fallback

Given a delegated context, a populated `KANBAN_DB`, and a `KANBAN_JSON` fixture with its own board,
When  `tick_board.sh` prints sections C and D,
Then  the counts match the fixture and not the DB.
- **Test:** `tests/test_tick_board.py::test_explicit_kanban_json_outranks_delegated_db_fallback`

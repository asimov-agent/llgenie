# bot-claim-make-targets

## ADDED Requirements

### Requirement: every bot_verdict claim command is reachable through a make target

`scripts/bot_verdict.py` exposes `claim`, `done` and `claim-check`. Each MUST have a `make` target
in `mk/bots.mk` that invokes exactly that subcommand with the documented arguments, guards the
required arguments with a usage line, and names the issue that introduced it. A CI lane or a host
leg MUST NOT need a bare `python3 scripts/bot_verdict.py …` invocation to claim or release a
verdict (AGENTS.md: every command a workflow runs is a make target).

WHEN a reviewer leg wants to announce or release a verdict claim
THEN it runs `make bot-verdict-claim` / `make bot-verdict-done` and the marker is written by the same code
path the reader uses.

#### Scenario: the three targets exist and name their subcommand

- **Given** the tree at the head of this change
- **When** `make -s bot-verdict-claim` is run with a required argument missing
- **Then** make exits non-zero printing the usage line, and the target's help text names
  `scripts/bot_verdict.py claim`
- **Test:** `tests/test_bot_verdict_targets.py::test_the_three_claim_targets_exist_and_are_phony`
  and `test_a_missing_required_argument_fails_with_the_usage_line`

#### Scenario: every target's recipe calls the subcommand it names

- **Given** the tree at the head of this change
- **When** each recipe is read out of `mk/bots.mk`
- **Then** `bot-verdict-claim` calls `claim`, `bot-verdict-done` calls `done`, and
  `bot-verdict-claim-check` calls `claim-check`, each forwarding `--bot` and its own optional flags
- **Test:** `tests/test_bot_verdict_targets.py::test_each_target_calls_its_own_subcommand` and
  `test_the_optional_arguments_are_passed_through_when_given`

### Requirement: the new targets are documented and counted

`make check-docs` fails a user-facing make target that is undocumented. The three new targets MUST
appear in the docs that already describe the verdict-claim protocol (`docs/BOTS.md`), and the
claim/release sequence there MUST be expressed through the targets rather than a bare `python3`
line.

#### Scenario: docs describe the targets

- **Given** `docs/BOTS.md` at this head
- **When** `make check-docs` runs
- **Then** every user-facing make target, including `bot-verdict-claim`, `bot-verdict-done` and
  `bot-verdict-claim-check`, is documented, and `make check-wiring` reports the script as wired
- **Test:** `make check-docs` and `make check-wiring` (rc=0)

# Spec Delta: verify-closure-read-window

## ADDED Requirements

### Requirement: Closure verification shall settle before it reports

`make verify-closure` SHALL re-read a merged PR's state and each claimed closing issue's state
within a bounded settle window before reporting a verdict, because GitHub applies the auto-close
of a `closes #n` reference asynchronously after the merge returns. The default window is 6 reads
spaced 3 seconds apart, configurable through `--window`/`--delay` or the
`VERIFY_CLOSURE_WINDOW`/`VERIFY_CLOSURE_DELAY` environment. Every re-read SHALL be printed with
its attempt number, and the exit codes SHALL be unchanged: 0 when every claimed reference is
closed, 1 naming the still-open reference when one remains open after the window, 2 when the PR
is not merged after the window.

#### Scenario: an issue that closes a moment after the merge

- **Given** a merged PR whose body closes `#482`
- **And** the first read of `#482` reports `OPEN` and the second reports `CLOSED`
- **When** `verify` runs
- **Then** it exits 0 and prints the re-read, never the FAIL line

#### Scenario: a genuinely unbound keyword still fails

- **Given** a merged PR whose body closes `#482`
- **And** every read of `#482` within the window reports `OPEN`
- **When** `verify` runs
- **Then** it exits 1 naming `#482` and the closing-keyword message

#### Scenario: the merge itself is still settling

- **Given** a PR whose first `pr view` reports `state: OPEN` and whose second reports `MERGED`
- **And** its closing reference is closed
- **When** `verify` runs
- **Then** it verifies the closure and exits 0 instead of returning 2

#### Scenario: a chore with no reference is quiet

- **Given** a merged PR with no `closingIssuesReferences`
- **When** `verify` runs
- **Then** it exits 0 without re-reading any issue

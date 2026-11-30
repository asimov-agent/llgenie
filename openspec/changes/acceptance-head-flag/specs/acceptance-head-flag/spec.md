# Spec delta: acceptance-head-flag

## ADDED Requirements

### Requirement: a current or ancestor proof is left unchanged

`scripts/acceptance_head_flag.py` MUST leave a `(proven: …)` marker unchanged when a sha it names is the given head or an ancestor of that head. A marker with no sha MUST be left unchanged.

#### Scenario: the named sha is the head

- **Given** an acceptance item proven at the same sha as the head
- **When** the helper classifies that sha
- **Then** the verdict is current and the line is not rewritten

#### Scenario: the named sha is an ancestor

- **Given** an acceptance item whose sha is an ancestor of the head
- **When** the helper classifies that sha
- **Then** the verdict is ancestor and the line is not rewritten

### Requirement: a stale sha is rewritten only when the command passes

The helper MUST rewrite a stale command marker to the given head only when the recorded command exits with the recorded rc. A command that exits with any other code MUST be left unchanged. A marker that cites a run id MUST be left unchanged. A marker that still names only a non-ancestor after that decision MUST still classify as stale.

#### Scenario: the command exits with the recorded rc

- **Given** a proven marker whose sha is not the head and is not an ancestor, and whose command is `true` with `rc=0`
- **When** that command exits 0
- **Then** the marker's sha is the given head

#### Scenario: the command fails

- **Given** the same stale marker
- **When** the command does not exit with the recorded rc
- **Then** the marker still names the old sha and the verdict says the command failed

#### Scenario: a non-ancestor stays stale

- **Given** a proven marker that names only a sha that is not the head and is not an ancestor
- **When** the helper classifies that sha
- **Then** the classification is stale

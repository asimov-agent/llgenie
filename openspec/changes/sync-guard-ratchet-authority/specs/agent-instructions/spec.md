## ADDED Requirements

### Requirement: The sync guard respects the ratchet's recorded row

`make sync-agent-profile` SHALL treat a tree copy that is smaller than the live profile's file as a
reviewed compression — not a truncation — exactly when that file has a row in
`data/agents-budget-baseline.json` and the tree measures that row, and SHALL refuse every other
smaller copy.

#### Scenario: A SOUL on its recorded row synces

- **Given** a profile whose `SOUL.md` is compressed to the line count recorded in
  `data/agents-budget-baseline.json`, and a live profile still holding the longer file
- **When** `make sync-agent-profile PROFILE=<profile>` runs without `FORCE=1`
- **Then** the sync writes the file, exits 0, and prints a `COMPRESSED` line naming the tree size,
  the live size and the recorded row

#### Scenario: A cut below the recorded row still refuses

- **Given** a `SOUL.md` whose recorded row is 50 lines and whose tree copy measures 45 lines
- **When** the sync runs
- **Then** it exits 3, names the tree bytes and the live bytes, and writes nothing

#### Scenario: A file with no row keeps the old refusal

- **Given** a tree file the ratchet has no row for, smaller than the live profile's copy and a prefix
  of it
- **When** the sync runs
- **Then** it prints `REFUSED` for that file and exits 3, exactly as before issue #6357

#### Scenario: The check reports a compression, not a truncation

- **Given** a profile where the only shrink is a file sitting on its recorded row
- **When** `make sync-agent-profile PROFILE=<profile> CHECK=1` runs
- **Then** the printed findings say `COMPRESSED` for that file, the truncation count is 0, and the
  reason line counts the blessed compression separately

### Requirement: A verified shrink re-records the row it needs

A lane that shortens an instruction file SHALL be able to move the ratchet's floor down with it, and
the guard's authority SHALL come from that re-recorded row rather than from a size ratio.

#### Scenario: The baseline verb moves the floor

- **Given** a `SOUL.md` recorded at 60 lines, compressed in the tree to 50 lines
- **When** `make agents-budget-baseline` runs and then `make check-agents-budget` runs
- **Then** the recorded row is 50, the budget gate exits 0, and the sync of that profile exits 0

#### Scenario: Growth past a shrunken row is still red

- **Given** a row re-recorded at 50 lines
- **When** the same file measures 60 lines again
- **Then** `make check-agents-budget` fails naming the growth and the sync no longer calls the file
  blessed

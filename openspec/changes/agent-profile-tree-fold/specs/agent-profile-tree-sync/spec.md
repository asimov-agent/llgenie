# Spec delta: agent-profile-tree-sync (issues #3537, #3540, #3541)

## ADDED Requirements

### Requirement: the agents tree never truncates live profile behaviour

For every lane profile under `agents/<profile>/`, the tree copy of every file the profile
carries SHALL be at least as long as the copy the live Hermes profile holds, so
`make sync-agent-profile PROFILE=<profile> CHECK=1` on a host with live profiles reports no
"would SHRINK the live profile" refusal. When a live file grows beyond its tree copy, the
live content MUST be folded back into `agents/<profile>/` byte-identically through a
normal issue -> OpenSpec change -> PR lane, never left as a host-only edit.

#### Scenario: fold a live-only improvement back into the tree

- **Given** a live profile file that is longer than its `agents/<profile>/` copy (the check
  prints `TRUNCATED?` and refuses the sync)
- **When** the owning lane folds the live bytes into the tree copy and the PR merges
- **Then** `make -s sync-agent-profile PROFILE=<profile> CHECK=1` reports zero SHRINK
  refusals for that profile, and the drift alarm for it stops re-filing

#### Scenario: the fold keeps every tree line

- **Given** the tree copy of a folded file
- **When** the fold is applied
- **Then** no behavioural line of the previous tree copy is dropped without a replacement
  carrying the same rule (the fold adds the live behaviour rather than subtracting tree
  behaviour), so the tree remains the superset and the one-way sync stays safe

#### Scenario: sync after the fold restores full parity

- **Given** the folded tree and a host whose live profile is provisioned from it via
  `make sync-agent-profile PROFILE=<profile>`
- **When** the check is re-run with `CHECK=1`
- **Then** it exits 0 with every file of the profile matching the tree byte for byte

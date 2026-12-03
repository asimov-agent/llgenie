# Spec Delta: acceptance-writeback-real-gate

## ADDED Requirements

### Requirement: The write-back re-evaluation shall be proven against the unchanged gate

The narrow write-back re-evaluation (`scripts/acceptance_writeback_reeval.py`) SHALL be exercised
by a test that runs the real `scripts/check_pr_acceptance.py` with the flags `mk/gates.mk` passes
(`--body-file`, `--base`, `--rev`) at the head the verdict cites. Only the gate's external reads
may be stubbed; the gate's decision logic shall run unchanged, so a write-back can never report a
verdict the gate did not produce.

#### Scenario: an unticked box stays red through the seam

- **Given** a scratch history whose head is a real commit and a stub `gh` that answers only for
  the linked issue
- **And** the linked issue's `## Acceptance criteria` carries one `- [ ]` item
- **When** the re-evaluation builds its check-run payload
- **Then** the payload's conclusion is `failure` and its text names the unticked item

#### Scenario: a proof measured at a non-ancestor head stays red

- **Given** the same scratch history, with a sibling commit that forks at the base and is therefore
  not an ancestor of the head
- **And** every criterion ticked, one of them proven at the sibling head
- **When** the re-evaluation runs the gate at the head the verdict cites
- **Then** the payload's conclusion is `failure`

#### Scenario: only a proof at the cited head turns the write-back green

- **Given** the same scratch history
- **And** every criterion ticked with a proof at the cited head
- **When** the re-evaluation runs the gate
- **Then** the payload's conclusion is `success` and the payload names that head

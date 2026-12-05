## ADDED Requirements

### Requirement: The re-eval consumer reads the cited head before judging it

The write-back re-eval SHALL make the cited PR head commit available to `make check-pr-acceptance` before running the gate, and SHALL NOT publish a verdict red-only because the squash range could not be read.

#### Scenario: head missing from the main checkout

- **Given** a checkout of `main` that does not contain the cited open PR head commit
- **When** the re-eval consumer runs the acceptance gate for that head
- **Then** it first fetches the PR ref (`git fetch --no-tags origin pull/<pr>/head`)
- **And** it runs the gate with the squash base only if the head is now readable

#### Scenario: head still unreadable after the fetch

- **Given** the fetch fails or the head remains absent from the checkout
- **When** the verdict is built
- **Then** the squash half is skipped for that call and the reason is printed
- **And** the conclusion follows the acceptance boxes and their head-anchored proofs

#### Scenario: an unticked box is still red without the squash half

- **Given** an issue whose `## Acceptance criteria` carries an unticked `- [ ]` item
- **When** the verdict is built with the squash half skipped
- **Then** the check-run conclusion is `failure`

#### Scenario: a proof measured at a non-ancestor head is still red

- **Given** a ticked criterion whose `(proven: …)` head is not the cited head and not an ancestor of it
- **When** the verdict is built with the squash half skipped
- **Then** the check-run conclusion is `failure`

### Requirement: The workflow fetch is explicit and the gate stays unchanged

The `acceptance-writeback-reeval` workflow SHALL fetch the cited head in its own step, and the acceptance gate implementation SHALL be untouched by this change.

#### Scenario: the workflow carries the fetch step

- **Given** the re-eval job of `.github/workflows/acceptance-writeback-reeval.yml`
- **When** the probe reports an eligible write-back
- **Then** a step fetches the cited PR head before the verdict step runs
- **And** `make check-workflows` validates the file

#### Scenario: the gate implementation is not modified

- **Given** the diff of this change
- **When** a reviewer inspects it
- **Then** `scripts/check_pr_acceptance.py` appears in no hunk

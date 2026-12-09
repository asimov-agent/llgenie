## ADDED Requirements

### Requirement: A profile's SOUL names every make target the lane runs

Every lane whose gate exists in the Makefile shall state that gate in its own `SOUL.md`, outside the
canonical fleet block, so the profile that boots in the agent image knows its entry points without
waiting for a pipeline to fire them.

#### Scenario: the documentation lane states its wiki index targets

- **Given** `agents/llgenie-documentation-maintainer/SOUL.md` on the current tree
- **When** the file is searched for `wiki-index-build`, `wiki-index-report`, `wiki-log-append` and
  `check-wiki-index`
- **Then** all four appear, in the lane's own section

#### Scenario: the documentation lane states the instruction-corpus budget

- **Given** the same SOUL
- **When** it is searched for `agents-budget-report` and `check-agents-budget`
- **Then** both appear with the ratchet rule: report prints, check reddens, grandfathered debt may only
  shrink

#### Scenario: the agent-image lane states the installer pin

- **Given** `agents/llgenie-ci-pipelines-maintainer/SOUL.md`
- **When** it is searched for `agent-image-installer-sha`
- **Then** it appears, with the instruction to re-measure and bump
  `ARG HERMES_INSTALL_SCRIPT_SHA` in the same commit when the pin reddens

#### Scenario: the status keeper states the log it reads

- **Given** `agents/llgenie-status-keeper/SOUL.md`
- **When** it is searched for `agent-wiki/log.md` and `make wiki-log-append`
- **Then** both appear

#### Scenario: the fleet block is untouched

- **Given** the SOUL files after the bullets are added
- **When** `make check-agent-profiles` compares each fleet block with `agents/standing-rules.md`
- **Then** it reports no fleet-block-drift finding

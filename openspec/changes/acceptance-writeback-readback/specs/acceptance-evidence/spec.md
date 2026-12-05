# Spec delta: acceptance-evidence

## ADDED Requirements

### Requirement: The acceptance write-back reads back the evidence it stamps

The `writeback` command of `scripts/acceptance_writeback.py` MUST, after PATCHing a body,
re-fetch that body and assert every `run=<id>` and head sha named in the verdict-ref is present
in the acceptance section. When `--pr` names a PR mirror, the same assertion applies to the PR
body. A missing token is a `BodyError` naming the body and the token — never a silent success.

#### Scenario: the stamp survives the write

- **Given** a verdict-ref citing a completed/success run and a measured head sha
- **When** `writeback` PATCHes the issue body (and, with `--pr`, the PR mirror body)
- **Then** each written body is re-read and the run token and head sha are found in the
  acceptance section, and the step prints `read-back OK` naming the body.

#### Scenario: the durable body loses the token

- **Given** a write whose PATCH lands a body with the cited `run=<id>` token stripped
- **When** the write-back reads the body back
- **Then** the step fails with a `BodyError` naming the body kind, the issue/PR number, and the
  missing token (issue #3503), so the write-back is not reported as completed.

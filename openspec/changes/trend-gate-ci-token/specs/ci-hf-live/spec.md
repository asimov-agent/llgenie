# ci-hf-live Specification

## ADDED Requirements

### Requirement: The trend-freshness-gate step is authenticated for filing
The `trend-freshness-gate` step of `.github/workflows/ci-hf-live.yml` SHALL set
`GH_TOKEN: ${{ github.token }}` in its step environment, so the gate's dedupe
read and issue filing run against the authenticated registry.

#### Scenario: The step carries the token
- **WHEN** the committed workflow is parsed by the hermetic workflow test
- **THEN** the trend-freshness-gate step's `env` contains `GH_TOKEN` and the
  test fails if that entry is removed

#### Scenario: Drift is ticketed, not just loud
- **WHEN** the gate detects a named drift in CI
- **THEN** the deduped refresh issue is filed and the step exits 0 instead of
  exiting 3 with "Refusing to file; no issue landed"

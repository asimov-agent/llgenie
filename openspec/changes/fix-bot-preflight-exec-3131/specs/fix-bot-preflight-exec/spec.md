## ADDED Requirements

### Requirement: the agent preflight is executable at the invoking commit

The preflight script MUST be committed with the executable bit when `mk/bots.mk` invokes it by path directly inside the agent image.

#### Scenario: a future commit drops the exec bit

- GIVEN a checkout where `scripts/agent_jev_preflight.sh` lacks any executable bit
- WHEN the agent-nerve regression suite runs
- THEN the exec-bit assertion fails a gate

### Requirement: a preflight failure is a non-success fix-bot outcome

When the preflight does not run, the fix-bot loop step MUST return its own non-zero exit code and the job MUST fail with no success or fixed marker.

#### Scenario: the preflight emits Permission denied

- GIVEN a redacted fix-loop log containing `scripts/agent_jev_preflight.sh: Permission denied`
- WHEN the guard step reads the log
- THEN it emits `::error::` and exits non-zero
- AND the loop step's own rc is propagated to the job

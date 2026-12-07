# Agent-model chain — the gate refuses a chain whose primary hop is dead

## MODIFIED Requirements

### Requirement: `make check-agent-model-chain` fails on a dead primary hop

`scripts/agent_model_chain_probe.py` SHALL identify the PRIMARY hop of the chain as the member
declared at `model.default` (falling back to the first declared member when no `model.default`
exists) and exit 1 when that hop is not live, in addition to exiting 1 when no declared hop is live.
Dead hops elsewhere in the chain SHALL remain printed findings that do not affect the exit code.
`make chain-probe-report` SHALL always exit 0.

#### Scenario: dead primary, live fallback

Given a chain whose `model.default` id is not in the catalog and never answers, and whose last
fallback id answers the Hermes-shaped request
When `scripts/agent_model_chain_probe.py` is run without `--report`
Then the probe exits 1
And the printed verdict names the primary id, the source `model.default`, and the endpoint's reason

#### Scenario: live primary, dead middle hop

Given a chain whose `model.default` id answers and whose alias hop is dead
When the probe is run without `--report`
Then the probe exits 0
And the dead alias is printed as a finding

#### Scenario: the report never blocks

Given a chain whose primary hop is dead
When the probe is run with `--report` (`make chain-probe-report`)
Then the probe exits 0
And it still prints the primary-hop finding and names the hop the fleet boots on

#### Scenario: a primary that answers only with the tag Hermes omits

Given a primary hop that 400s on the Hermes-shaped request and answers only once a `user=` tag is
added
When the probe is run without `--report`
Then the probe exits 1
And the finding names the request-shape defect (issue #6240)

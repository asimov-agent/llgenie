# Spec Delta: agent-model-chain-collapse

## MODIFIED Requirements

### Requirement: The fleet model chain shall consist of one free primary and the paid model LAST

`agents/hermes-base-config.yaml` SHALL declare exactly one free primary model
(`upstage/solar-mini-4-5:free`) and a single fallback hop, the paid
`deepseek/deepseek-v4-flash-0731`, in LAST position. `scripts/agent_model_pin.py` SHALL referee
that shape: the primary id is `PRIMARY_MODEL` at `model.default`, every other chain member is
declared in `fallback_providers` in alias-declaration order, and no paid id may appear before the
last entry (issues #2929, #6359).

#### Scenario: the chain the fleet boots is one free hop then the paid hop

- **Given** `agents/hermes-base-config.yaml` on a branch where the chain pins
  `upstage/solar-mini-4-5:free` and `deepseek/deepseek-v4-flash-0731`
- **When** `make check-agent-model` runs the pin referee
- **Then** the referee reports OK with zero findings: `model.default` names the primary id, the
  fallback list is the non-primary alias models in declared order, and the paid id is LAST
- **Test:** `test_the_collapsed_chain_passes_the_referee`

#### Scenario: a paid hop in the middle is still a finding

- **Given** a chain whose `fallback_providers` is `[<paid id>, <free id>]`
- **When** the referee reads it
- **Then** it reports that the paid fallback is not LAST
- **Test:** `test_a_paid_fallback_before_the_last_entry_is_a_finding`

#### Scenario: a retired id left in the chain is named by the catalog gate

- **Given** a chain member that is not in the live catalog and is not declared in
  `model.catalog_known_absent`
- **When** `make check-agent-model-catalog` runs against the catalog payload
- **Then** the gate reports a FINDING naming that id and exits 1
- **Test:** `test_an_undocumented_absent_member_is_a_finding`

### Requirement: The chain shall carry no retired-hop bookkeeping

Because every declared member of the collapsed chain is live, `agents/hermes-base-config.yaml`
SHALL NOT carry `documented_duplicate_issue` or `catalog_known_absent`, and
`scripts/agent_model_pin.py` SHALL NOT grandfather a duplicate id (issues #3026, #3087 are
retired by this change).

#### Scenario: the referee no longer needs a documented duplicate

- **Given** the collapsed chain, where no model id appears twice
- **When** `make check-agent-model` runs
- **Then** the config has no `documented_duplicate_issue` key and the referee reports no repeat
  finding
- **Test:** `test_the_collapsed_chain_needs_no_duplicate_declaration`

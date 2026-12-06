## ADDED Requirements

### Requirement: Every hop of the fleet chain names a provider that carries a Portal identity

The fleet model chain SHALL declare each Nous hop through one named custom provider whose
`extra_body.tags` include a `user=<identity>` tag, so the request the endpoint receives carries the
identity it requires.

#### Scenario: the chain's hops all resolve through the portal provider

- **Given** `agents/hermes-base-config.yaml` declares the default model, its aliases and the
  fallback list
- **When** `make check-agent-model` runs
- **Then** every Nous hop names provider `nous-portal`, and a hop naming any other provider is
  reported as a finding (issue #6240)

#### Scenario: the provider entry declares an identity

- **Given** `providers.nous-portal` in the base config
- **When** the identity is read by `make portal-tags-report`
- **Then** the printed tag set contains a `product=` tag and a `user=` tag with a non-empty value

### Requirement: The base-config writer lands the portal provider

`scripts/apply_hermes_base_config.py` SHALL write the `providers.nous-portal` entry into the global
Hermes home and into every `llgenie-*` lane profile, and SHALL report a home whose entry drifts from
the base config.

#### Scenario: a lane profile whose portal entry drifted

- **Given** a profile home whose `providers.nous-portal` differs from the base config
- **When** the drift check runs
- **Then** that home is named, and applying the base config makes it match byte for byte

### Requirement: The gate reddens a rejected request shape

`make check-portal-tags` SHALL exit 1 when no `user=` identity is declared, or when a live probe
using the declared tags is rejected for the shape; it SHALL exit 0 when the shape is accepted, and
SHALL treat a model-level 404 or an account-level 402 as a shape success rather than a tag finding.

#### Scenario: a missing identity tag is a finding

- **Given** a chain whose `providers.nous-portal` declares tags with no `user=` entry
- **When** `make check-portal-tags` runs
- **Then** the gate exits 1 and names the missing identity tag

#### Scenario: the endpoint rejects the shape

- **Given** a declared tag set and a key available on the wire
- **When** the probe receives HTTP 400 with "missing user tag"
- **Then** the gate exits 1 and reports the rejection as a request-shape finding

#### Scenario: the probe has no key

- **Given** `NOUS_API_KEY` is not set in the environment
- **When** `make check-portal-tags` runs
- **Then** the declaration is still checked, the wire probe is reported as skipped, and the gate
  exits 0 when the declaration is sound

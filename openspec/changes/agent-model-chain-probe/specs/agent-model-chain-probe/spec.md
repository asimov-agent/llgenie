# Spec Delta: agent-model-chain-probe

## ADDED Requirements

### Requirement: The publish lane shall probe every declared model-chain member before building the image

`make check-agent-model-chain` SHALL read the chain declared in `agents/hermes-base-config.yaml`
(the primary, every alias, and the fallback list, deduped by first declaration) and for each member
measure whether the live Nous catalog lists it, whether its declared `context_window` equals the
catalog's published `context_length`, and whether a minimal chat request answers. The gate SHALL exit 1
only when **no** declared member answers the request Hermes itself sends: a dead hop beside a live one
is printed as a finding and is not fatal, because the chain still runs. `make chain-probe-report` SHALL
print the same census and exit 0. `.github/workflows/publish-agent-image.yml` SHALL run the gate before
`make publish-agent-image`.

#### Scenario: a chain whose ids all answer passes

- **Given** a chain home whose every declared id is listed in the catalog, budget-matched, and answered
  by a probe
- **When** `verdict` is evaluated over those members
- **Then** the finding list is empty and `make check-agent-model-chain` exits 0

#### Scenario: an id the endpoint no longer has is named as a dead hop

- **Given** a chain member the catalog does not list and the probe answers 404
- **When** `verdict` is evaluated
- **Then** the findings name that id, the section(s) that declare it, and the endpoint's status and reason

#### Scenario: a grandfathered absence is still a dead hop

- **Given** a member whose absence is recorded in `model.catalog_known_absent` as issue `#3087`
- **And** the probe returns 404 for it
- **When** `verdict` is evaluated
- **Then** the finding calls it a dead hop and cites `#3087` rather than excusing it

#### Scenario: one live hop is enough to keep the gate green

- **Given** a chain in which one member answers and another is listed but refused
- **When** `verdict` is evaluated
- **Then** the refused member is a finding, the answering member is in the live set, and the gate exits 0

#### Scenario: a declared budget that disagrees with the catalog is a finding

- **Given** a member the catalog lists with `context_length` 524288
- **And** the chain home declares `context_window: 1048576` for it
- **When** `verdict` is evaluated
- **Then** the findings state both numbers and call the declared budget wrong

#### Scenario: a transport hiccup is never called a dead chain

- **Given** a catalog-listed member whose probe returns 500
- **When** `verdict` is evaluated
- **Then** the member is printed as inconclusive and no finding is recorded for it

#### Scenario: a chain with no declared ids refuses to pass vacuously

- **Given** a chain home that declares no model ids
- **When** `load_chain` is called on it
- **Then** the probe exits with a message that it refuses to pass vacuously

### Requirement: The probe shall measure the request shape Hermes actually sends

The first request per member SHALL carry exactly the tag set Hermes builds
(`product=hermes-agent`, `client=hermes-client-v<version>`; `agent/portal_tags.py::nous_portal_tags`),
which the Portal 400s "missing user tag" (measured 2026-12-06T12:15Z, issue #6240). Only if that request
fails does the probe retry with a `user=<identity>` tag taken from `--user-tag`,
`LLGENIE_PROBE_USER_TAG`, or `model.probe_user_tag`, so the two distinct causes - a gone id and a
rejected request shape - cannot be confused. A member that answers only with the identity tag SHALL be a
finding and SHALL NOT count as a live hop. When no key or no identity is available, the probe SHALL
measure catalog membership and report reachability as inconclusive rather than inventing a verdict.

#### Scenario: the first request is Hermes's own, tag set and all

- **Given** a model id and the Hermes tag set
- **When** `probe_payload` is called with it
- **Then** the tags are `product=hermes-agent` and `client=hermes-client-v0.23.2` and carry no `user=` tag

#### Scenario: an id that answers only with a user tag is a shape finding, not a live hop

- **Given** a member whose Hermes-shaped request 400s with "missing user tag" and whose identity-tagged
  retry returns a choice
- **When** `verdict` is evaluated
- **Then** the finding names the id, quotes the 400 reason, cites issue `#6240`, and the member is absent
  from the live set

#### Scenario: every hop needing the tag Hermes omits leaves the gate red

- **Given** a chain in which every member 400s on the Hermes shape and answers only with the identity tag
- **When** `verdict` is evaluated
- **Then** the live set is empty and `make check-agent-model-chain` exits 1

#### Scenario: a member that could not be probed is not called refused

- **Given** a member the catalog lists and no probe was run for it
- **When** `verdict` is evaluated
- **Then** it produces no finding and is counted live on membership alone

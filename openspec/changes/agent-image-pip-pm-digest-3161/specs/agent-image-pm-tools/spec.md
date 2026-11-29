## ADDED Requirements

### Requirement: In-place edits of a PM tool entry re-record the realized digest

A build step that modifies bytes inside a PM-published tool entry SHALL leave PM's recorded tree
digest equal to the realized bytes before any later step calls `sync_venv`. The re-record SHALL use
PM's own `tree_digest` and `Facts.record` APIs and SHALL NOT reinstall, skip a plugin enable, or
weaken a gate.

#### Scenario: pip is upgraded inside the PM-managed python entry

- **WHEN** `install_hermes_ci.sh` has published `${HERMES_HOME}/tools/python-*` in a Docker layer
  and the pip guard then upgrades pip inside that entry
- **THEN** the guard re-records the entry's realized digest before the layer finishes, and a later
  `hermes plugins enable nerve` finds a current entry and performs no python republish

#### Scenario: the pip upgrade fails

- **WHEN** any interpreter's pip upgrade or vendored-msgpack assertion fails
- **THEN** the guard exits non-zero before recording any digest and the image build fails

### Requirement: the pip upgrade shares the Hermes install layer

The agent Dockerfile SHALL invoke the pip guard from the same `RUN` instruction that invokes
`install_hermes_ci.sh`. No later `RUN` instruction SHALL mutate a PM-published python entry.

#### Scenario: Docker overlay rename would cross a layer

- **WHEN** a PM republish is nevertheless triggered after the guard ran
- **THEN** the `.previous-` rename stays inside the layer that published the entry, so it cannot
  return `[Errno 18] Invalid cross-device link`

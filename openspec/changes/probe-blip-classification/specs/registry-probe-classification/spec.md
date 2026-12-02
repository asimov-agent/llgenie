## ADDED Requirements

### Requirement: the dispatch, move-verification and publish-wait probes classify a blip

The engine producer dispatch (`scripts/engine_build_trigger.py`), the alias move
verification (`scripts/engine_alias_move.py`) and the install publish wait
(`scripts/install_engine_launchers.py`) SHALL read the registry through
`engine_image.probe_digest`, retrying a registry that could not be reached
(`ENGINE_PROBE_ATTEMPTS`, default 3, with `ENGINE_PROBE_BACKOFF`, default 2.0 s)
before deciding, and SHALL never report an unanswered probe as a missing image.

#### Scenario: an inconclusive published-skip probe dispatches nothing

- **WHEN** the published-skip probe for a repinned cell fails on transport on every
  attempt
- **THEN** `_published()` reports the cell inconclusive, the trigger prints `INCONCLUSIVE`
  naming the registry being unreachable, and no `engine-build push=true` dispatch is made

#### Scenario: a blip after a successful alias move is inconclusive, not a failed move

- **WHEN** the alias PUT succeeds and the post-move digest probe never answers because the
  registry is unreachable
- **THEN** the move prints `INCONCLUSIVE` naming the ref and the unreachable registry, and
  never prints a digest-mismatch `FAIL`

#### Scenario: an unanswered publish wait names the transport

- **WHEN** a publish-wait probe never resolves and its failure is classified as the registry
  being unreachable
- **THEN** the verdict line for that cell reads `UNREACHABLE` with the probe reason, not
  `NOT FOUND`

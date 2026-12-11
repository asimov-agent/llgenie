## ADDED Requirements

### Requirement: The bump producer honours a per-engine pin hold

The bump producer SHALL consult `data/engine-pin-holds.json` before writing a pin and SHALL NOT pick
a tag at or above the engine's `below` release. WHEN an engine carries a hold THEN its bump PR body
SHALL state the hold and the issue behind it.

#### Scenario: a held engine stops below the hold

- **Given** upstream tags v0.2.22, v0.2.23, v0.2.24 and v0.2.28 and a hold below v0.2.24
- **When** the producer resolves the newest tag for the held engine
- **Then** it answers v0.2.23, while an unheld engine answers v0.2.28
- **Test:** `tests/test_engine_pins_hold.py::test_the_bump_producer_never_picks_a_tag_the_hold_forbids`

#### Scenario: the PR body names the hold

- **Given** a bump body rendered for a held engine and one for an unheld engine
- **When** both are rendered
- **Then** only the held engine's body carries the `Pin hold` line with its release and issue
- **Test:** `tests/test_engine_pins_hold.py::test_the_bump_pr_body_states_the_hold`

#### Scenario: the committed pin respects the hold

- **Given** the strata skill and its committed params
- **When** the pin is read
- **Then** it is below the hold's release and the skill states the reason
- **Test:** `tests/test_engine_pins_hold.py::test_strata_is_held_below_the_release_whose_help_crashes`

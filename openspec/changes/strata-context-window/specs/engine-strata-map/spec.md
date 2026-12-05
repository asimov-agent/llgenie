# engine-strata-map

## ADDED Requirements

### Requirement: The committed Strata map carries each family's trained context window

`data/strata_models.json` SHALL carry, for every family, the context length the model was trained
for (`context`, a positive integer) and the ladder of contexts the engine offers (`context_options`),
both **derived from the pinned `setup.py`** the map is generated from — never from a constant written
into llgenie. A family whose own table names a different window SHALL carry that one.

`make sync-strata-models` is the only writer. If the pinned source names no trained window, `sync`
SHALL fail loudly and name the source it read, rather than emit a map with a guessed number.

#### Scenario: the map carries the window at the current pin

Given the vendored Strata `setup.py` at the pin the Strata skill declares
When  `make sync-strata-models` regenerates `data/strata_models.json`
Then  every family entry carries a positive integer `context`
And   every family entry carries the `CONTEXTS` ladder as `context_options`
And   the qwen family's `context` is 262144, read from the pinned source

- **Test:** `tests/test_strata_context_window.py::test_the_committed_map_carries_a_window_for_every_family`

#### Scenario: the checker fails when the window is lost

Given a `data/strata_models.json` whose families lack a `context` field, or carry a non-positive one
When  `make check-strata-models` runs its family shape check
Then  the check exits non-zero and names the offending family

- **Test:** `tests/test_strata_context_window.py::test_the_shape_rule_requires_a_positive_window`

#### Scenario: a consumer asks without touching the Hub

Given the committed map only, with no network and no Hub call
When  a caller asks what window a Strata family can serve
Then  the answer is that family's trained context as written by `sync`

- **Test:** `tests/test_strata_context_window.py::test_a_consumer_reads_the_window_from_the_map_alone`

### Requirement: The window is derived, not hard-coded

The trained window SHALL come from the pinned `setup.py`'s own definition of it. `extract()` SHALL
read it from the module's `CONTEXTS` ladder and its rope-extension definition (the `trained`
parameter of `derived_factor`/`resolve_rope`), and SHALL NOT contain a literal context number for
Strata. A pin whose source spells the window differently SHALL still be read, and a pin that names
no window SHALL be rejected with a message naming the file.

#### Scenario: a pin that renames the constant is still read

Given a fixture `setup.py` that names its trained window through a different function signature
When  `sync --src <fixture>` generates the map from it
Then  the family entries carry that fixture's window, not llgenie's remembered one

- **Test:** `tests/test_strata_context_window.py::test_the_window_comes_from_the_source_not_from_a_literal`

#### Scenario: a pin that names no window fails closed

Given a fixture `setup.py` with a `CONTEXTS` ladder but no trained length anywhere
When  `sync --src <fixture>` runs
Then  it exits non-zero and names the source file it could not read a window from

- **Test:** `tests/test_strata_context_window.py::test_a_source_with_no_named_window_is_refused`

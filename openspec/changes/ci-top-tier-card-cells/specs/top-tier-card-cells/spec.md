## ADDED Requirements

### Requirement: The top-tier stage measures the fit gate on more than one pinned card

The top-tier stage shall measure the fit gate on every card size pinned in the Makefile, and each
card size shall report under its own check name. No card size shall be invented inside a test body.

#### Scenario: a CI cell measures its own card

- **Given** the `top-tier` job in `.github/workflows/pipeline.yml` has a `card` matrix axis with at
  least two pinned sizes
- **When** a cell runs
- **Then** its step calls `make ci-top-tier CARDS=<that card>`, so the battery for that cell measures
  exactly that card and reports a check name carrying the card value

#### Scenario: the stage run without a cell covers every pinned card

- **Given** `make ci-top-tier` is invoked with no `CARDS` argument
- **When** the stage runs
- **Then** the acceptance battery runs once for every card in `TOP_TIER_CARDS` (16, 8 and 48 GiB by
  default) before the serve/cli legs

#### Scenario: the heavy legs are not paid twice

- **Given** the `top-tier` job has several card cells
- **When** the stage runs a non-primary card
- **Then** `ci-top-tier-serve-legs` is not invoked for that card, and it runs once on the primary card

### Requirement: The card pin reaches the fit gate as RAM bytes

`make test-top-tier-ci` shall derive `LLAMA_RAM_BYTES` from `CARD_GIB`, and an unknown `CARD_GIB`
shall fail the stage naming the known pins.

#### Scenario: an unknown card pin is a failure, not a fallback

- **Given** `make test-top-tier-ci CARD_GIB=7` is run
- **When** the recipe expands
- **Then** the stage prints `unknown CARD_GIB=7 - the pinned cards are 8, 16 and 48 GiB` and exits
  non-zero

### Requirement: The acceptance tests follow the stage's pin

The top-tier acceptance cases shall read the card the stage pinned instead of setting their own, so
the 8 GiB cell measures the 8 GiB band.

#### Scenario: the low-end family case asserts against the pinned card

- **Given** the stage pinned `CARD_GIB=8`
- **When** `test_family_dry_run_known_lowend_one_provider` evaluates its fit assertion
- **Then** `pinned_card` is the value the stage exported, and every candidate row is checked against
  that card's weight space

### Requirement: Every card the mapping defines has a CI cell

The card axis shall schedule every `CARD_BYTES_<n>` pin defined in `mk/tests.mk`, so a card class the
repository claims to support is never carried in code without a measurement.

#### Scenario: the 48 GiB pin gets its own cell

- **Given** `mk/tests.mk` defines `CARD_BYTES_48 = 51539607552`
- **When** the `top-tier` job's `card` matrix is read
- **Then** it contains 48, and that cell calls `make ci-top-tier CARDS=48`

#### Scenario: a mapping pin with no cell is a failure

- **Given** a `CARD_BYTES_<n>` pin exists in `mk/tests.mk`
- **When** the axis test compares the mapping pins with the workflow matrix
- **Then** the test fails, naming both sets

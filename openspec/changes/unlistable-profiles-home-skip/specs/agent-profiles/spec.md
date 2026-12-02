# unlistable-profiles-home-skip

## ADDED Requirements

### Requirement: A base with no read bit cannot answer the live-profile probe

The profile gate SHALL classify a directory with no read bit as unlistable regardless of the uid
running the check. Root's ability to bypass mode bits SHALL NOT turn such a directory into a
valid profiles home. A listable directory holding `<name>/SOUL.md` SHALL still be accepted and
compared.

#### Scenario: a mode-111 base is rejected under root

- **GIVEN** a profiles home holding a profile but carrying mode `111`
- **WHEN** `holds_a_profile` probes that base
- **THEN** it returns `False` even though the test image runs as root
- **Test:** `tests/test_agent_profiles.py::test_an_unlistable_base_is_rejected_even_when_root_can_list_it`

#### Scenario: an unlistable base takes the loud skip path

- **GIVEN** `$HERMES_PROFILES_HOME` names a mode-111 directory
- **WHEN** `guard.main(["check", ...])` runs in the test image
- **THEN** it exits 0, prints `SKIPPED` with the rejected directory and `$HERMES_PROFILES_HOME` on stderr, and the OK line says `tree checks only, LIVE RULEBOOKS NOT COMPARED`
- **Test:** `tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected`

### Requirement: The gate keeps comparing a readable live tree

The hardening SHALL NOT soften the real live comparison: a readable profiles home with a live
SOUL that exceeds the tree SHALL still fail with `FAIL live-longer`.

#### Scenario: a readable live tree is still compared

- **GIVEN** a readable live mirror whose SOUL extends the tree's SOUL
- **WHEN** the gate checks that tree
- **THEN** it exits 1 and names the `FAIL live-longer` finding
- **Test:** `tests/test_agent_profiles.py::test_the_hardened_probe_still_reds_a_live_soul_longer_than_the_tree`

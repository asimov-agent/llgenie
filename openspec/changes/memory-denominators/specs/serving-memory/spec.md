## ADDED Requirements

### Requirement: One function per memory question, and each decision names its denominator

The serving path SHALL answer "how much memory can this launch use" with
`detect_server.detect_card_ram_bytes()` and "how much RAM does this machine have" with
`detect_server.system_ram_bytes()`, and SHALL not carry a second implementation of either.
A card-class decision whose card is unset SHALL resolve through the card detector, never
through the system figure.

#### Scenario: A discrete card and the machine report different numbers

- **GIVEN** a host with a 16 GiB NVIDIA card and 62 GiB of system RAM
- **WHEN** both `detect_card_ram_bytes()` and `system_ram_bytes()` are asked
- **THEN** the card answer is 16 GiB and the system answer is 62 GiB

#### Scenario: A card decision left unresolved asks the card

- **GIVEN** `mtp_depth_for_card` is called with no explicit card and the card detector
  reports a 16 GiB card while the machine has 62 GiB of RAM
- **WHEN** the MTP depth is derived
- **THEN** the 16 GiB bin (depth 1) applies, not the bin 62 GiB would select

#### Scenario: A cardless host falls through to system RAM by one path

- **GIVEN** a host with no discrete GPU (unified memory or CPU-only) whose RAM is readable
- **WHEN** the launch memory is resolved
- **THEN** it equals the machine's RAM, via `system_ram_bytes()` — the only fallback path

#### Scenario: A storage decision names the host RAM as its denominator

- **GIVEN** a 16 GiB card on a 62 GiB host and a 40 GiB model file
- **WHEN** the tier folder for that file is chosen
- **THEN** the folder follows the host RAM (48GB), and the docstring states that the
  denominator is host RAM because the folder is a storage label, not a launch budget

# semgrep-rules-count-parity — spec of record

## ADDED Requirements

### Requirement: parity assertion against the committed pack
The scan's admission gate MUST compare the committed Semgrep pack's `- id:` rule count with
`digests.json:semgrep.rules_count`, using the same counting rule as the refresh writer
(`scripts/semgrep_rules.py::rules_count`), and MUST fail when they disagree, naming both
numbers and the pack path.

#### Scenario: committed pack shrinks without a count re-stamp
- **Given** a committed pack whose rule block was removed and whose `rules_sha` was re-stamped to match the new bytes, while `rules_count` still records the older higher number
- **When** the admission gate runs
- **Then** it returns non-zero and the output names both the recorded count and the actual count
- **Test:** `tests/test_security_scan.py::test_check_reds_a_shrunk_pack_with_restamped_sha`

#### Scenario: recorded count is not an integer
- **Given** a `digests.json` whose `semgrep.rules_count` is a non-empty but non-numeric value
- **When** the admission gate runs
- **Then** it returns non-zero and names the offending value
- **Test:** `tests/test_security_scan.py::test_check_reds_a_non_integer_rules_count`

### Requirement: parity is not a roster
The gate MUST NOT assert a fixed rule-id list or a fixed count literal: a legitimate refresh
that adds a rule and re-stamps both `rules_sha` and `rules_count` MUST stay green, and an
unmodified tree with matching sha and count MUST stay green.

#### Scenario: legitimate added-rule extension
- **Given** a copied pack with one extra `- id:` rule whose `rules_sha` and `rules_count` are both re-stamped to the new bytes/count
- **When** the admission gate runs
- **Then** it returns zero and the output names no parity problem
- **Test:** `tests/test_security_scan.py::test_check_green_on_a_restamped_extension`

#### Scenario: unmodified tree
- **Given** the shipped pack and `digests.json` unchanged
- **When** the admission gate runs
- **Then** the parity assertion does not red
- **Test:** `tests/test_security_scan.py::test_check_green_on_unmodified_parity_tree`

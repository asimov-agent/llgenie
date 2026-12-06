# Strata engine verify probe

## ADDED Requirements

### Requirement: The probe reports a missing build stamp as a failure
The strata verify probe MUST exit non-zero, and print `MISSING-BUILD-STAMP`, when
`engine/BUILD.json` is not present in the image, so the return code — not the stdout — carries the
verdict (issue #6231).

#### Scenario: the stamp is absent
- **Given** a tree where `engine/BUILD.json` does not exist next to `engine/strata`
- **When** the probe script runs under `bash`
- **Then** it exits 1 and its stdout contains `MISSING-BUILD-STAMP`

#### Scenario: the stamp is present
- **Given** a tree whose `engine/BUILD.json` holds `{"source": "local", "src": "abc123"}`
- **When** the probe script runs under `bash`
- **Then** it exits 0 and its stdout contains the stamp, the `---` separator, and the zmm count

### Requirement: The parser names the image it could not read
`parse_strata_probe(stdout, tag)` MUST raise an `AssertionError` naming the tag and
`engine/BUILD.json` when the stdout has no separator, and MUST return the stamp dict and the integer
zmm count when it does.

#### Scenario: an unreadable stdout
- **Given** the stdout of a probe whose stamp file was missing
- **When** `parse_strata_probe` is called with the image tag
- **Then** it raises an `AssertionError` whose message names both the tag and the missing file

#### Scenario: a readable stdout
- **Given** a stdout of the form `<json>\n---\n0`
- **When** `parse_strata_probe` is called
- **Then** it returns the parsed stamp and the count `0`

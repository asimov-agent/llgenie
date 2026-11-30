# agent-profiles-skip

## ADDED Requirements

### Requirement: the unlistable-base test forces the probe's OSError instead of relying on mode bits

The test for a live-profile base that cannot be listed MUST make that condition deterministic under every uid. A `chmod(0o111)` directory is readable by the container's root user, so the test MUST monkeypatch `Path.iterdir` to raise `PermissionError` for the fixture's profiles base and delegate every other path to the real method.

#### Scenario: root takes the SKIPPED path

- **Given** a mirrored tree with `HERMES_PROFILES_HOME` pointing at the fixture profiles base
- **And** `Path.iterdir` raises `PermissionError` for that base
- **When** `guard.main(["check", "--root", str(root)])` runs as root
- **Then** stderr carries `SKIPPED`, the rejected base path and `$HERMES_PROFILES_HOME`
- **And** stdout carries `tree checks only, LIVE RULEBOOKS NOT COMPARED`
- **Test:** `tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected`

#### Scenario: a uid-mapped run takes the same path

- **Given** the same fixture and `iterdir` seam
- **When** the test runs with a non-root uid
- **Then** the same four assertions hold and the verdict does not depend on container user
- **Test:** `tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected`

### Requirement: the gate's live-profile behaviour is unchanged

The fix MUST NOT change `holds_a_profile()`, `snapshot_caveat()`, `main()` or `make check-agent-profiles`. A base that really can be listed MUST still be used as the live reference.

#### Scenario: an actually listable base is still compared

- **Given** a live base that the process can list
- **When** the check runs
- **Then** the live rulebooks are compared and no `SKIPPED` line is printed for that base
- **Test:** `tests/test_agent_profiles.py` (unchanged live-comparison cases)

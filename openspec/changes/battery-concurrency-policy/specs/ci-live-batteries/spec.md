## ADDED Requirements

### Requirement: A live battery SHALL measure the head it landed on

Every workflow named by the landing checker's battery roster (`scripts/post_merge_live_check.py::BATTERIES`) SHALL declare a concurrency group keyed to the head it measures (`github.sha` for a push to `main`) or to the run itself (`github.run_id` for a scheduled probe), and SHALL keep `cancel-in-progress: false`.

#### Scenario: a burst of merges does not drop a landing's battery run

- **Given** two pushes to `main` land seconds apart, each with its own head sha.
- **When** the battery workflow starts for the second push.
- **Then** the first push's run is in a different concurrency group and is not cancelled, so each landing head has a run of its own.

#### Scenario: a scheduled probe is not cancelled by a merge

- **Given** a scheduled battery run is queued while a push run for a new head is created.
- **When** GitHub evaluates the concurrency groups.
- **Then** the scheduled run keeps its own group (keyed by `github.run_id`) and concludes rather than being cancelled.

#### Scenario: an in-flight run is never cancelled

- **Given** a battery workflow's `concurrency` block.
- **When** the validator reads it.
- **Then** `cancel-in-progress` is `false`, because a bot never cancels an in-progress run (issue #275).

### Requirement: The workflow validator SHALL name a battery that measures a sibling head

`scripts/check_workflows.py` SHALL derive the battery roster from `scripts/post_merge_live_check.py::BATTERIES` and fail when a battery's concurrency group is a bare literal or when `cancel-in-progress` is `true`, with the finding naming the file and the offending group.

#### Scenario: a bare group in a battery is a finding

- **Given** a battery workflow whose concurrency block reads `group: registry-liveness` with no expression.
- **When** `make check-workflows` runs.
- **Then** the validator emits a finding naming that workflow and its group, and exits non-zero.

#### Scenario: the roster is derived, not a literal list

- **Given** a battery added to `scripts/post_merge_live_check.py::BATTERIES`.
- **When** the validator runs.
- **Then** that workflow is judged by the same rule without any change to the validator's roster.

### Requirement: The landing record SHALL name the head the cited run measured

`scripts/post_merge_live_check.py` SHALL report the `head_sha` of the run it cites for each battery and SHALL exit non-zero when that head is not the current `main` tip.

#### Scenario: the newest run measured an older head

- **Given** a battery whose newest completed `main` run is headed at a sha other than the current `main` tip.
- **When** `make post-merge-live-check` runs.
- **Then** the battery is reported red with a note naming both shas, and the command exits 1.

#### Scenario: the run measured the landing head

- **Given** a battery run whose `head_sha` equals the current `main` tip and whose conclusion is `success`.
- **When** the landing check runs.
- **Then** the line names the run id, the event, the conclusion and the head sha, and the check exits 0.

### Requirement: A verdict test SHALL patch every live seam it reads

Every test in `tests/test_post_merge_live_check.py` that calls `post_merge_live_check.main()` SHALL patch
the run seam and the tip seam (`main_runs` and `main_tip`), so the exit code under test comes from the
seam being exercised and not from the environment the test happens to run in.

#### Scenario: a red-battery test leaves the tip seam live

- **Given** a test that patches `main_runs` only and calls `main([])`.
- **When** the unit suite runs in the CI container, where `gh` is not on the PATH.
- **Then** the verdict exits 2 (`CANNOT READ`) instead of the asserted 1, and the module's own guard names the test.

#### Scenario: the guard reads the module's own source

- **Given** a new test that calls `pmc.main([])` with neither a direct `main_tip` patch nor a `_runs` helper call.
- **When** `pytest tests/test_post_merge_live_check.py` runs.
- **Then** `test_no_live_seam_is_left_unpatched_in_the_live_check_tests` fails naming that test, and the lane reddens.

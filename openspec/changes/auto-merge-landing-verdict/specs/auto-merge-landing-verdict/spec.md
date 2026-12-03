# auto-merge-landing-verdict

## ADDED Requirements

### Requirement: the landing lane reports the merge and the closure read as two halves with distinct exit codes

`make auto-merge` (`scripts/auto_merge.py`) MUST end every merge path with a landing verdict that names
the two halves of a landing — the merge, and the proof that the merge closed what the PR claimed — and
returns a distinct exit code for each outcome: `0` when the PR landed AND every claimed closing reference
is closed, `3` when the PR landed but the closure read failed, and `2` when the PR is not merged. `1` MUST
NOT be a landing exit code. The verdict MUST print, on stdout, which half is which, so the lane's own
output says a landing succeeded even when the closure half failed.

WHEN a PR merges and a closing reference is still OPEN,
THEN the lane prints `landing OK (merged at <sha>)` and `closure unverified: #<n>` and exits `3`,
AND never reports the landing as a failed merge.

#### Scenario: merged with an open reference is a closure failure, not a landing failure

- **Given** a PR that merged whose `closingIssuesReferences` still shows an issue OPEN
- **When** `make auto-merge` runs the landing verdict inline
- **Then** the exit code is `3`, not `1`
- **And** the printed output names the landing as OK and the closure read as unverified
- **Test:** `tests/test_auto_merge.py::test_a_landed_merge_with_an_open_reference_exits_3_not_1`

#### Scenario: a not-merged read is a different half

- **Given** a PR whose state is not MERGED
- **When** the landing verdict runs
- **Then** it exits `2` and names the merge half as the one that did not happen
- **Test:** `tests/test_auto_merge.py::test_a_not_merged_landing_verdict_exits_2_and_names_the_merge_half`

### Requirement: the CI lane gives the closure read its own step and its own exit path

The `merge` job of `.github/workflows/auto-merge.yml` MUST run `make auto-merge` with `CLOSURE_STEP=1`
(so the merge step's exit code is the merge decision alone) and MUST run the closure read as a separate
step named for the closure half, gated on the merge step emitting `landed=true`. With `--closure-step`,
`scripts/auto_merge.py` MUST NOT perform the closure read and MUST write `landed=true` to `$GITHUB_OUTPUT`
when a merge landed (including a merge a sibling run already made).

WHEN a PR merges and its closing reference is still OPEN at the merge step
THEN the merge step exits `0` with `landed=true`
AND the step `verify the merged PR closed its issues` runs and is the step that fails.

#### Scenario: the merge step lands green while the closure step carries the failure

- **Given** the `merge` job's steps in `.github/workflows/auto-merge.yml`
- **When** they are read
- **Then** the merge step passes `CLOSURE_STEP=1`
- **And** a separate step runs `make verify-closure` gated on `steps.merge.outputs.landed`
- **Test:** `tests/test_auto_merge.py::test_the_merge_lane_splits_the_merge_step_from_the_closure_step`

#### Scenario: the split does not weaken the gate

- **Given** a green, CLEAN PR whose closing reference never bound
- **When** the lane runs with `--closure-step`
- **Then** the merge step reports `landed=true` and exits 0
- **And** the closure step's own `make verify-closure` read is what fails, with its own exit code
- **Test:** `tests/test_auto_merge.py::test_the_closure_step_still_reds_an_unbound_keyword_at_its_own_exit_code`

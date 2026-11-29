# published-image-scan-coverage

## ADDED Requirements

### Requirement: every published cell uploads its digest-tagged scan reports

The engine-build lane MUST write a per-cell `published-scan-<engine>-<variant>.meta.json` beside the
`image-<slug>.*` reports from `make security-scan-published`, recording the engine, variant and the
exact `ref@sha256:<64 hex>` that was scanned. The cell MUST upload those reports as a named artifact
`published-scan-<engine>-<variant>` so the daily lane can judge them. The publish scan MUST keep
`continue-on-error: true`: a scanner failure cannot red an image that is already published.

WHEN a publish cell scans its just-pushed image by the registry digest
THEN the resulting reports travel out of the cell as a named artifact tagged with that exact
digest, and a scanner hiccup still leaves the published cell green.

#### Scenario: the publish cell writes the attribution key

- **Given** a stubbed registry digest for `llama.cpp-prism/cuda`
- **When** `scan_published_image("llama.cpp-prism", "cuda")` runs
- **Then** `published-scan-llama-cpp-prism-cuda.meta.json` records the engine, the variant and
  `ref@sha256:<digest>`; `tests/test_security_scan.py::test_a_published_scan_writes_the_cell_key_and_digest_ref`
- **Test:** `tests/test_security_scan.py::test_a_published_scan_writes_the_cell_key_and_digest_ref`

#### Scenario: the publish scan is not strengthened into a gate

- **Given** `.github/workflows/engine-build.yml`
- **When** the `make security-scan-published` step is read
- **Then** it carries `continue-on-error: true` and is followed by a `published-scan-*` artifact upload
- **Test:** `tests/test_security_scan.py::test_the_committed_allow_list_and_both_lane_wirings_exist`

### Requirement: the daily lane consumes publish artifacts through the same verdict path

The daily security lane MUST download the `published-scan-*` artifacts from recent successful
publish runs and fold their reports into `security-reports/` before `make security-verdict` and
`make security-issues` run. The fold MUST deduplicate per `(engine, variant)` keeping the newest by
`(scanned_at, run_id)`, and MUST refuse any meta without an exact digest-pinned ref. Findings from
these reports MUST be judged by the same policy and filed with the same `ref@digest` tag as the
allow-list image reports, including images absent from `containers/scanned-images.json`.

WHEN the daily lane judges published images
THEN a finding from any published engine image reaches the tracker attributed to the exact image it
was scanned from, without re-scanning the whole matrix daily.

#### Scenario: two publish runs for one cell fold to one newest report set

- **Given** two staged `published-scan-vllm-cpu.meta.json` artifacts with run ids 1 and 2
- **When** `collect_published_reports(staging, reports)` runs
- **Then** the reports dir holds one meta and one report set from run 2
- **Test:** `tests/test_security_scan.py::test_collect_published_reports_dedupes_by_cell_and_refuses_undigested_metas`

#### Scenario: an unattributed report never reaches the tracker

- **Given** a staged publish meta whose `ref` has no `@sha256:<64 hex>`
- **When** the fold reads it
- **Then** it exits non-zero citing issue #3036 instead of filing a checkout-dependency issue
- **Test:** `tests/test_security_scan.py::test_collect_published_reports_dedupes_by_cell_and_refuses_undigested_metas`

### Requirement: published coverage is a subset assertion with a negative control

`make security-scan-coverage` MUST compare the published cell set from `engine_image.matrix(ci=True)`
(DISABLED already excluded) against the cells covered by the allow-list plus folded publish
artifacts. The assertion MUST be a subset (`published <= scanned`), never an exact count, and MUST
fail while any published cell is uncovered. A test MUST prove the negative control: removing one
cell's report reds the assertion, restoring it passes, and an extra scanned cell is harmless.

WHEN a published engine image has no report in the daily run
THEN coverage fails with the exact missing cells, and no scan is skipped or weakened to green it.

#### Scenario: the pre-fix gap is caught and an added engine needs no test edit

- **Given** three synthetic published cells with only one report, then two, then all three plus an
  extra scanned cell
- **When** `coverage()` is read at each step
- **Then** `missing` shrinks to empty and never fails because of the extra cell
- **Test:** `tests/test_security_scan.py::test_published_coverage_is_a_subset_with_a_negative_control`

#### Scenario: the published set is read from the live matrix

- **Given** `engine_image.matrix(ci=True)` and its DISABLED set
- **When** `published_cells()` is read
- **Then** the set equals the matrix cells, with every DISABLED cell excluded
- **Test:** `tests/test_security_scan.py::test_published_cells_are_read_from_the_live_matrix`

#### Scenario: an unattributed meta cannot green coverage

- **Given** a `published-scan-*.meta.json` without a digest-pinned ref in the reports dir
- **When** `scanned_cells()` is read
- **Then** it exits non-zero citing #3036 instead of counting that cell as covered
- **Test:** `tests/test_security_scan.py::test_an_unattributed_publish_report_never_covers_a_cell`

### Requirement: a coverage or handoff failure is raised only after the findings are filed

The daily lane MUST capture the publish-report fetch and the coverage assertion like the verdict,
and the LAST step MUST turn either failure into the run's exit code. The steps that file issues and
open the floor PR MUST still run first, so a red run always means the reports that arrived were
judged and filed.

WHEN coverage gaps or the handoff fails on a daily run
THEN the run is red at the last step, with its issues already filed.

#### Scenario: both captured outcomes feed the final step

- **Given** `.github/workflows/security-scan.yml`
- **When** the last step's condition is read
- **Then** it includes `steps.coverage.outcome` and `steps.published_reports.outcome` alongside verdict
  and freshness, and it is placed after `make security-issues`
- **Test:** `tests/test_security_scan.py::test_the_committed_allow_list_and_both_lane_wirings_exist`

# Spec Delta: hf-download-throttle-test

## ADDED Requirements

### Requirement: The throttle suite makes no network call and names a stalled child

WHEN `tests/test_hf_download_throttle.py` runs the real downloader against the fake `hf`,
THEN the suite SHALL pass the expected size so the downloader's Hub size lookup is skipped, and
SHALL report a child that exceeds its budget as a stalled child rather than as a throttle failure.

#### Scenario: no size lookup reaches the Hub

Given the downloader is started with an expected size as its sixth argument,
When it runs the throttle-once case,
Then it logs attempt 1 immediately and completes in about the throttle wait.

- **Test:** `tests/test_hf_download_throttle.py::test_downloader_waits_the_seconds_the_hub_names`

#### Scenario: a stalled child is named

Given a child that outlives the harness budget,
When the harness times it out,
Then the failure reads `STALLED CHILD, not a throttle regression` with elapsed, budget and attempts.

- **Test:** `tests/test_hf_download_throttle.py::test_a_stalled_child_is_named_not_blamed_on_the_throttle`

# Tasks: retry a CI image pull and name a transport failure honestly

- [x] Create the OpenSpec change with proposal, spec and this checklist (`make openspec-new NAME=ci-pull-transport-retry`)
- [x] File the GitHub issue carrying the measured main-CI failure as the goal of this lane (#5017)
- [x] Add the bounded retry to `scripts/ci_images.py` (`_pull_defaults`, `pull_with_retry`) with env-tunable knobs
- [x] Classify an exhausted pull with `published()`: `UNREACHABLE` when the manifest resolves, `is not published` when it does not
- [x] Apply the same retry loop to `ensure()`
- [x] Extend the hermetic `docker` stub with a flaky pull (`pull_flaky`) and add tests: blip recovery, malformed knob warning, published-but-unreachable verdict, absent-tag verdict unchanged, deferral unchanged, ensure retry and ensure unreachable
- [x] Update the existing pull tests whose assertions the new verdict wording changes (`test_ci_pull_fails_loudly_and_never_builds`, `test_pull_request_run_with_a_published_tag_and_a_failed_pull_still_reds`)
- [x] Run the affected suite: `pytest tests/test_ci_images.py -q`
- [x] Run `make lint` and `make check-workflows`
- [x] Run `make test-unit`
- [x] Add the `docs/changes.d/` row and the `agent-wiki/` note naming the issue and the PR
- [x] Validate the change: `make openspec-validate NAME=ci-pull-transport-retry`
- [x] Run `make lane-preflight`

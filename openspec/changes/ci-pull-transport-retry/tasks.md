# Tasks: retry a CI image pull and name a transport failure honestly

- [ ] Create the OpenSpec change with proposal, spec and this checklist (`make openspec-new NAME=ci-pull-transport-retry`)
- [ ] File the GitHub issue carrying the measured main-CI failure as the goal of this lane
- [ ] Add the bounded retry to `scripts/ci_images.py` (`_pull_defaults`, `pull_with_retry`) with env-tunable knobs
- [ ] Classify an exhausted pull with `published()`: `UNREACHABLE` when the manifest resolves, `is not published` when it does not
- [ ] Apply the same retry loop to `ensure()`
- [ ] Extend the hermetic `docker` stub with a flaky pull (`pull_flaky`) and add tests: blip recovery, malformed knob warning, published-but-unreachable verdict, absent-tag verdict unchanged, deferral unchanged
- [ ] Run the affected suite: `pytest tests/test_ci_images.py -q`
- [ ] Run `make lint` and `make check-workflows`
- [ ] Run `make test-unit`
- [ ] Run `make lane-preflight`
- [ ] Add the `docs/changes.d/` row and the `agent-wiki/` note naming the issue and the PR
- [ ] Validate the change: `make openspec-validate NAME=ci-pull-transport-retry`
- [ ] Push the branch and open the PR that closes the issue

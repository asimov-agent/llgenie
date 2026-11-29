## 1. Move the pip upgrade into the install layer

- [x] 1.1 Added `scripts/agent_pip_guard.sh`, which upgrades pip in the PM-managed, uv-managed and
      system interpreters and asserts vendored msgpack >= 1.2.1 (GHSA-6v7p-g79w-8964).
- [x] 1.2 `containers/agent/Dockerfile` calls the guard from the same `RUN` as
      `install_hermes_ci.sh`; the old standalone pip-upgrade layer is gone, so no later layer
      mutates the PM entry.
- [x] 1.3 Both helper scripts are COPYed into the flat build context and registered as hash inputs
      in `scripts/ci_images.py`.

## 2. Keep PM's facts truthful

- [x] 2.1 Added `scripts/refresh_hermes_pm_digest.py`, which re-records the selected python entry's
      realized tree digest using PM's own `tree_digest` and `Facts.record`.
- [x] 2.2 The guard calls the digest helper only after every pip upgrade/assertion succeeded; a
      failing upgrade fails the build without recording anything.

## 3. Negative control and verification

- [x] 3.1 Added `tests/test_agent_image_pip_publish.py`: same-layer structural check, call-order and
      failure-propagation checks for the guard, and a stub-PM check that the helper records the
      realized digest with the original target/artifacts.
- [x] 3.2 Proved it FAILS on the untouched base (`4 failed`, head 11681f11b4b1d28a79764fdb25c8d13bf228af2e)
      and PASSES on the fix (`4 passed`), both with `docker run --rm -v <tree>:/w -w /w
      llgenie/test:latest python -m pytest tests/test_agent_image_pip_publish.py -q -p no:cacheprovider`.
- [x] 3.3 `make openspec-validate NAME=agent-image-pip-pm-digest-3161`, `make check-docs`,
      `make lane-preflight`, local agent-image build/publish and a fresh publish dispatch at the PR
      head are recorded on the issue and in the PR body; one atomic commit, ready-for-review PR
      closing #3161, no merge by this lane.

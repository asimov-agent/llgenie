# 2026-11-29 — Agent image no longer republishes PM's python across Docker layers (#3161)

## What was verified

- `publish-agent-image` run 46211673792 (head `11681f11b4b1`), job `publish` (`141186591667`),
  failed at layer `[20/27]`: `✗ Enable 'nerve' refused: python: install failed: [Errno 18] Invalid
  cross-device link: '/home/agent/.hermes/tools/python-3.14.9+20261021-linux-x64' ->
  '/home/agent/.hermes/tools/.previous-python-3.14.9+20261021-linux-x64'`.
- Layer `[19/27]` upgraded pip inside the PM-published python entry from layer `[18/27]`, leaving
  PM's recorded tree digest stale. Nerve enable's `sync_venv` then republished python and the
  `.previous-` rename crossed a layer boundary.
- Negative control: `tests/test_agent_image_pip_publish.py` fails 4/4 on the untouched base at
  `11681f11b4b1d28a79764fdb25c8d13bf228af2e` and passes 4/4 on the fix, both under
  `docker run --rm -v <tree>:/w -w /w llgenie/test:latest python -m pytest ... -q -p no:cacheprovider`.

## Decisions

- One pip guard runs in the **same** Docker RUN as `install_hermes_ci.sh`; every interpreter is still
  upgraded and asserted, so the GHSA-6v7p-g79w-8964 security control is unchanged.
- PM's digest is re-recorded with PM's own `tree_digest` / `Facts.record` after the edit. This tells
  the truth about the bytes instead of reinstalling or trusting stale state; no plugin enable, pin
  or gate is skipped.
- Nerve enable, admission and the source-check gates are untouched. `llgenie-pr-merge-conflict` owns
  any rebase of other PRs; this lane only publishes this fix.

## Status

Implemented for #3161; one atomic commit on `fix/3161-nerve-cross-device-link`, ready for review
(never merged by this lane).

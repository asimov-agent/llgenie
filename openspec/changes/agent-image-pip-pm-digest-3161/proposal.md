## Why

`publish-agent-image` run 46211673792 (workflow_dispatch, head `11681f11`), job `publish` (job id
`141186591667`), failed at Docker layer `[20/27]` while enabling the Nerve plugin:

```
✗ Enable 'nerve' refused: python: install failed: [Errno 18] Invalid cross-device link:
  '/home/agent/.hermes/tools/python-3.14.9+20261021-linux-x64' ->
  '/home/agent/.hermes/tools/.previous-python-3.14.9+20261021-linux-x64'
pm.package.InstallError → hermes_cli.plugins_admission.AdmissionRefused
```

Layer `[19/27]` upgrades pip in **every** bundled interpreter, including the PM-managed python entry
published by `install_hermes_ci.sh` in layer `[18/27]`. PM records a tree digest of that entry at
publish time; the in-place pip upgrade leaves it stale. `hermes plugins enable nerve` calls
`sync_venv`, PM sees the mismatch and republishes python, and `entry.rename(.previous-entry)` crosses
a Docker layer boundary — hence EXDEV. No image was pushed and #3156 stayed blocked.

## What Changes

- A single `scripts/agent_pip_guard.sh` performs the security upgrade (GHSA-6v7p-g79w-8964) **in
  the same Docker RUN** as `install_hermes_ci.sh`, so the python entry is created and edited in one
  layer.
- `scripts/refresh_hermes_pm_digest.py` re-records the realized PM digest with PM's own `tree_digest`
  and `Facts.record`, so sync_venv finds a current entry and never republishes python during nerve
  enable. No gate, pin, admission check or plugin enable is skipped or weakened.
- New build inputs are hashed in `scripts/ci_images.py` so a change to either helper moves the agent
  tag; a four-case negative-control test fails on the pre-fix tree and passes on the fix.

## Impact

- Affected specs: `agent-image-pm-tools` (an in-place edit of a PM-published tool entry must leave
  PM's recorded digest truthful and must stay in the publishing layer).
- Affected code: `containers/agent/Dockerfile`, `scripts/ci_images.py`, the two new scripts, and
  `tests/test_agent_image_pip_publish.py` (new).
- Affected lanes: `publish-agent-image` (`publish` job `141186591667`), the agent-image source check
  and every agent-leg preflight blocked behind #3156.

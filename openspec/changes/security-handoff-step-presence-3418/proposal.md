# security-handoff-step-presence — proposal

Issue: [#3418](https://github.com/asimov-agent/llgenie/issues/3418)

## Why

`make check-security-scan` certifies that the daily lane can scan, judge and file. At `origin/main=72702332eea3ddc3e1a5083510d9cee199a5a971` (first measured at `e42b61364`, AGENTS.md byte-identical) it asserts `make security-scan-images`, `make security-published-reports` and `make security-scan-coverage` with plain substring tests, and asserts nothing at all for `make security-issues`. The header flow comment in `.github/workflows/security-scan.yml` names the first three, so deleting the corresponding `run:` step leaves the gate green. The #3347 fix already anchors the tree-scan and verdict steps on a command line; the handoff half was never given the same treatment. A gate that cannot see its own load-bearing steps deleted is documentation, not a gate.

## What Changes

- `scripts/security_scan.py::check()` asserts a command LINE for `make security-scan-images`, `make security-published-reports`, `make security-scan-coverage` and `make security-issues`, in either the inline `run: make <target>` form or a bare line inside a `run: |` block. A `- name:` label, a flow comment or a mention in another step cannot satisfy the check. The existing #2706/#3157/#3347 assertions stay; only their needle form is anchored.
- Deterministic negative-control tests delete each step from a copy of the workflow and require `check()` to return non-zero naming the step and its issue; the unmodified workflow, an added unrelated step and a comment naming the targets all stay green. SUBSET assertion — no exact step roster.
- No change to `data/security-policy.json`, scanner pins, digests, workflow triggers, or any allowlist/severity gate.

## Impact

- Affected: `scripts/security_scan.py`, `tests/test_security_scan.py`, plus this OpenSpec change, a dated `agent-wiki/` note and its `docs/changes.d/` fragment.
- `make check-security-scan` now reds a workflow that deletes or neuters a handoff command instead of reporting a clean bill of health. Legitimate additions to the workflow stay green.
- Not covered: #3250 (the same steps skipped at runtime by an earlier failure) and #3347 (tree-scan/verdict/final-raise path) keep their own owners; this change references them and does not re-implement either.

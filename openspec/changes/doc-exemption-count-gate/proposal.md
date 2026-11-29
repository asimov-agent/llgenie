# Proposal: doc-exemption-count-gate

## Why

Issue #3168. At `origin/main 11681f11b4b1d28a79764fdb25c8d13bf228af2e`,
`docs/SECURITY.md:74` claimed "**35** entries" while
`tests/fixtures/workflow-run-exemptions.json` held 35 workflows. The docs-only fix for #3159
landed the correct sentence (#3171), but nothing compares the sentence with the fixture: the next
exemption added or removed can leave the documented count silently wrong, making deliberately
unwatched workflows look watched. Both `make check-workflows` and `make check-docs` stay green on
the wrong sentence.

## What Changes

- Add a `check_security_exemption_count` rule to `scripts/check_workflows.py`: parse the
  documented count from `docs/SECURITY.md` and compare it with
  `len(json.load(open('tests/fixtures/workflow-run-exemptions.json'))['workflows'])`,
  using the fixture as the roster of record.
- Report a violation located at the sentence's real `docs/SECURITY.md:<line>`, naming both the
  documented count and the fixture count. A missing/unparseable sentence is also a violation, so
  the claim cannot disappear quietly.
- Add hermetic regression tests in `tests/test_workflows_valid.py` that plant a wrong count and
  assert the check reddens with both counts and the right line, then restore the correct count and
  assert green. The fixture is copied into a scratch root so the live tree is never mutated.
- Keep `make check-workflows` and `make check-docs` green at the corrected sentence.

## Impact

- Affected specs: `workflow-exemption-docs` (ADDED: documented exemption count matches the
  fixture roster).
- Affected code: `scripts/check_workflows.py`, `tests/test_workflows_valid.py`.
- Affected docs: `agent-wiki/2026-11-29-doc-exemption-count-gate-3168.md` and its
  `docs/changes.d/` index row (regenerated `CHANGES.md`), keyed to issue #3168.

# Change: give an unlanded semgrep refresh attempt its own write path

Measured at canonical `origin/main` `ec1bfbbea5c1b42399a308fb580ca97f0feba1fe` (issue #3321).

## Problem

`scripts/semgrep_rules.py::docs()` is the only writer of
`containers/scanners/semgrep/refresh-attempts.json`, and the refresh workflow calls it only behind
`if: steps.diff.outputs.changed`, committing the record with the re-pin PR. An attempt whose re-pin
was closed unmerged (run `43721534263`, sha `38d0935c…`, PR #2711) therefore had no independent path
onto `main`; the record now on `main` is a manual backfill and has no explicit disposition.
`refresh_attempt_problems()` only compares an attempt against the *current* committed capture, so the
later `2026-11-29` / `801eaa526c…` landing masks the earlier unlanded attempt and returns `[]`.

## Why it matters

The freshness gate claims to name a resolved-but-never-scanned capture. Today a closed re-pin leaves
the board green with no evidence of the attempt, and the next reader must repeat a human backfill to
recover its run id and sha.

## What changes

1. `scripts/semgrep_rules.py`: a pure `record_attempt()` writer with an explicit `disposition`, a
   `record` CLI command and a `make semgrep-rules-refresh-attempt` target; `docs()` writes through the
   same helper, so a record is always generated rather than hand-edited.
2. `.github/workflows/semgrep-rules-refresh.yml`: an unconditional attempt-record step that commits
   the record to a dedicated branch and opens/updates its own PR, independent of the re-pin PR. No
   push to `main`, no weakening of the `changed?` gate on the re-pin itself.
3. `scripts/security_scan.py`: `refresh_attempt_problems()` names an explicit-unmerged attempt inside
   `RULES_BASELINE_DAYS` with its run id and sha even when a later pack landed; `check()` prints those
   names report-only (exit 0) and keeps the existing hard red for an attempt newer than the
   committed capture.
4. The `2026-11-15` row on `main` is rewritten by the new writer with disposition `unmerged`, and
   pytest covers both the unlanded and landed branches through the real functions.

## Capabilities

### New capabilities

- `semgrep-refresh-attempt-write-path`: an attempt record with `run_id`, `attempted_at`, `rules_sha`
  and an explicit disposition can land independently of the re-pin PR, and an unmerged attempt is
  reportable with its run id and sha.

### Modified capabilities

- `semgrep-refresh-repin`: `docs()` writes the attempt record through the shared writer with a
  disposition; the read path still matches a landed pack to `rules_captured_at` / `rules_sha`.

## Unchanged

`data/security-policy.json` (`fail_on`, `pr_fail_on`, `enforce_events`, `require_fix`),
`RULES_BASELINE_DAYS` (30), every allowlist, pinned scanner digests, the committed rule pack, every
`# nosemgrep:` carve, the `check-docs` gate and the re-pin branch's `changed?` condition.

## Verification

- `pytest tests/test_semgrep_refresh_attempts.py -q` — both branches, real functions.
- `python3 -c 'import scripts.security_scan as s; print(s.refresh_attempt_problems())'` — names run
  `43721534263` and sha `38d0935c…`.
- `make check-security-scan check-docs check-issue-bodies` — exit 0.

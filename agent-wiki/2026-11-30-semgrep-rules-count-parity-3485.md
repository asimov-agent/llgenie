# 2026-11-30 — the scan gate now counts the committed rules, not just the number in the manifest

Issue: [#3485](https://github.com/asimov-agent/llgenie/issues/3485)
OpenSpec: `openspec/changes/semgrep-rules-count-parity`

## What was wrong

`make check-security-scan` is the admission gate for the scan's own inputs. It checked that
`digests.json:semgrep.rules_count` was non-empty, that `rules_sha` matched the committed pack,
and that `rules_captured_at` was recent. It never compared the pack's actual `- id:` rule count
with the recorded number. `scripts/semgrep_rules.py::rules_count` even documents itself as
"the rule count the freshness gate compares against `rules_count`" — but the gate had no such
comparison. A re-pin that deletes SAST rules and re-stamps both sha and date passed green while
the scanner silently stopped seeing a vulnerability class.

Measured at canonical `origin/main=d0d2cc7ea` by the filing audit: baseline rc=0 (1073 rules,
count 1073); one 34-line rule block removed, sha re-stamped to the new bytes, count left at
1073 → rc=0; removing `rules_count` entirely → rc=1. Re-verified at `de3a0b224` by reading
`security_scan.check()`: presence-only `rules_count` at lines 1341 / 1365-1367 and no caller of
the counting helper.

## What changed

- **`scripts/security_scan.py`** — new `SEMGREP_RULES` pack-path constant and a
  `semgrep_rule_count()` helper that imports the refresh writer's `rules_count` lazily, so the
  parity rule has one definition. `check()` now compares the actual `- id:` count against
  `rules_count`; a mismatch reds naming both numbers and the pack path, a non-integer count reds
  with the offending value. The existing presence check, `rules_sha` content check and recency
  floor are unchanged.
- **`tests/test_security_scan.py`** — four deterministic controls with a copied pack and
  re-stamped digests: shrink-with-re-stamped-sha RED (names 1073 and 1072), non-integer count
  RED, legitimate added-rule re-stamp GREEN, unmodified tree GREEN. Parity, not a fixed roster.
- **`openspec/changes/semgrep-rules-count-parity/`** — proposal, spec with Given/When/Then
  scenarios and Test lines, and tasks; `make openspec-validate` green.

## Evidence

At the fixing head: the four controls plus the two adjacent count tests pass
(6 passed) in `llgenie/test`; `make check-security-scan check-security-issues`, `make lint`
and `make openspec-validate` rc=0. No policy value, allowlist, severity set, gate or workflow
trigger was edited.

## Decisions

Parity is measured with the refresh writer's own counting rule, not a second implementation,
so a count stamped by a different rule cannot green a shrunken pack. #2283 (recency floor),
#3295/#3321 (unlanded refresh attempts), #3347/#3418 (workflow step presence) and #3319
(no-fix advisories) keep their own scope; this change names them but does not re-implement them.

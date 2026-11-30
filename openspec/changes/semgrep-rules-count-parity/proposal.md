# Proposal: semgrep-rules-count-parity

## Why

`make check-security-scan` is the admission gate for the scan's own inputs. It checks that
`digests.json:semgrep.rules_count` is present but never compares it with the committed
Semgrep pack's actual `- id:` rule count. A change that deletes SAST rules and re-stamps
`rules_sha` and `rules_captured_at` passes green while the scanner silently stops seeing a
vulnerability class. `scripts/semgrep_rules.py::rules_count` even documents itself as "the
rule count the freshness gate compares against `rules_count`", but the gate has no such
comparison. Measured at canonical `origin/main=d0d2cc7ea` and re-verified at `de3a0b224`:
baseline rc=0, one-rule-block shrink with re-stamped sha rc=0, no-count control rc=1.
GitHub issue: #3485.

## What Changes

- `scripts/security_scan.py::check()` compares the committed pack's `- id:` rule count with
  `digests.json:semgrep.rules_count` using the same counting rule as
  `scripts/semgrep_rules.py::rules_count`. A mismatch reds the gate naming both counts and
  the pack path; a non-integer count reds with the value. The existing non-empty check and
  the `rules_sha` content check are unchanged.
- The pack path becomes a module constant (`SEMGREP_RULES`) so tests can point the real
  `check()` at a copied pack; the refresh writer's counting helper stays the single source
  of the counting rule.
- Deterministic pytest controls in `tests/test_security_scan.py`: shrink-with-re-stamped-sha
  RED, legitimate extension (count re-stamped) GREEN, unmodified tree GREEN.
- Dated record (agent-wiki note + `docs/changes.d` fragment).

## Not covered

#2283 (recency floor), #3295/#3321 (unlanded refresh attempts), #3347/#3418 (workflow step
presence), #3319 (no-fix advisories) keep their own scopes and are named, not re-implemented.

## Acceptance criteria

- [ ] A shrunk, sha-re-stamped pack makes the gate non-zero and names both counts.
- [ ] The unmodified tree and a legitimate added-rule re-stamp both return rc=0 (parity, not
      a fixed roster).
- [ ] Deterministic pytest controls land; `make check-security-scan` and the relevant unit
      subset pass at the fixing head.
- [ ] No policy value, allowlist, severity set, gate or workflow trigger is weakened.

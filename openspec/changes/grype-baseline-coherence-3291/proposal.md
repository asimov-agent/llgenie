# Align the grype structural baseline with its pin and cover the whole roster (issue #3291)

## Why

Measured at canonical `origin/main` `a560253b4f2e39239d7100b9424260377fb18f5e` (fresh fetch 2026-11-29): `scripts/security_scan.py:104` declares `SCANNER_BASELINE["grype"] = "0.121.3-r2"` while the pin the tree actually ships is `containers/scanners/digests.json:7` `grype.version = "0.122.1-r0"` and `containers/scanners/grype/Dockerfile:18` `ARG GRYPE_VERSION=0.122.1-r0`. The floor is one release low because commit `892632d80` (#3105) bumped the grype pin and left the baseline behind (set in `b8d56301d`, #2716).

Negative control at that sha, with no tree edit (monkeypatching `scripts.security_scan.digests` in-process):

```
grype=0.121.3-r2 -> check rc=0   # a regression to the stale baseline passes green
grype=0.121.2-r0 -> check rc=1   # only a regression BELOW the stale floor is seen
grype=0.122.1-r0 -> check rc=0
```

`check()` compares each recorded version against `SCANNER_BASELINE` with `_older()`, so a floor sitting one release below the pin is indistinguishable from no floor at the exact version where it matters. `tests/test_security_scan.py::test_committed_syft_entry_sits_on_the_declared_baseline()` already asserts this coherence for syft only; grype, trivy and semgrep have no equivalent, and the structural callers (`semgrep-rules-refresh.yml`, `security-bot.yml`) invoke `make check-security-scan` without the live Wolfi freshness comparison. Live `make scanner-freshness` is green today, so this is a gate hole, not a current CVE.

## What Changes

1. `scripts/security_scan.py`: bump `SCANNER_BASELINE["grype"]` from `"0.121.3-r2"` to `"0.122.1-r0"` so the declared floor equals the recorded pin and Dockerfile ARG at the fixing head.
2. `tests/test_security_scan.py`: generalize `test_committed_syft_entry_sits_on_the_declared_baseline()` into a roster-wide subset check — `SCANNER_BASELINE.keys() <= tested tools`, and for each tool the recorded version equals the baseline and the tool's Dockerfile `ARG <TOOL>_VERSION` matches — so adding a scanner never requires editing the test. Add a negative control that reports a grype pin one release back and proves `check()` returns 1 and names grype and the version. Both tests are written and proven RED against the pre-fix tree first.
3. Record the change in `agent-wiki/` and `docs/changes.d/` and re-render `CHANGES.md`.

## Impact

- Changed: `scripts/security_scan.py`, `tests/test_security_scan.py`, the OpenSpec change, one `agent-wiki/` note, one `docs/changes.d/` fragment and rendered `CHANGES.md`.
- Unchanged: `data/security-policy.json` (`fail_on`, `issue_severities`, `require_fix`), `RULES_BASELINE_DAYS`, the 30-day recency floor, `WOLFI_INDEX_URL`, every allowlist, the scanner rule pack, every inline `# nosemgrep:` carve, and every other pin in `containers/scanners/digests.json`.

Refs: issue #3291 (six-section finding, measured at `3dbc890bd`, re-verified live at `a560253b4f`), audit tracker #1245, the bump that left the baseline behind #3105, baseline/freshness work #2707/#2716/#2715. Not covered: other lanes' PRs, unrelated scanner changes, and any merge in this branch.

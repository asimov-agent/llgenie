# Semgrep rule-pack refresh — 2026-11-29 (issue #3295)

`make semgrep-rules-refresh` re-resolved upstream `p/default` through the pinned scanner image and re-pinned the committed rules pack.

- `rules_captured_at`: 2026-11-29
- `rules_sha`: 801eaa526c37df1586d8336267542823956fac7805e5ed287e33637c4f72ef9c
- `rules_count`: 1073
- refresh run: manual

This note and its `docs/changes.d/2026-11-29-semgrep-rules-refresh.md` row are written in the same commit as `containers/scanners/digests.json` and `containers/scanners/semgrep/rules/default.yml`, so `make check-docs` sees the change record instead of rejecting the re-pin (`change->note`, issue #1123). The capture is also recorded in `containers/scanners/semgrep/refresh-attempts.json`; `make check-security-scan` names an attempt whose pack never landed before the recency floor is reached (issue #3295).

Refs: issue #2283 (rule freshness), issue #3295 (docs-complete re-pin). The scheduled workflow opens/updates the re-pin PR and never merges it.

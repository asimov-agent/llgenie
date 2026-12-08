# PR #3105 / issue #3096 — re-stamp at amended head 4577eb998d712ffe808b0220bcad25224034486e

## Head move (#1804/#2288)
- Prior judgment at 5f5c720fa3890e4b017405701a2dc5709b7e4ebd (verdict 6091334708). Implementer amended to 4577eb998d712ffe808b0220bcad25224034486e after docs-lane collision.
- Heads are siblings off base 412b84f0 (ahead=1 behind=1, not ancestor). Only diff old..new = CHANGES.md +1 indexed row. Scope files byte-identical (Dockerfile blob 70651c49, digests.json blob 31f93e2e at both heads). Docs-only amend, no scope change.
- Before re-stamp: issue #3096 had 4 ticks pinned to new head but still citing OLD review 6091334708 — review-id/head mismatch. Fresh verdict required.

## Fresh measurement at 4577eb99 (worktree .wt3105b)
- AC1 `make scanner-freshness` rc=0 (4 pins checked, none lags 7d grace).
- AC2 Dockerfile:18 ARG GRYPE_VERSION=0.122.1-r0 == digests.json grype.version=0.122.1-r0.
- AC3 digests tag=ce32a3411abe / digest sha256:38b348a165abaf1386990e752764766db54e4233e5547578c868d00dd13a5de8; make check-scanner-images rc=0; make test-scanner-image SCANNER=grype rc=0 (grype 0.122.1).
- AC4 not triggered: bumped not held; no mk//.github//scripts//grace change vs base.

## Verdict + write-back
- COMMENTED review 6091525780 at 4577eb998d712ffe808b0220bcad25224034486e, 17:25:32Z, head unchanged before/after.
- ref: `reviewer asimov-agent review 6091525780 command make scanner-freshness check-scanner-images test-scanner-image rc=0 head 4577eb998d712ffe808b0220bcad25224034486e`.
- writeback --issue 3096 --proven 1,2,3,4 → PATCHED rc=0. On-wire: 4 ticks / 0 open, 6091525780 x4, newhead x4, oldref 6091334708 = 0, line provable=True.
- check_pr_acceptance check --rev 4577eb99 → rc=0 "OK — every closed issue's acceptance criteria is checked or named out of scope".
- No merge, no arm, no approve, no self-tick.

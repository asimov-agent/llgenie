# Agent-image republish closes the 75 orphaned HEAD find-path trackers — 2026-11-30

## What was measured

At freshly fetched, API-verified canonical `asimov-agent/llgenie` main
`c29efe97416a0b381be4722871fc70a625f94bbd` (AGENTS.md 109563 bytes / 1602 lines; `make -s bot-preflight`
printed `AGENTS: c29efe97416a0b381be4722871fc70a625f94bbd 109563b 1602l` and
`BASE: c29efe97416a0b381be4722871fc70a625f94bbd (== origin/main at open)`). The measurements below were
first taken at the preceding tip `955695d032b54083d6c95a8742cbfbe91f41d449` and re-verified after this
branch was rebased onto `c29efe974`. Issue #3455 was still OPEN
and carried no `bot-claim:` comment and no `agent/issue-3455-*` branch. The republish it tracks had
already been executed by the earlier pass and is NOT repeated here:

- Publish workflow `.github/workflows/publish-agent-image.yml` run `46387492045` at base
  `483b38d2974260c468e62e03ccc976a8a454bf3f` completed; registry read-back with an anonymous GHCR token
  and `docker-content-digest` on `ghcr.io/asimov-agent/llgenie/agent:latest` returned
  `sha256:639529fd3071e017d19fec32bbf4edaf8f9f28a421b0608bfe97384602004737` (was
  `sha256:0b9f9082f1ebe11d26ce7c92754dcae0148f07a92e5a7756980d4a19a06ab8f6` — the digest named in the
  issue). No write credential was used in this read-back.
- Security scan re-judgement: run `46391973805` at head `f9c29a63`, artifact `15364593459`. The artifact's
  `image-agent.meta.json` records `ref: ghcr.io/asimov-agent/llgenie/agent:latest@sha256:639529fd…` and
  `scanned_at: 2026-11-30`, so the scan measured the republished image rather than the old digest. The
  run finished `failure` at step 6, `make _scan-image-agent` (`syft packages` could not pin
  `1844da087d23`; tracked in #2609 and #2967). The report stages before that step had already written
  `report.json` with 87 `advisories_with_no_applicable_fix` and the 75 issue-body marker text; the
  step-6 failure did not discard the artifact. Per the lane rule, the scan reports what it measured —
  the syft pin red is not papered over by this record.
- The 75 trackers were split 59 `cleared` / 16 `persisting` by the earlier pass. A fresh read of all 75
  issue states through `gh api repos/asimov-agent/llgenie/issues/<n> --jq '[.number,.state,.state_reason]|@tsv'`
  at this sha returns `closed_count 59 open_count 16`, `cleared_not_closed []`, `persisting_not_open []`.
  The full mapping is attached to the dispatch as `3455-closure-map.json` and was posted on the issue
  in comment `7274820727`.
- `data/security-policy.json` at this sha hashes to
  `3369ea14a535e8e5599e7fcc8ed772ec57f76ab61927d577d45e3e6ce23ad620`, with
  `fail_on=["critical","high"]`, `pr_fail_on=[]`, `enforce_events=["schedule","workflow_dispatch"]` and
  `require_fix=true` — unchanged, so no severity widening, allowlist entry or `require_fix: false`
  was used to produce this outcome.
- Separately, the same scan's negated-close reconciliation reopened #3268 (auto-closed by PR #3312
  despite a denial). #3268 is not one of the 75 and is not affected by this republish or by this record.

## Why this is a PR

The fix itself is a registry artifact, not a tree edit, so there is no image-digest file to change in
this repository. This PR is the closing vehicle the dispatch asks for: it records the measured
publish, the measured scan and the closure mapping in the change index, and closes the republish
tracker with an `AGENTS:`/`BASE:` preflight at the sha where the measurements were repeated. No
`fail_on`, `pr_fail_on`, `enforce_events`, `require_fix`, scanner digest, workflow trigger or
allowlist is touched, and no hold or acceptance proof is weakened.

## Benefit

The board stops reading an already-executed republish as pending work, and the next reader can go
from the issue to the publish run, the scan artifact and the registry digest without trusting a
remembered red. The syft pin failure stays visible as a separate tracked defect instead of being
silently absorbed into a "closed" story.

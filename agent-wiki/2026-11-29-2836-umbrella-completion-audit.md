# 2026-11-29 — #2836 umbrella closed: its whole scope shipped and published

Triage of umbrella issue #2836 (`agent-image-finding-refresh`) at freshly fetched
`origin/main 24d4effaf8d25772a6799e511947d15724c2fa18` (2026-11-29, equal to the dispatch card's
BASE). No `agent/issue-2836-*` branch and no `bot-claim:` comment existed — no lane collision.

## The premise was stale

The card said "triage then land one PR". At the fresh main the umbrella's entire code scope was
already landed and published. Measured with live API reads and tree greps:

| Claim | Evidence at `24d4effaf` |
|---|---|
| Implementation PR landed | PR #2838 `state=MERGED`, squash `f45268c843a4f60bacd9247a66ce9762f84a21fe`, `mergedAt=2026-11-16T05:50:32Z`; it deliberately does **not** close #2836 |
| The lane this umbrella waited on landed | #2837 `state=CLOSED`, `stateReason=NOT_PLANNED`, `closedAt=2026-11-16T08:33:44Z` |
| Six acceptance boxes satisfied | all six `[x]` at PR head `bd61b93ce02439fda37f26a618e9526b3e2faac1` |
| AC artifacts present in the tree | `containers/test/Dockerfile:37-38` `docker:29-cli` COPY; `:20` `pip install --no-cache-dir --upgrade pip setuptools wheel`; `containers/agent/Dockerfile:131` `apt-get upgrade -y`; `:89` `ARG HERMES_INSTALL_ARGS="--skip-browser --skip-computer-use --commit ${HERMES_INSTALL_COMMIT}"`; `scripts/install_hermes_ci.sh:45` `${HERMES_INSTALL_ARGS:-}` forwarding; `openspec/changes/agent-image-finding-refresh/` + `tests/test_agent_image_refresh.py` + `tests/test_provision_agent_profiles.py` |
| Disposition recorded | issue comment 6906898722: 68/91 agent findings cleared (40 package-and-CVE gone, 28 version-moved), 23 upstream-pinned with named fix events |
| Fix shipped since the merge | `publish-agent-image` run `46148559823` (head `153771c82e`); `git merge-base --is-ancestor f45268c84 153771c82e` = true |

Commands: `git fetch origin main` + `git rev-parse origin/main`; `gh pr view 2838 --json state,mergedAt,mergeCommit`;
`gh issue view 2837 --json state,stateReason,closedAt`; `gh issue view 2836 --json body,comments`;
`git merge-base --is-ancestor`; and the greps named above.

## Decision

No second implementation. Re-building merged work would duplicate PR #2838 and re-introduce the
no-PR-gate contract this lane upholds. This lane's deliverable for a stale, fully-shipped umbrella
is a completion-audit record: this note plus its one-row index fragment, in a PR that closes #2836
so the close and its evidence are the same artifact. No scanner, workflow, policy, digests, Makefile
or code change — in particular no allowlist entry, widened severity set, `require_fix: false`,
emptied `fail_on`, or inline `# nosemgrep:` carve.

## Deliberately still open

The umbrella's scope ends at the image-build-chain refresh and the profile-resolution fix. The
38 findings it did not cover remain their own trackers and are untouched here: the 15 llama-cpp CUDA
engine findings (engine-bump lane, human permission gate); the 23 upstream-pinned agent findings
(Hermes npm/uv bootstrap chains, `hermes-agent 0.0.0` attestation #2803, Wolfi scanner-binary Go
stack); and the version-attestation tracks #2803/#406. A later publish-run failure
(`46211673792` at `11681f11`, `publish` job) belongs to the publish/CI lane.

## Record lineage

The implementation record is `agent-wiki/2026-11-16-agent-image-finding-refresh-2836.md`. This note
is the distinct completion-audit record: it records that the umbrella's own stated close condition
("lands when #2837 lands") is met, so #2836 can close without implying any of the still-open
finding trackers were fixed.

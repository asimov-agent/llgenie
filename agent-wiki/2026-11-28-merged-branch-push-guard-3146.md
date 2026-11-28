# Push-time refusal for already-merged PR branches (#3146)

**What was verified.** PR #3145 merged 2026-11-28T20:51:02Z as `b9e757144`; at 20:53:15Z
commit `ba8b795d` (parent `5b87d80e`) reached `agent/issue-3087-verification-only` after
the merge. `check-orphan-commits` failed in guard job 141114656824 / CI run 46188533150
(`mk/gates.mk:160`, rc=2, log line 225) until re-judge 46188808448. The pushing lane was
`llgenie-issse-implementer`, board run 1912 (kanban task `t_b21b6959`, worker session
`local-23a2435…`): its own finish metadata records "pushed docs-only ba8b795 … deleted
that branch", while its PR comment claimed the force-with-lease push was "correctly
rejected" — the API commit object proves otherwise.

**Decision.** A post-hoc orphan report is not a push control. The fix adds one live
PR-state read at the push boundary: `scripts/push_target_guard.py` classifies the newest
PR whose head is the target branch and refuses MERGED/CLOSED heads (and failed reads)
before the ref is transmitted. `.githooks/pre-push` calls it for every `refs/heads/*` ref;
`make install-push-guard` wires the hook into `make bot-preflight` and
`make lane-preflight`. `make check-push-target BRANCH=<b>` is the same decision by hand.

**Mechanism / root cause.** `--force-with-lease` compares a remote TIP with the local
tracking ref. After a squash merge the head branch is deleted asynchronously, so a push
racing that deletion either matches the stale lease and recreates the dead vehicle, or
is reported as "rejected" while a separate push has already landed. Neither outcome is
a PR-state check, and the lane's write-back did not read the remote back.

**Proof.** `tests/test_push_target_guard.py` drives the real hook and real guard against
a local bare remote (only the GitHub API answer is stubbed). The merged-head + late-push
case exits non-zero naming PR #3145 and leaves the remote tip at the merged head;
OPEN/no-PR controls still push; an API failure refuses; and removing the hook restores
the orphan push (negative control). 7 tests passed.

**Not covered.** No change to `check-orphan-commits`, `data/orphan-baseline.json`, model
policy, catalog policy, fallback order, or the silent-retry guard. No PR was rebased,
merged, approved or armed by this lane. `AGENTS.md` was deliberately left alone: the
protected-instruction write requires explicit consent that was not given in this run;
the gate shape is documented in `docs/ARCHITECTURE.md` instead.

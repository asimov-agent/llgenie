# PR #3122 / issue #2891 — acceptance write-back evidence (commit-mirror fix)

Head measured/final: `54c2761a4c59f9cae4d635a8e3ecc9f25428a144` (branch agent/issue-2891-ci-engine-build-cold-rocm-base-builds-ru). Original failing head: `8970eefca3dd663896a167dd6ea01db975f4dda9`. Fresh main `d5858e8615cb780858bef441cb48d4ae46ab9436` == API; merge-base == main (ahead 2, behind 0, no rebase needed). Worktree `.wt3122`. Author preserved: Asimov Agent <support@docondee.com>.

Failing step's own log read first: CI run `46092594485`, job `140819763874`, `[check-pr-hygiene] commit text: the PR body declares 3 acceptance items but the range's commit text carries only 0 ticked - [x] boxes — … end the implementation commit with a ticked Acceptance: block`, `make: *** [mk/gates.mk:142: check-pr-commit-checkboxes] Error 1`.

Diagnosis confirmed: PR body had 3 AC boxes (2 unticked for buildx GHCR export and ROCm replay <20min, both already under `## Not covered` deferred to #3004; only cache-namespace met). Gate demands 3 ticked commit mirrors would force self-ticking unmet criteria (#1644 forbidden). Fix: drop the 2 duplicated unticked lines from `## Acceptance criteria` (keep both `## Not covered` #3004 entries — no scope change), mirror the 1 met criterion into the commit.

Mutations (all on the ONE existing branch, no new PR, no gate weakening, no hand-merge):
- PR body: removed 2 unticked AC lines; body now 1 tick / 0 open, both #3004 Not-covered entries kept. `gh pr edit`.
- Commit: amended tip with `Acceptance:` block containing 1 ticked `- [x]` (cache-namespace, proven `make check-engine-cache-namespace rc=0`), `Closes #2891` retained, author preserved. No unticked box, no PLACEHOLDER/HEADSHA/MAINSHA stub.
- Force-push: plain `--force-with-lease` with explicit expected `8970eefc…` after fresh fetch; 0 live runs at old head; `+ 8970eefca…54c2761a4… (forced update)`; remote tip == local head.
- Body proven marker re-stamped from old head to `54c2761a…`.
- Issue #2891 ticked criterion 3 proof re-stamped from `8970eefc…` to `54c2761a…` (HTTP 200); still 1 tick / 2 open (the two deferred untouched). Needed because `check-pr-acceptance` (#2288/#3108) rejects a ticked proof naming a non-current head.

Local gates at new head: `check_pr_hygiene.py commit-checkboxes` rc=0 (ticked mirror OK); `acceptance-form` rc=0; `check_pr_acceptance.py body` rc=0; `make -s check-engine-cache-namespace` → `5 passed in 0.05s` rc=0.

Live gates at new head:
- First scope at new head `46134828172` failed on stale issue-proof head (`8970eefc…` not equal/ancestor of `54c2761a…`) — fixed by issue re-stamp; rerun `46134828172` SUCCESS.
- Stale guard `140947669819` (old-head proof, pre-re-stamp) rerun after parent run concluded (HTTP 201) → new guard `140954386762` SUCCESS.
- All check-runs at `54c2761a…`: scope SUCCESS, holds SUCCESS, trigger SUCCESS, guard x4 SUCCESS, ci-images skipped/in_progress, linux jobs success, unit success then requeued. `fails=0` at last read.

PR head confirmed `54c2761a…` by API, merged=false, autoMergeRequest=null (API showed auto=false, contrary to dispatch's "armed" claim). Planner arms once green; this lane did not arm or merge.

Report: branch agent/issue-2891-ci-engine-build-cold-rocm-base-builds-ru; new head `54c2761a4c59f9cae4d635a8e3ecc9f25428a144`; scope re-run `46134828172` SUCCESS; guard rerun `140954386762` SUCCESS.

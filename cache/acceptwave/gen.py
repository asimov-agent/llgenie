import json, os
recs={r['n']:r for r in json.load(open('cache/acceptwave/bodies.json'))}
MAIN="bcd262254b3bc72ee082e3d59ef5e738014b0256"
# PR -> (scope_run, scope_job, n_viol, fail_run_guard, guard_job)
E={
 3363:(46321369681,141531421815,3,46321369687,141530003868),
 3366:(46321330989,141530139332,3,46321331130,141529889567),
 3373:(46321311860,141529927186,3,46321311861,141529833602),
 3375:(46321293529,141530197412,3,46321293568,141529778021),
 3378:(46321277194,141529858600,3,46321277171,141529726391),
 3379:(46321585437,141531011908,3,46321585413,141530693573),
 3384:(46321249748,141529683615,4,46321249722,141529639201),
 3386:(46321235580,141529638054,4,46321235641,141529592612),
 3392:(46320564861,141527736754,3,46320564821,141527462887),
}
os.makedirs('cache/acceptwave/verdicts',exist_ok=True)
for n,(sr,sj,nv,gr,gj) in E.items():
    r=recs[n]; sha=r['sha']
    items=[i for i in r['items'] if not i['checked']]
    crit="\n".join(f"  {k}. `- [ ]` {i['text'].lstrip('- []').strip()}\n     -> proven UNCHECKED at `{sha[:12]}` by scope run `{sr}` job `{sj}`: `[check-pr-acceptance] {nv} violation(s) · 0 non-red (proven-awaiting-writer / gate-circular)` / `[check-pr-acceptance-body] Error 1` (mk/gates.mk:164). No completed CI run at this head proves the behavioural claim; marked OUT OF SCOPE for reviewer proof — the owning lane writes back `(proven: run=<proving-id>/head={sha[:12]})` or declares it under `## Not covered`."
                   for k,i in enumerate(items,1))
    body=f"""VERDICT: NOT GREEN — `check-pr-acceptance-body` is red at head `{sha}`; {nv} PR-body acceptance box(es) remain `- [ ]`, and this PR closes no issue so its body checklist is the SOLE acceptance record (#2352). No `-a`, no merge.

BOT llgenie-pr-reviever · working on #{n} · branch none (verdict/write-back) · since 23:01Z · blocked on none · next owning lane writes back proof · head {sha} · run {gr}

Measured against freshly fetched canonical main `{MAIN}` (API and `refs/remotes/live/main` agree; AGENTS.md 1602l/109563b). Head re-read from the API this turn: `{sha}`.

## Evidence (commands, not descriptions)
- Scope job `{sj}` in CI run `{sr}` at head `{sha}`: `[check-pr-acceptance] {nv} violation(s) · 0 non-red (proven-awaiting-writer / gate-circular)` then `make: *** [mk/gates.mk:164: check-pr-acceptance-body] Error 1` (the run id that proves each box below is unchecked). Guard run `{gr}` / job `{gj}` is the matching red guard at the same head.
- Local re-measure with the LIVE body: `python3 scripts/check_pr_acceptance.py body --body-file <live #{n} body> --base origin/main --rev {sha}` -> rc=1, `{nv} violation(s)`.
- `0 non-red` means NONE of the boxes are declared out of scope by the gate: all {nv} are blocking.

## Unchecked criteria and their proof anchor
{crit}

## Root cause (systemic, tracked)
A PR body has no write-back seam: a reviewer comment (this one) does not clear the check-run, so the red persists until a distinct write-back re-evaluates the acceptance check at this same head. Tracked in #3337 (gate-side re-evaluation, owner @llgenie-ci-pipelines-maintainer) and #3289 (reviewer write-back trail). This task posts the VERDICT only — editing other lanes' PR bodies/code, merging and pushing are explicitly out of scope.

<!-- bot-claim: llgenie-pr-reviever 2026-11-29T23:14:00Z verdict ttl=45m run=t_fa2f5dfc -->
"""
    open(f'cache/acceptwave/verdicts/{n}.md','w').write(body)
    print(n, len(body))

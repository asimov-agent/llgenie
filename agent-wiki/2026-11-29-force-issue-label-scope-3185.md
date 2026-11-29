# Scoped issue-bot force dispatch to explicit triggers (#3185, PR #3187)

**What was verified.** At `origin/main` `12d4f1ce227eb991ec933764c5a83156619bce08`,
`.github/workflows/issue-bot.yml` pinned `FORCE_ISSUE` from `github.event.issue.number` on
**every** `issues: labeled` event. Runs 46217855377/46217855276 forced #3179 from
`agent:refined`+`blocked` labels; at the 3/day cap this failed loudly (#3116), red `main`,
and the reactor's tracker (#3181/#3182/#3183) added another label, re-firing the bot.

**Decision.** `FORCE_ISSUE` now comes only from an owner `workflow_dispatch` with a
non-empty `issue_number`, or an `issues: labeled` event whose added label is
`agent:implement`. Any other label edit leaves it empty and takes the cap/pick path,
which stays green when there is nothing to pick. No trigger was widened, no gate
weakened: #3116's forced-at-cap refusal and #3121's `blocked` guard remain.

**Proof.** `tests/test_issue_bot_trigger_scope.py` evaluates the real workflow
expression with GitHub's operand-returning `&&`/`||` semantics for incidental labels,
`agent:implement`, a blank dispatch and a numbered dispatch. On untouched `main` it
fails (`2 failed, 2 passed`); on the fix `4 passed`. `make check-workflows`,
`make check-wiring`, `make check-docs`, `make lint` and `make openspec-validate
NAME=force-issue-label-scope-3185` exit 0.

**Not covered.** The reactor trackers #3181/#3182/#3183 are the same root-cause class
and need no separate PR. No workflow trigger list, cap threshold or guard was changed;
no bot was merged or armed by this lane.

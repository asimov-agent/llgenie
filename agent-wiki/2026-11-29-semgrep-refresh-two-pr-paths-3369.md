# Architecture doc names both semgrep refresh PR paths (#3369)

## Change

Measured at freshly fetched canonical
`origin/main=b6b4043090925d2132e16da9e016feda9588e539` (AGENTS.md 109563 bytes / 1602 lines,
`git log --oneline origin/main -1` starts at that sha). `docs/ARCHITECTURE.md` described a single
refresh PR gated on `changed?` and claimed "a pack that did not change opens nothing". Merge
`b6b404309` (#3327, issue #3321) added a second, unguarded write path: on every run
`.github/workflows/semgrep-rules-refresh.yml:201-237` builds
`chore/semgrep-refresh-attempt-record` in a fresh worktree, runs
`make semgrep-rules-refresh-attempt`, commits
`containers/scanners/semgrep/refresh-attempts.json` and opens/updates that PR —
`scripts/semgrep_rules.py::record_attempt` states the record lands even when the pack did not
change.

Fix: rewrite the refresh prose (`docs/ARCHITECTURE.md:574-590`) and the
`semgrep-rules-refresh.yml` row of the workflow table (`:1267`) so both PR outputs are named:
the conditional `chore/semgrep-rules-refresh` re-pin PR and the unguarded
`chore/semgrep-refresh-attempt-record` attempt PR (`make semgrep-rules-refresh-attempt`, #3321).
The "never touched by a PR or push" constraint (issue #738) is kept but scoped to the raw pack,
not to the attempt record.

Benefit: a reader of the architecture map can tell which refresh PR is conditional and which is
unconditional without reading the workflow, so the next four-surface pass does not rediscover the
same gap (the same class as #3333).

## Technical

Documentation only: `docs/ARCHITECTURE.md` (prose + workflow-table row), plus this note, its
`docs/changes.d/` row and the regenerated `CHANGES.md`. No workflow, gate, make target, script or
policy changed; `git diff --stat origin/main..HEAD` covers only those doc files. Evidence at the
PR head: `git grep -n 'refresh-attempt' docs/ARCHITECTURE.md` is non-empty; the false
"opens nothing" sentence is absent; `make -s lint check-docs check-architecture-census
check-workflows check-wiring check-dispatch-forms check-pr-authors check-issue-bodies
check-pr-hygiene` rc=0. Vehicle: PR closing #3369, cross-referencing #3321 and #3333.

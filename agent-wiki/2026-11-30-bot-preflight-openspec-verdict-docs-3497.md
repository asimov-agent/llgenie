# The bot-preflight docs now name the OpenSpec-presence verdict (#3497)

## What changed

Measured at freshly fetched canonical `origin/main=45a4a9913b31d47ffd182f79c596c5aa7cdefce8`
(AGENTS.md 1602 lines / 109563 bytes / sha256
`24a4d602809cd829fac8c214f963ed95b79754e09cf3f53a200ae8d6c0a48280`, re-read in the worktree
before the first edit). The dispatch anchor named the same sha.

Merge `5aaf45ce9` (#3473, closes #3465) added `openspec_change_verdict` to
`scripts/bot_preflight.py`: with `BODY=<file>` a product-code range that neither adds
`openspec/changes/<name>/` nor names an ACTIVE change in a parseable `OPENSPEC: <name>` line is
refused before push (exit 1); with no body it warns loudly (exit 0); docs-only and human-only
ranges stay silent. The verdict reuses `check_pr_hygiene.pr_openspec_change_findings`, CI's own
#1807 entry point, so preflight and CI read one rule. Before this change `grep -c 3465` returned
zero in `docs/BOTS.md`, `docs/ARCHITECTURE.md` and `docs/SECURITY.md`; the `make bot-preflight`
contract paragraph and the generated target-table row named only #1724/#1782/#1788/#1790/#792/#845
and #2097.

This doc-only change adds the #3465 verdict additively to that paragraph, and to the `##` help
string in `mk/bots.mk` that is the source of the generated target-table row (issue #681); the row
was regenerated with `make bots-targets-index`, not hand-edited. The #792/#845, #1724/#1782/#1788,
#1790 and #2097 wording stays verbatim, as do the CI-side rows for
`make check-pr-openspec-change`. The existing #3465 note
(`agent-wiki/2026-11-30-openspec-change-preflight-3465.md`) records the code change and is
referenced here rather than duplicated.

## Why

The paragraph and the generated row are the written contract a bot lane reads before pushing. A
refusal that exists only in `scripts/bot_preflight.py` and the #3465 note is invisible there: a
lane with a product-code diff and no OpenSpec change or `OPENSPEC:` body line sees a preflight
refusal it was never told to expect. A change→note row for the code fix is not evidence the rule
doc changed. This is the #3480/#3483/#3487/#3490 gate-contract class on a distinct row.

## Proof and scope

- Re-measured at the fetched tip before editing: `grep -c 3465 docs/BOTS.md` -> 0; the contract
  paragraph and target-table row carried no OpenSpec clause; `scripts/bot_preflight.py:365` and
  `:491-500` carry the verdict.
- After the edit `grep -c 3465 docs/BOTS.md` is non-zero, and `make bots-targets-report` matches
  the regenerated row.
- The only non-doc-path edit is the `##` help string on `mk/bots.mk:11`, the generator's documented
  source; no recipe, `scripts/`, `tests/`, `containers/`, workflow, agent file or gate logic changed.
- Local gates were run at the branch head; the head sha, CI run id and vehicle PR are recorded in
  the PR/issue finish bookend.

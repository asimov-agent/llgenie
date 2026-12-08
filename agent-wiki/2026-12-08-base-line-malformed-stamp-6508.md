# 2026-12-08: the BASE-line gate now says what a malformed stamp actually is (#6508, PR #6509)

**Verified against the spec.** `openspec/changes/base-line-malformed-finding/` (proposal,
`specs/pr-body-hygiene/spec.md` with three Given/When/Then scenarios, tasks) validates:
`NAME=base-line-malformed-finding make -s openspec-validate` rc 0. The gate's own test battery,
`~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_pr_hygiene_agents_line.py -q`, runs
14 passed on this tree.

**Decision.** `make check-pr-agents-line` (issue #845) holds a bot PR body to one line,
`BASE: <sha> (== origin/main at open)`, emitted by the stamp authority
`scripts/bot_preflight.py::stamp_body` (issue #2050). `BASE_LINE` is strict on purpose — it is
the only place the shape is spelled — but strictness alone conflated *absent* with *present but
broken*. Measured 2026-12-08 on `origin/main` `df72de66e39e3b5c44717503f70e4af5f30e402c`, 13 open
agent PRs (#6391, #6389, #6387, #6386, #6385, #6384, #6382, #6379, #6363, #6243, #6346, #6354,
#6498) were RED on the gate while carrying `BASE: <sha> (== origin/main at open) (== origin/main
at open)`: a re-seat pass had written the annotation twice. The finding said "no `BASE:` line",
which is not what was wrong, so the lanes re-stamped a sha they already had.

**Measured on the tree.** `scripts/check_pr_hygiene.py` gains `BASE_LINE_ANY` beside `BASE_LINE`
(:494). `agents_line_findings` consults it before the commit-identity comparison (#3350), so a
malformed line is quoted verbatim with the exact shape it must read, and the "no BASE line"
finding survives unchanged for bodies that truly have none. Three tests cover the shapes:
duplicated annotation, bare `BASE: <sha>`, and a genuinely missing line.

**Status.** Issue #6508 filed, PR #6509 opened from `fix/base-line-malformed-finding`; the
13 affected bodies were repaired through the guarded write seam
(`scripts/pr_body_write.py`, #2131) and `check-pr-agents-line` measures rc 0 on each.

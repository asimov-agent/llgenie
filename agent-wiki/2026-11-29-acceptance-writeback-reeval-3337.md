# A verdict-gated acceptance write-back now re-judges its own red gate (#3337)

Branch `fix/3337-acceptance-writeback-reeval`, cut from freshly fetched canonical main at
`bcd262254b3bc72ee082e3d59ef5e738014b0256` (AGENTS.md 1602 lines / 109563 bytes). Closes #3337.
Diagnostic-only head `324f8facf8eac49e4de136d81e06b5860d5db911` posted a distinct check-run;
final head `6fd72db79369ab1bb40a037ba7e281913bea9e66` adds the re-judge half and the adjacent
`closes #3337` the joined squash text lacked (guard job 141541710078 / run 46325026971, scope job
141541752300 / run 46325026964).

## What was measured

`scripts/check_pr_acceptance.py:435` reads the LIVE linked issue; `.github/workflows/ci.yml:291-313`
runs it only on PR events. PR #3327 stayed `OPEN` at `baafc0ec51d609c36f73d92b687c67fa49cdca7d`
with `guard` / `scope` / `ci-verdict` red from run `46274987669`. Reviewer comment `7258094957` then
ticked issue #3321's boxes with `(proven: llgenie-pr-reviever/comment=7258094957/head=baafc0ec…/command
rc=0 …)`; re-running the same gate with the live PR body printed
`[check-pr-acceptance] OK` (rc=0), yet `gh pr checks 3327` still showed the old red rows and
`gh run list --commit baafc0ec…` showed no new run. `docs/BOTS.md` correctly said the write-back
"has no CI trigger" — that was the drift.

## What changed

`scripts/acceptance_writeback_reeval.py` adds two narrow commands: `probe` accepts only an
`issues.edited` body carrying `(proven: (comment|review)=…/head=<40sha>)` that cites an OPEN PR **at that exact
head** closing the edited issue (REST `/pulls` nests the sha under `head.sha`, a shape the probe
handles); `verdict` re-runs the **unchanged** `make check-pr-acceptance` with the LIVE PR body at
that head and writes one check-run payload, posted through the same `gh api -X POST check-runs` path
the manual `ci-verdict` re-judge uses. A missing/ambiguous/non-ancestor head or an unticked box gets
`conclusion=failure`; no green is invented. `.github/workflows/acceptance-writeback-reeval.yml`
wires `issues.edited` + `workflow_dispatch` to those two make targets only — no schedule, no second
CI fan-out, no push/rebase/merge, no ticking. `docs/BOTS.md:1084` now states the consumer that
exists; a dated workflow-roster exemption records why this workflow is not auto-routed while the
run-failure-reactor is manual-only (#2293).

A diagnostic check-run **cannot** clear the stale red: `head_check_rows` groups rows by
(name, workflow file), so a new name (`check-pr-acceptance — write-back re-eval`) never supersedes
`guard`/`scope`. The consumer therefore adds a third narrow command, `rejudge`: only when the gate
just measured green, it finds the newest RED `guard`/`scope` rows at that exact head, runs
`gh run rerun <run> --failed` (same tree, failed jobs only — never the whole fan-out), waits bounded
for completion and dispatches the manual `ci-verdict` re-judge for that run+sha. GitHub then posts
fresh `guard`/`scope` rows at the unchanged head, which replace the stale reds. A red gate, a
non-ancestor marker or an unreadable run id never reaches this path. `actions: write` is the only
permission added, for the re-run and the dispatch.

## Proof and negative controls

At PR #3327's unchanged head: `make acceptance-writeback-reeval-probe ISSUE_BODY=<live #3321 body>
ISSUE=3321` printed `eligible=True`, `pr=3327`, `head=baafc0ec…`; `make
acceptance-writeback-reeval-verdict …` printed `[check-pr-acceptance] OK` then
`conclusion=success` — the command and check id are quoted in the fixing PR. Negative control at
the same head with one unticked box (`--gh` stub returning a hermetic issue body) made the
**unchanged gate** fail rc=1 and name `item 4 still unchecked`; the live write-back body passes
rc=0. A marker citing a non-ancestor head yields `conclusion=failure` naming #2288/#3108. Eleven
hermetic tests pass in `llgenie/test:latest` (`python -m pytest --noconftest
tests/test_acceptance_writeback_reeval.py -q` → 11 passed). Negative control: restoring the
pre-fix script/workflow/mk/Makefile from HEAD while keeping the new tests gives
`4 failed, 6 passed` then, after the re-judge half was added, `5 failed, 6 passed` when the full
new test file is laid over the pre-fix tree while the fix tree stays `11 passed`. The live API read
at the unchanged head selected only the two genuinely red runs (`46325026964` scope, `46325026971`
guard). A pre-merge `workflow_dispatch` test of the new workflow is impossible: GitHub answers
`HTTP 404: workflow ... not found on the default branch` until the PR lands.

## Gates

`make check-workflows check-dispatch-forms check-wiring check-docs lint check-proc-gate
check-module-names` exit 0 at the fix head. `data/security-policy.json` still reads
`enforce_events=[schedule,workflow_dispatch]`; `make check-security-scan` is untouched. No merge,
no push to main, no peer-branch edit.

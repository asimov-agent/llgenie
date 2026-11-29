# A verdict-gated acceptance write-back now refreshes its own check-run (#3337)

Branch `fix/3337-acceptance-writeback-reeval`, cut from freshly fetched canonical main at
`1acfd50fed43a33eb56b4696eea28287d019a415` (AGENTS.md 1602 lines / 109563 bytes). Closes #3337.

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
`issues.edited` body carrying `(proven: comment=…/head=<40sha>)` that cites an OPEN PR **at that exact
head** closing the edited issue (REST `/pulls` nests the sha under `head.sha`, a shape the probe
handles); `verdict` re-runs the **unchanged** `make check-pr-acceptance` with the LIVE PR body at
that head and writes one check-run payload, posted through the same `gh api -X POST check-runs` path
the manual `ci-verdict` re-judge uses. A missing/ambiguous/non-ancestor head or an unticked box gets
`conclusion=failure`; no green is invented. `.github/workflows/acceptance-writeback-reeval.yml`
wires `issues.edited` + `workflow_dispatch` to those two make targets only — no schedule, no second
CI fan-out, no push/rebase/merge, no ticking. `docs/BOTS.md:1084` now states the consumer that
exists; a dated workflow-roster exemption records why this workflow is not auto-routed while the
run-failure-reactor is manual-only (#2293).

## Proof and negative controls

At PR #3327's unchanged head: `make acceptance-writeback-reeval-probe ISSUE_BODY=<live #3321 body>
ISSUE=3321` printed `eligible=True`, `pr=3327`, `head=baafc0ec…`; `make
acceptance-writeback-reeval-verdict …` printed `[check-pr-acceptance] OK` then
`conclusion=success` — the command and check id are quoted in the fixing PR. Negative control at
the same head with one unticked box (`--gh` stub returning a hermetic issue body) made the
**unchanged gate** fail rc=1 and name `item 4 still unchecked`; the live write-back body passes
rc=0. A marker citing a non-ancestor head yields `conclusion=failure` naming #2288/#3108. Seven
hermetic tests pass in `llgenie/test:latest` (`python -m pytest --noconftest
tests/test_acceptance_writeback_reeval.py -q` → 7 passed); the pre-fix tree has no consumer at all.

## Gates

`make check-workflows check-dispatch-forms check-wiring check-docs lint check-proc-gate
check-module-names` exit 0 at the fix head. `data/security-policy.json` still reads
`enforce_events=[schedule,workflow_dispatch]`; `make check-security-scan` is untouched. No merge,
no push to main, no peer-branch edit.

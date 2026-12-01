# check-security-scan admit-set — docs rows at 222e346f

## What changed

Measured at freshly fetched canonical `origin/main=222e346f1632478a103c3dcf0a0e93ba70e80a16`
(clean worktree at that sha; `origin/main` == `ls-remote` == API). Since #3441 (#3446, merge
`af6670a17`), `scripts/security_scan.py:67` holds `ADMISSIBLE_TRIGGERS = frozenset({"schedule",
"workflow_dispatch"})` and `check()` refuses (1) any `enforce_events` member outside that set and
(2) any workflow trigger firing outside it, naming every extra event and issue #738 — the old
two-name deny list (`push`/`pull_request`) let any NEW gating event through. The governing docs
still stated the pre-#3441 contract: `docs/SCANS.md:19-20` named only `push`/`pull_request` as
refused triggers, `docs/SCANS.md:45-57` still read "Any other event … is report-only … exits 0" as
the admission rule, and `docs/ARCHITECTURE.md:601-606` / `:788` still said only those two events
were refused. Zero `#3441` hits outside the change-note trio confirmed the gap.

Fix: the trigger paragraph in `docs/SCANS.md` now states the admit-set rule (admits only
`schedule` + `workflow_dispatch`; refuses any other trigger, naming every extra event, and refuses
any `enforce_events` member outside the set, citing #738 and #3441), keeping the #738 history
sentence verbatim. `docs/SCANS.md:54-55` now distinguishes runtime report-only (still true — exit 0
with findings counted/printed/uploaded/filed) from admission refusal (refused with exit 1, never
run report-only). `docs/ARCHITECTURE.md:601-606` and `:788` now carry the admit-set wording,
naming the admit-set and the #738/#3441 citation, with #738 and the scanner/pin obligations
untouched. `docs/ARCHITECTURE.md:633-635` now distinguishes report-only at runtime from the
#3441 admission refusal. No gate-logic, policy or workflow change.

## Why

`docs/` lines are the written contract a security lane and a reviewer read before editing the
workflow's `on:` block or `data/security-policy.json` `enforce_events`. As written, a lane adding
`pull_request_target:` or naming `merge_group` in `enforce_events` got a refusal from a rule the
governing docs never mention — the narrow "fails when push or pull_request" wording teaches that
any other gating event is legal or report-only, when the gate now refuses every non-daily event.
The same class as #3480/#3483/#3487/#3490/#3497: a gate whose admission contract changed and whose
rule-stating docs were not updated.

## Decisions

- **Additive only.** Existing obligations and citations (#738, #1285, #1284, #2235, the measured
  run 40525155122) stay verbatim; the admit-set rule is appended, never replacing the history.
- **Docs only.** No `scripts/security_scan.py`, `data/security-policy.json`,
  `.github/workflows/security-scan.yml` or gate test changes.
- **Note trio** (this change's own): `agent-wiki/` note, `docs/changes.d/` fragment, rendered
  `CHANGES.md` row — the existing #3441 note and fragment stay untouched.

## Gates

- `grep -c 3441 docs/SCANS.md` non-zero; the trigger paragraph states the admit-set rule.
- `make -s lint check-docs check-issue-bodies check-wiring check-pr-hygiene` — rc=0 at the PR head.

## Related

Issue #3527 (the doc-gap finding) · #3441/#3446 (the gate fix that introduced the admit-set) ·
#738 (the original own-pipeline rule) · #3418 (published-handoff steps) · #1123 (change → note →
fragment loop) · #934 (one fragment per change).

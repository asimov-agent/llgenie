# approval-verdict-deciding-run-3174 — Tasks

Checklist of record for issue #3174, measured at `origin/main=12d4f1ce227eb991ec933764c5a83156619bce08`
(fresh fetch this pass; the issue was filed at `11681f11b4b1d28a79764fdb25c8d13bf228af2e`).

## Diagnosis

- [x] 1.1 Read issue #3174 body and comments; confirmed no branch/PR from the 02:22Z `implementer`
      claim on origin and no existing PR mentioning #3174.
- [x] 1.2 Read `.github/workflows/auto-merge.yml` (job is `workflow_run` on `main`, line 37;
      `RUN_ID` at 155 is the CI run; the `make auto-merge` step at 183–214 forwards no deciding id).
- [x] 1.3 Read `scripts/auto_merge.py::approve` (520–540) and `announce_merge` (640–683): both
      cite `os.environ["GITHUB_RUN_ID"]`; `tests/test_auto_merge.py:2654–2679` encodes the premise.

## Fix + negative control

- [x] 2.1 Forward `DECIDING_RUN_ID: ${{ github.event.workflow_run.id }}` through the workflow and
      `mk/bots.mk` `auto-merge` target as `DECIDING_RUN_ID="$(DECIDING_RUN_ID)"`; remove all
      `GITHUB_RUN_ID` reads from both citable surfaces. Proven by
      `test_the_deciding_run_is_forwarded_and_the_job_run_is_never_cited`.
- [x] 2.2 Add `deciding_run()`: verify a supplied id at the judged head (`completed`/`success`) or
      resolve a green run at that head; cite nothing when unverifiable.
- [x] 2.3 Update the two tests that cite `GITHUB_RUN_ID` and add the negative control asserting a
      run at another head (or non-green) is never cited; prove the guard reds on the old tree and
      greens on the fix.
- [x] 2.4 Run the targeted tests and `make test-unit`; record the real run id/output.

## Docs + verification (final)

- [x] 3.1 `make openspec-validate NAME=approval-verdict-deciding-run-3174` passes; every task here
      ticked as verified.
- [x] 3.2 `agent-wiki/2026-11-29-approval-verdict-deciding-run-3174.md`, one `docs/changes.d/`
      row, `make changes-index`, and `CHANGES.md` land in the same atomic commit.
- [x] 3.3 `make check-docs`, `make lane-preflight` and the local unit gate pass; ticked acceptance
      mirrors in issue/PR/commit; one ready-for-review PR closes #3174; never merge.

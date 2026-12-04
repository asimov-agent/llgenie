# The closure read of a landing gets a credential (#5883)

**Issue:** [#5883](https://github.com/asimov-agent/llgenie/issues/5883)
**OpenSpec change:** `verify-closure-token` (capability `bot-step-credentials`)

## What was verified

`auto-merge.yml`'s step `verify the merged PR closed its issues (#5024)` ran `make verify-closure`
with only `REPO` and `PR` in its `env:` block. Measured on the `main` tip
`cd7ab9dff22dd4107e5f72296a3c0f279374158e`, run `47309031061` (job `merge`, step 10 of 11,
2026-12-04T09:42:55Z, merged PR #5872):

```
[verify-closure] gh pr view 5872 --repo asimov-agent/llgenie --json state,closingIssuesReferences,mergeCommit
failed (4): gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN environment variable.
make: *** [mk/bots.mk:421: verify-closure] Error 1
```

The step now declares `GH_TOKEN: ${{ github.token }}`, and the comment that claimed the ambient Actions
token was enough is replaced by the measurement.

`tests/test_bot_write_tokens.py` gained `GH_READ_STEPS` plus `gh_read_findings()`: a rostered step that
reaches `gh` through a make target (the recipe is followed into its scripts) must declare a credential.
The negative control strips the token line and the same check names the step.

The first CI run of this lane (47313495941, job `linux / unit`, step 6, rc=2) reddened on
`test_the_merge_uses_the_owner_pat_and_a_make_target`: its pin `GH_TOKEN: ${{ github.token }} not in
block` read the WHOLE file, so a correct read step looked like a merge made with the wrong credential.
The pin now extracts the `run: make auto-merge PR=` step and asserts against it, and adds that every step
holding the job token must be a read. A token rule pinned file-wide is a false positive waiting for the
next read step.

## Decisions

- **Job token for a read, owner PAT for the merge.** Issue #874's split: the read needs no write, and
  the PAT starts no workflows on merge (issue #493).
- **The roster stays explicit, the grounding stays derived.** A fully derived sweep over every step
  whose recipe reaches `gh` measures 11 tokenless steps on `main`; widening the gate to all of them
  would turn this lane into a 12-step refactor, so the check names the measured class and proves the
  target really reaches `gh` instead of trusting the list.

## Current status

`tests/test_bot_write_tokens.py`: 11 passed; `pytest tests/test_auto_merge.py -q -k "owner_pat or verify_closure or closure"`: 11 passed rc=0. `make check-workflows`, `make lint`,
`make openspec-validate NAME=verify-closure-token` and `make check-docs` green on this tree.

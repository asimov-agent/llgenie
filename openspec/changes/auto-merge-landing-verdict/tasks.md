# auto-merge-landing-verdict — Tasks

Issue: [#5024](https://github.com/asimov-agent/llgenie/issues/5024)

- [x] 1. `scripts/auto_merge.py`: `landing_verdict(gh, repo, pr, merged)` prints the landing as two named
      halves and returns `0` (landed + verified), `3` (landed, closure unverified), `2` (not merged). Every
      merge path in `_merge`, `_clear_review` and `_merge_review_cleared` ends in it.
- [x] 2. `scripts/auto_merge.py`: `--closure-step` makes the merge step exit on the merge decision alone
      and write `landed=true` to `$GITHUB_OUTPUT` when a merge landed; `mk/bots.mk` passes it when
      `CLOSURE_STEP=1`.
- [x] 3. `.github/workflows/auto-merge.yml`: `id: merge` + `CLOSURE_STEP=1` on the merge step, plus the
      separate `verify the merged PR closed its issues` step running `make verify-closure` gated on
      `steps.merge.outputs.landed == 'true'`.
- [x] 4. `scripts/verify_closure.py`: the docstring states the closure-half contract (0/1/2) and that the
      landing lane reads it as the second half, never as the merge result.
- [x] 5. `tests/test_auto_merge.py`: the merged-but-unverified path exits `3` with the landing line, a
      not-merged verdict exits `2`, `--closure-step` exits `0` + `landed=true` for a landed merge with an
      open reference, and the workflow pins the split.
- [x] 6. `docs/BOTS.md` and `README.md`: the landing lane is described as two steps with the two exit codes;
      `make changes-index` regenerates the changelog fragment.
- [x] 7. Verified before push: `make lint`, `make check-workflows`, `make check-wiring`, `make check-docs`,
      `make openspec-validate NAME=auto-merge-landing-verdict`, `make lane-preflight` and
      `python3 -m pytest tests/test_auto_merge.py` all exit 0 at the head.

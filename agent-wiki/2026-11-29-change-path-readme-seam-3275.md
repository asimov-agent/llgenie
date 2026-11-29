# 2026-11-29 — change-path README seam and full-history sync checkout (#3275)

Issue: [#3275](https://github.com/asimov-agent/llgenie/issues/3275)
PR: [#3284](https://github.com/asimov-agent/llgenie/pull/3284) (from `agent/issue-3275-registry-data` against `main`, head `8ac9c42c931b5e58466478df68aff3b300182ca7`)

## Verified

- Reproduced the four failures from sync job `141266037444` / run `46237280234` at head
  `0116dafa9768be23f4b8692f567a12101ff17c67`: with the sync's freshly downloaded README (tier
  tables reduced to "No trending model has evidence at N GB yet"), the matrix's top row flipped
  from `qwen3.8-27b` to `qwen3-8b`, the MoE quant URL test followed the wrong row, the honest
  oracle found no 16 GB tier, and the pinned pre-#2517 commit `d8700c60e` was absent from the
  shallow sync checkout (`git cat-file -e` -> 128).
- Negative control captured before the fix: `negative-control.log` shows the matrix nodes red
  with `TypeError: matrix() got an unexpected keyword argument 'readme_text'`, and the workflow
  test red with `assert [None] == [0]` against the pre-fix `registry-sync.yml`.
- With the fix: `fixed-5tests.log` -> `5 passed`; after a real `make sync-registry` on the tree,
  `postfix-4tests.log` -> `4 passed` for the four named nodes, no skip/deselect. The synced data
  was reverted before committing; the fix is source + fixture + workflow only.

## Decisions

- The tests were wrong to call a live, sync-replaced file "hermetic"; the vendored registry data
  was NOT wrong. `scripts/model_engine_pick.py::matrix()` now exposes the same `readme_path` /
  `readme_text` seam that `trend_list()` already had, and the tests inject a committed fixture
  whose tier order deliberately differs from its global "Most loved" order. Assertions on exact
  URLs and rows are unchanged; a new control proves the seam changes the answer.
- The fourth failure is a checkout-depth defect, not a test defect: `.github/workflows/registry-sync.yml`
  now checks out with `fetch-depth: 0`, and a unit test reads that step so a future shallow checkout
  is caught before the weekly sync gate.
- No assertion was weakened, no test deselected, and the three E2BIG failures (#3166 / #3180)
  were left untouched.

## Gate record

- `make lane-preflight` -> `preflight: OK (7 gate(s))`; `make openspec-validate NAME=fix-3275-change-path-readme-seam`,
  `make check-workflows`, `make lint`, `make check-docs` all rc 0; `check_pr_hygiene.py agents-line` OK.
- The first CI guard (run `46243885904`, job `141286554312`) failed `make check-pr-closing`: the PR's
  `Not covered` prose named out-of-scope work with verbs the gate reads as resolving claims. The PR
  body now says explicitly why it does not close the two out-of-scope items; `check_pr_closing.py check`
  reports OK locally. Body-only wording, no gate relaxed.
- The full host unit suite has one ambient failure in an untouched test (a live-profile SNAPSHOT race),
  reproduced identically on clean `origin/main` `945fcb4f3c9b45089c38fbe6680b5990dde063f3`;
  the authoritative verdict is the PR head's CI unit job.
- The second guard failed `make check-pr-acceptance` because this issue's acceptance boxes are
  verdict-gated write-backs and this lane may not tick them. The PR body's `## Not covered` now names
  the two post-merge criteria and the write-back as out of scope with linked work items;
  `check_pr_acceptance.py check` reports 0 violations locally. No issue box was self-ticked.

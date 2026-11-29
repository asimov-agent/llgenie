# fix-3275-change-path-readme-seam — proposal

Issue: [#3275](https://github.com/asimov-agent/llgenie/issues/3275)

## Why

The weekly `registry-sync.yml` job rewrites `data/trending-README.md` from upstream before it runs
`make test-unit`. At run `46237280234` (job `141266037444`, step 9, head
`0116dafa9768be23f4b8692f567a12101ff17c67`) upstream's README had **empty tier tables** ("No
trending model has evidence at N GB yet"), so three unit tests that call themselves hermetic but
read that live file red: the matrix's top row became `qwen3-8b` instead of the tier-first
`qwen3.8-27b`, the MoE quant URL test followed the wrong row, and the honest-oracle test found no
16 GB tier. The fourth failure is the pinned pre-#2517 commit `d8700c60e`: that test reads git
history, but the sync job's `actions/checkout` uses the default shallow depth, so `git cat-file -e`
exits 128. Result: `7 failed, 4615 passed`, the sync PR never opened, and change-path `make
test-unit` cannot gate a registry sync.

## What Changes

- `scripts/model_engine_pick.py::matrix()` gains the README injection seam already present on
  `trend_list()` / `tier_tables()` / `card_order()`: `readme_path` and `readme_text` keywords,
  threaded into the `trend_list()` call. Production defaults (`None`) stay byte-identical.
- A committed fixture `tests/fixtures/tier-order-README.md` carries a stable tier-local ranking and
  a deliberately different global "Most loved" ranking. The matrix tests and the honest-oracle
  test read THAT document through the seam, so a weekly sync cannot change their premise. Their
  assertions stay exact (URLs and order), and a negative-control case proves the seam discriminates
  by showing the global-only README selects a different top row.
- `.github/workflows/registry-sync.yml`'s `actions/checkout` gets `fetch-depth: 0`, so the sync
  job's clone contains the pinned pre-#2517 commit the oracle reads. A workflow test locks that
  fact (it fails on the pre-fix shallow checkout).

## Acceptance

- The four named tests pass on a tree with a freshly synced registry (`make sync-registry` then the
  four nodes, no skip/deselect) and on the committed tree.
- A negative control is red on the pre-fix tree: the global-only README yields `qwen3-8b` as the
  top row; the shallow-checkout workflow fails the fetch-depth test.
- `make openspec-validate NAME=fix-3275-change-path-readme-seam`, `make check-workflows`,
  `make lint`, `make test-unit` and `make lane-preflight` exit 0; one PR closes #3275.

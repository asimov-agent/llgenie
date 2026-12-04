# Battery concurrency policy: every landing head gets its own measurement (issue #5887)

Verified against `openspec/changes/battery-concurrency-policy/specs/ci-live-batteries/spec.md`.

## What was measured first

Both live batteries (`registry-liveness.yml`, `ci-hf-live.yml`) ran every push to `main` in ONE shared
concurrency group with `cancel-in-progress: false`. GitHub cancels a run queued in a group when a newer
run in that group is created. On 2026-12-04, on `origin/main` `cd7ab9dff22dd4107e5f72296a3c0f279374158e`:

- registry-liveness run `47310773975` created 09:53:38Z, cancelled 09:57:46Z — one second after push run
  `47311398526` was created (09:57:45Z);
- ci-hf-live schedule run `47310434586` cancelled 09:53:40Z — one second after push run `47310773995`
  was created.

`make post-merge-live-check` then read "the newest completed main run", which measured a different tree
than the landing being certified.

## Decisions

1. **Policy: every head is measured.** The group is keyed to the head on a push (`github.sha`) and to
   the run on a schedule (`github.run_id`). `cancel-in-progress` stays `false` — the #275 rule that a
   bot never cancels an in-progress run is untouched.
2. **The rule is derived, not prose.** `scripts/check_workflows.py::check_battery_concurrency` reads the
   battery roster from `scripts/post_merge_live_check.py::BATTERIES` itself, so a battery added to the
   landing checker is judged without editing the validator (the #3165 derived-roster precedent).
3. **A landing record names the head it read.** The checker reads the current `main` tip from the API
   (never the local checkout) and reds a battery whose newest run is headed at a different sha.

## Status

Implemented in `fix/step-scoped-credentials`; the targeted modules
(`tests/test_workflows_valid.py`, `tests/test_post_merge_live_check.py`) and `make lint` /
`make check-workflows` were run on the tree before the push.

## The CI failure this lane then had to fix

CI run `47343410444` (job `145085488549`) reddened `linux / unit` on
`test_a_battery_that_never_ran_on_main_is_red_never_a_silent_zero`: `assert 2 == 1`, with the captured
stderr `post-merge-live-check: CANNOT READ ('list' object has no attribute 'get')`. The test canned the
run seam but not the tip seam, so `main()` reached a live `gh` call — the exit code was a property of the
environment, not of the assertion. Reproduced hermetically in `llgenie/test:latest` (no `gh` on the PATH):
the same test exits 2 with `CANNOT READ ([Errno 2] No such file or directory: 'gh')`.

Fix: both tests that call `main([])` outside the `_runs` helper now patch `main_tip`, and
`test_no_live_seam_is_left_unpatched_in_the_live_check_tests` reads the module's own AST and names any
test that calls `main()` without canning the tip seam. Measured: the guard reports the two offenders
against the pre-fix head and `[]` at the fixed tree; the two modules pass 71/71 in the CI image and on
the host.

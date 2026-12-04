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

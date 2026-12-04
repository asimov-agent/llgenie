# Post-merge landing read now separates superseded, in-flight and failed batteries (issue #5886)

Verified against `openspec/changes/post-merge-cancelled-battery/`: `make post-merge-live-check`
(`scripts/post_merge_live_check.py`, `mk/engines.mk:178`) no longer reads "the newest completed main run"
as the landing evidence.

Measured on `origin/main` `cd7ab9dff2` (2026-12-04): registry-liveness run 47310773975 concluded
`cancelled` while its only job `ci-verdict` is `completed success`; it was cancelled at 09:57:46Z, one
second after the next push run 47311398526 was created (09:57:45Z). The same pattern holds for
ci-hf-live: 47310773995 cancelled the second 47311398540 was created, and the schedule run 47310434586
cancelled one second after 47310773995. Both workflows declare one concurrency group with
`cancel-in-progress: false` (`registry-liveness.yml:56-58`, `ci-hf-live.yml:44-46`), so the run GitHub
drops is a queued run, not a failed battery.

Decisions:
- A `cancelled` run is only evidence if one of its own jobs failed; otherwise it is a supersession and
  the verdict walks to the newest main run that actually ran, printing the dropped run ids.
- A run with no conclusion (`status` `pending`/`in_progress`/`queued`) is `pending`, and the landing
  exits 3 - not certifiable, not red.
- A battery whose only runs were all dropped is red ("never ran"), never a silent pass.
- The concurrency-policy question (per-head groups so every landing head gets a run) is not in scope
  here: it is issue #5887.

Status: 15 tests in `tests/test_post_merge_live_check.py` pass; the live read prints `state=pending`
for both batteries with `check-trend-list-matrix green=1`.

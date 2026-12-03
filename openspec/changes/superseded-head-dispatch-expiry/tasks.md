# Tasks: superseded-head-dispatch-expiry (#5053)

- [x] `scripts/engine_build_trigger.py`: `_queued_producer_runs` (paged read of the engine-build
      workflow's own run list, waiting rows only - `queued` OR `pending`, the measured spelling - with
      head sha/branch/created_at), pure
      `superseded_queued_runs(runs, branch, head_sha)`, and `expire_superseded_dispatches(...)`
      that cancels them and classifies an "already completed" refusal as `already-concluded`.
- [x] `check()` runs the expiry after the branch resolves and before the wave dispatches, prints
      the roster in its verdict, and names (never cancels) them under `--dry`.
- [x] `mk/engines.mk` forwards `HEAD=` as `--head`, and
      `.github/workflows/engine-build-pr-trigger.yml` passes
      `HEAD=${{ github.event.pull_request.head.sha }}` to `make engine-build-pr-trigger`.
- [x] Tests in `tests/test_engine_build_trigger.py`: the classifier (current head excluded, other
      branch excluded, missing sha excluded), the expiry cancelling superseded ids through the deep
      pages, the `already-concluded` refusal classification, dry-run naming without cancelling, and
      expiry-before-fan-out in a full `check()` run.
- [x] `docs/BOTS.md` carries the expiry section, `agent-wiki/2026-12-03-superseded-head-dispatch-expiry.md`
      records the measurement and decision, and `docs/changes.d/` carries its one-row fragment.
- [x] Proofs measured before push, at this head: `make lint` rc=0, `make check-wiring` rc=0,
      `make openspec-validate NAME=superseded-head-dispatch-expiry` rc=0,
      `make check-docs` rc=0, `pytest tests/test_engine_build_trigger.py` green in the container unit
      battery, and `make lane-preflight` rc=0 at the committed head.

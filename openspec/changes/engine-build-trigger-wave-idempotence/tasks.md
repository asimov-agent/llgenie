## 1. Measure the duplicate wave

- [x] Census `engine-build` dispatch runs on `origin/main` (`b489fb76f`, 2026-12-03): 278 dispatches
  created that day, 60 never concluded, 43 on head `965b4586e2` (PR #5048), 17 on `bdf77f21cc`
  (PR #5013); `engine-build-pr-trigger` (workflow id 405203031) started twice per open head.
  (measured: `gh api repos/asimov-agent/llgenie/actions/workflows/395994204/runs?per_page=100 --paginate`
  grouped by `head_sha`, rc=0)

## 2. Reuse the queued wave in the trigger

- [x] Add pure `open_wave_runs(runs, branch, head_sha)` and `reuse_open_wave(cells, wave)` to
  `scripts/engine_build_trigger.py`, pairing by head and count (never by run inputs).
  (proven: `pytest tests/test_engine_build_trigger.py rc=0` — 55 passed)
- [x] Read the producer roster once and share it with the #5053 expiry and the new pairing.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0`)
- [x] Dispatch only the deficit and print `[will] wave-reuse: <n> of <m> cells ...` in the fan-out plan.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0`)

## 3. Test the rule hermetically

- [x] Full-reuse test asserts zero `gh workflow run` dispatches and the reused run ids in the verdict
  output; the deficit test asserts exactly 2 dispatches for 3 cells with 1 queued producer.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0`)
- [x] A dead head's rows are never paired as this head's wave.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0`)

## 4. Refuse to build a wave for a head the branch no longer has

- [x] `branch_head_sha(repo, branch, gh)` reads the branch ref through the `_gh` seam (a `path=` for
  an endpoint that is not under `actions/`) and answers "" when the read fails.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0`)
- [x] `check()` compares its own head with the live ref before the fan-out and returns 0 having
  dispatched nothing when the ref has moved; an unreadable ref proceeds with the full wave.
  (proven: `pytest tests/test_engine_build_trigger.py rc=0` — both directions asserted)

## 5. Document and gate before push

- [x] `docs/BOTS.md` carries a section on wave reuse; `mk/engines.mk` target description names it.
- [x] `make lint` and `make check-docs` pass locally on this tree.
- [x] `make openspec-validate NAME=engine-build-trigger-wave-idempotence` exits 0.

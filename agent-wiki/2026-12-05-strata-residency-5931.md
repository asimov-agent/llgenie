# Strata's residency flags are derived, not exempted (issue #5931)

Spec: `openspec/changes/strata-residency/` (issue #5931, split out of #245; PR pending).

## What was verified against the spec

- **The engine's own semantics were read at the pin, not guessed.** At `v0.2.23` /
  `3cc9d598dcf98b7e7efd3cc706d818c97fceb292` the pinned `engine/src/program/generate.cpp` says:
  `--resident-budget-gib N` is "the resident mode with a RAM budget - the N GiB of experts the
  GPU" holds, `--mmap-experts` "opt OUT of the resident expert arena, back to MapViewOfFile"
  (a bare flag, no argument), `vram_reserve_mib = 700` with the comment "no smaller automatic
  reserve" (#496), and `--kv-resident N` "keep N cells of each QSA layer in VRAM (min 20480)".
- **One placement owns all four numbers.** `kv_placement()` now returns `resident_budget_gib`,
  `vram_reserve_mib`, `mmap_experts` and `kv_resident` from the same `room`/`share`/`ram_room`
  arithmetic that chooses the KV type. The reserve is the engine's 700 MiB plus the MiB of cache
  placed on the card, so the expert complement keeps exactly the slice the room calculation
  assumed; when the cache streams, llgenie asks for nothing and the automatic 700 MiB is what
  the arithmetic already used.
- **The 20480 floor is a real constraint, not a style choice.** `--kv-resident` is emitted only
  when the card's remaining room can hold at least the engine's minimum number of cells. On a
  1.8 GiB card the room is 91 MiB and the resident slice would be 9,036 cells - below the floor -
  so llgenie emits no flag rather than a value the engine rejects (locked by
  `tests/test_context_policy.py::test_resident_kv_cells_floor_at_the_engine_minimum`).
- **Nothing is baked.** The skill's `pre_launch` carries
  `${LLGENIE_RESIDENT_BUDGET:+--resident-budget-gib $LLGENIE_RESIDENT_BUDGET}`,
  `${LLGENIE_VRAM_RESERVE:+--vram-reserve-mib $LLGENIE_VRAM_RESERVE}`,
  `${LLGENIE_MMAP_EXPERTS:+--mmap-experts}` and
  `${LLGENIE_KV_RESIDENT:+--kv-resident $LLGENIE_KV_RESIDENT}`; `scripts/llgenie_serve.py`
  exports them from the detected card and host. A zero budget exports the empty string, so the
  engine's own resident default is left alone instead of being forced to 0 GiB.
- **The gate's non-vacuity had to be re-pointed.** `tests/test_check_engine_skill_flags.py`
  proved itself non-vacuous by stripping Strata's `(operator-only)` declaration; that
  declaration is now gone because every residency flag is emitted, so the test strips the
  emission from a copy of the generated params instead and still reports drift.
- **Measured gates:** `make -s generate-engine-params ENGINE=strata` rc=0 (1 file changed),
  `make -s check-engine-skill-flags` rc=0 ("23 documented flags, every one emitted or marked
  operator-only", census: all seven Strata flags `emitted`), `make -s check-context-policy` rc=0
  (18 skills), `pytest tests/test_context_policy.py tests/test_check_engine_skill_flags.py
  tests/test_llgenie_serve.py` rc=0 (299 passed).

## Decisions

- **Emit, don't exempt.** Issue #245 marked the four residency flags `(operator-only)` because
  the engine reads `LLAMA_RESIDENT_BUDGET_GB` itself. The exemption kept the gate green while
  leaving the most consequential Strata parameter - how much of the expert cache lives on the
  card - to a default nobody chose. llgenie now passes the flag and never sets the env var, so
  the budget is authored exactly once.
- **The reserve is raised only for a card-resident cache.** Growing it when the cache streams
  would shrink the expert complement for no reason; the room calculation's 700 MiB assumption is
  then the engine's own default and llgenie says nothing.
- **Half the card room is the ceiling for the resident KV slice**, mirroring the fifth-of-the-room
  cap `KV_ROOM_SHARE` puts on the cache: the resident slice and the experts are competing for the
  same card, and the engine's point is the experts.

## Why

Issue #5931: the Strata skill documents four residency flags and the generated launch emits
none of them. `skills/engines/strata/SKILL.md:87-92` marks `--resident-budget-gib`,
`--mmap-experts`, `--vram-reserve-mib` and `--kv-resident` as `(operator-only)`, which is the
exemption `make check-engine-skill-flags` (issue #242) accepts - but it is a documentation
escape, not a derivation. Issue #245 (PR #5933) derived the context, the KV type and the
streaming decision from the card and the host; `kv_placement()` already computes `room_bytes`
and a `resident_budget_gib`, and simply never carries those numbers into the launch. The
consequence measured in the issue: on a 16 GiB card with 70.63 GiB of weights the expert arena
- the whole point of the engine - is sized by a default nobody chose.

At the held pin `v0.2.23` / `3cc9d598dcf98b7e7efd3cc706d818c97fceb292` the engine's own source
states the semantics llgenie must respect: `--resident-budget-gib N` is "the resident mode with
a RAM budget - the N GiB of experts the GPU [can hold]", `--mmap-experts` "opt OUT of the
resident expert arena, back to MapViewOfFile", `--vram-reserve-mib` defaults to 700 with the
comment "no smaller automatic reserve" (#496), and `--kv-resident N` "keep N cells of each QSA
layer in VRAM (min 20480)".

## What Changes

- `scripts/context_policy.py` derives the four residency numbers from the same arithmetic that
  picks the KV type: the expert budget is the host RAM left after the cache the launch already
  reserved, the mmap decision is the weights-vs-RAM rule already used for `--low-ram`, the VRAM
  reserve is the engine's 700 MiB default grown by the cache that sits on the card, and the
  resident KV cells are the cells the card room can hold, floored at the engine's 20480.
- `scripts/llgenie_serve.py` exports those decisions into the launch environment next to
  `LLGENIE_CONTEXT`/`LLGENIE_KV`.
- The Strata skill emits them through the `:+` indirection, exactly like `--context` and
  `--kv`, so no number is baked into the frozen params (issue #245's rule), and its hardware
  section stops marking them `(operator-only)`.
- `make check-engine-skill-flags` then sees every documented flag emitted, with no flag
  re-marked operator-only (issue #242).

## Out of scope

- Choosing the quant tier from the card is issue #246.
- The engine's `LLAMA_RESIDENT_BUDGET_GB` environment variable is not set by llgenie: the
  launch passes the flag, and authoring the env var too would contradict the engine
  (issue #5931's step 1).

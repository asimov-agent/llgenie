# Strata's cache and window are derived from the card and the host RAM (issue #245)

## What was verified against the spec (`openspec/changes/strata-launch-params/`)

- **One policy module owns the arithmetic.** `scripts/context_policy.py` gained the KV half of
  the policy: `declared_kv_policy()`, `kv_bytes_per_token()`, `kv_room_bytes()`,
  `kv_operator_override()`, `kv_placement()` and `kv_line()`. The numbers are the engine's own —
  `UD_FIT_KV_BYTES` (2112 fp16 / 1056 int8 / 576 q4_0 / 816 k8v4 bytes per token per attention
  layer), 13 layers at the v0.2.15 pin, 250 MiB runtime, 802 MiB MTP draft, 700 MiB reserve —
  read from `data/vendor/strata/setup.py`, never invented in llgenie.
- **The order of harm is the engine's.** `kv_placement()` walks the ladder `262144, 65536,
  32768, 16384, 8192` and, at each window, for each type in the engine's order (`int8`, then
  `q4_0`), places the cache resident on the card if a fifth of the card room holds it, otherwise
  streams it to RAM if the host has the RAM — only then does the window step down. On the
  reporting host (15.99 GiB card, 62 GiB RAM) that reproduces exactly the command the issue
  measured by hand: `--context 262144 --kv int8 --kv-streaming on`. The fifth cap exists so the
  expert cache — the point of Strata — is not squeezed out.
- **Values are resolved at launch, not baked.** `skills/engines/strata/SKILL.md`'s `pre_launch`
  carries `${LLGENIE_CONTEXT:+--context $LLGENIE_CONTEXT}`, `${LLGENIE_KV:+--kv $LLGENIE_KV}`,
  `${LLGENIE_KV_STREAMING:+--kv-streaming $LLGENIE_KV_STREAMING}` and
  `${LLGENIE_LOW_RAM:+--low-ram $LLGENIE_LOW_RAM}`; `scripts/llgenie_serve.py` exports those four
  from the detected card and host before exec. The same image therefore behaves differently on a
  24 GiB card and a 16 GiB card, which is what issue #245 asks for.
- **The gate mirrors the #244 rule for the cache.** `context_policy.findings()` reports a skill
  that declares `kv_policy: derived` but renders no `--kv`, and one that declares
  `engine-decides` but renders one. `make check-context-policy` reports 18 skills, Strata `derived`
  for both window and cache; `make check-engine-skill-flags` reports 20 documented flags, every one
  emitted or marked `(operator-only)` (issue #242).
- **The window now comes from the model map.** `model_map_ceiling(skill_id)` returns the trained
  ceiling from `data/<id>_models.json` and `None` when an engine has no map, so the ceiling is read
  rather than guessed (issues #243, #244).

## Key decisions

- `--low-ram` is only overridden when there is a measured reason: weights larger than the RAM left
  on the host are mmap'd; otherwise the engine's own `auto` is left alone.
- `--resident-budget-gib`, `--mmap-experts`, `--vram-reserve-mib` and `--kv-resident` stay
  `(operator-only)`: the engine reads `LLAMA_RESIDENT_BUDGET_GB` itself, and authoring it twice
  would contradict it. Making them derived is a separate issue, not this one.
- An unknown `LLGENIE_KV` value is ignored, never silently billed (the #247 lesson).

## Current status

`tests/test_context_policy.py` + `tests/test_strata_download.py`: 55 passed. `check-context-policy`,
`check-engine-skill-flags`, `check-docs`, `lint` and `lane-preflight` are green on the branch; the
full unit battery runs in the PR's CI lane (issue #245, PR #5933). A live before/after run against
the reporting host's 16 GiB card needs a human-authorized engine start and is tracked as
https://github.com/asimov-agent/llgenie/issues/5932; deriving the residency flags is
https://github.com/asimov-agent/llgenie/issues/5931.

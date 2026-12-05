# Two memory questions, two functions (issue #5924)

**Verified against:** the OpenSpec change `memory-denominators` (proposal +
`specs/serving-memory/spec.md`, 4 GIVEN/WHEN/THEN scenarios). Issue #5924, split out
of the llama.cpp serving-flag audit #91.

## What was measured

`scripts/llgenie_serve.py` carried its own `read_total_ram_bytes()` (its own `sysctl`
and `/proc/meminfo` reads) while `scripts/detect_server.py::detect_card_ram_bytes()`
returned a discrete GPU's VRAM when one was present. `mtp_depth_for_card(None)` resolved
the missing card through the system figure, so a 16 GiB card on a 62 GiB host picked the
bin for 62 GiB.

## Decision

- `detect_server.system_ram_bytes()` is the only implementation of "how much RAM does
  this machine have"; `detect_card_ram_bytes()` answers "how much memory can this launch
  use" and falls through to the system figure only when no discrete card exists.
- `llgenie_serve.read_total_ram_bytes()` delegates, so there is one reader.
- The tier folder is documented as a storage label bounded by host RAM; launch-fit
  decisions (`-c`, `-ngl`, MTP depth) use the card figure.
- The existing test that pinned the old system-RAM fallback was re-anchored to the card
  seam rather than deleted.

## Status

Implemented on `feat/memory-denominators`; 280 tests pass in the serve + detect suites,
including five new denominator tests.

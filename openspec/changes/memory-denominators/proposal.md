## Why

Two memory questions shared one answer path. `scripts/detect_server.py::detect_card_ram_bytes()`
reports a discrete GPU's VRAM when one is present, while `scripts/llgenie_serve.py` kept its
own `read_total_ram_bytes()` with a duplicated sysctl / /proc/meminfo reader. Nothing named
which denominator a decision may use, and `mtp_depth_for_card(None)` fell back to the system
figure — so on a 16 GiB card with 62 GiB of RAM the MTP depth was chosen as if the card were
62 GiB. Issue #5924 (split out of the llama.cpp flag audit #91) asks for one function per
question and a route that cannot mix them.

## What Changes

- `detect_server.system_ram_bytes()` is the single source for "how much RAM does this machine
  have"; `detect_server.detect_card_ram_bytes()` is the single source for "how much memory can
  this launch use", and falls through to the system figure only when no discrete card exists.
- `llgenie_serve.read_total_ram_bytes()` delegates to it; its duplicated reader is removed.
- Every card-class decision (MTP depth, context, KV, offload layers) resolves an unset card
  through the card detector, never through the system figure.
- Docstrings state the denominator at each decision, and the tier folder is documented as a
  storage label bounded by host RAM.

## Capabilities

- serving-memory

## Impact

Two scripts, four test additions, no behaviour change for a cardless host (unified memory
still resolves to system RAM through one path).

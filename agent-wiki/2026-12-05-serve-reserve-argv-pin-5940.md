# Prove the memory reserve in the launched argv (issue #5940)

## What was verified against the spec

The serving-memory requirement added by #5925 (PR #5926) names one reserve, but every
proof behind it measured the helper functions. This lane adds the observable the spec
now states: the argv `llgenie_serve.main` gives `llama-server`.

`tests/test_llgenie_serve.py::test_a_card_below_the_reserve_offloads_no_layers_in_the_argv`
runs the real launch path with a fake `llama-server` binary, a 2 GiB card and a 5.93 GB
65-layer Prism packing, and asserts:

- `reserve_bytes(2 GiB) == OS_OVERHEAD` - the floor survives the half-pool clamp;
- the emitted argv carries `-ngl 0`, so nothing is claimed resident on a card that
  cannot hold it.

The scenario added to `openspec/changes/serve-reserve-argv-pin/specs/serving-memory/spec.md`
is GIVEN/WHEN/THEN with that test named as its evidence.

## Key decisions

- One test, not a rewrite: the parametrized vram cases already cover many cards; the gap
  was that no test read the argv and the reserve together on the smallest card.
- The evidence is hermetic (a fake server binary), so the suite needs no engine and no
  network.

## Current status

OpenSpec validates, the targeted file passes (257 tests), and the PR is
https://github.com/asimov-agent/llgenie/pull/5941 - CI gives the merge verdict.

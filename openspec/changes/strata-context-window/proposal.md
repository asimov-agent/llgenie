# strata-context-window — proposal

Issue: [#243](https://github.com/asimov-agent/llgenie/issues/243) — `data/strata_models.json`
carries no context window, so nothing downstream can know that Qwen3.8-Flash-Next serves 262,144.

## Why

`make sync-strata-models` already reads Strata's pinned `setup.py` and writes its `FAMILIES` /
`MODELS` / `HF_REVISIONS` tables into `data/strata_models.json`, and `make check-strata-models`
(hermetic since #519, a `ci-unit` step) fails when that map drifts from the vendored pin. The map
carries download size, RAM tier, shards and Hub revision — but not the context window. Measured at
the current pin `0a80d5e5ed2f3c7602efb9d697be71a6321abf62`:

```
$ python3 -c "import json; d=json.load(open('data/strata_models.json')); print(list(d.keys()))"
['_generated_by', 'source', 'ref', 'pinned', 'hf_revisions', 'families', 'models']
$ grep -cE 'context|window|ctx' data/strata_models.json
0
```

The number *is* present in the vendored source, so carrying it costs nothing:

```
CONTEXTS = [8192, 32768, 65536, 131072, 204800, 262144, 393216, 524288]
def derived_factor(ctx: int, trained: int = 262144) -> float
def resolve_rope(ctx: int, scaling, scale, trained: int = 262144)
```

Any context policy (issue [#244](https://github.com/asimov-agent/llgenie/issues/244)) or hardware
derivation (issue [#245](https://github.com/asimov-agent/llgenie/issues/245)) needs this field;
today the only place 262,144 lives is a hand-written command in the docs.

## What Changes

- `scripts/strata_models.py::extract()` writes a `context` (the model's trained window) for every
  family, and a `context_options` ladder from `CONTEXTS`, derived from the pinned `setup.py`
  itself — never from a llgenie-side constant. If the pinned source names no trained window,
  `sync` fails loudly instead of guessing.
- `scripts/strata_models.py::family_shape_problems()` (the shape invariant `check` enforces)
  requires every family to carry a positive integer `context`, so a map that loses the field is
  red, not silently older.
- `scripts/model_engine_pick.py` gains `strata_context(family)`, the consumer the issue asks for:
  it answers "what window can this Strata choice serve?" from the committed map, with no Hub call.
- `data/strata_models.json` is regenerated from the vendored pin so the committed map matches.

## Not covered

- Deriving the served context from hardware/KV budget — that is issue
  [#245](https://github.com/asimov-agent/llgenie/issues/245), its own work item.
- Stating the cross-engine context policy in the docs — that is issue
  [#244](https://github.com/asimov-agent/llgenie/issues/244), its own work item.

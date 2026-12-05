## Why

`scripts/llgenie_serve.py` enables reasoning for a reasoning-capable model
(`--reasoning on --reasoning-format deepseek`) and never says how much reasoning
the launch can afford. llama.cpp exposes `--reasoning-effort LEVEL` — present at
the engine's pinned ref `779b413a673d8c05b3be7c7108bf5d5e45841f9b` (measured with
`curl -s .../common/arg.cpp | grep -oE '"--[a-z0-9-]*(reason|budget|think)[a-z0-9-]*'`)
— and it feeds `reasoning_effort` into the chat template. The serve path has zero
occurrences of the flag (issue #5923), so every reasoning model runs on whatever
the template defaults to. That default is the failure mode the pr-fix-bot skill
already records: a model that "burns its whole output cap on hidden reasoning and
writes nothing".

## What Changes

- `reasoning_effort(meta, ctx, env=None)` derives the level from what the launch
  already knows: the chat template (does it read the knob at all?) and the context
  window that was sized from the card's KV budget.
- The level set is llama.cpp's own: `minimal`, `low`, `medium`, `high`, `xhigh`,
  `max`, each with a thinking-token budget.
- `LLGENIE_REASONING_EFFORT` (legacy `LLAMA_REASONING_EFFORT`) overrides the
  derivation; an unrecognised value emits no flag rather than a guess.
- `README.md` states the rule next to the `-np` and `--jinja` rules.

## Capabilities

- serving-parameters

## Impact

One derivation in one file, hermetic tests, no new dependency, no engine rebuild:
the flag reaches llama.cpp through the same `build_command` argv the serve path
already assembles.

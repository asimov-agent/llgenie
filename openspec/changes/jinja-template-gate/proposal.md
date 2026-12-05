## Why

`scripts/llgenie_serve.py` emits `--jinja` whenever the GGUF header carries *any*
chat-template string (line 1295: `if meta.get("chat_template"):`). The flag's
meaning is "render the chat template with Jinja", so a template that contains no
Jinja delimiters still gets the flag: the launch asserts a capability the model
does not declare. The llama.cpp flag audit (#91) records this as a rule applied
without inspecting the metadata, and it was split out as issue #5922.

## What Changes

- The `--jinja` decision becomes a derivation: `jinja_template(meta, env=None)`
  returns True only when the header's chat template actually contains Jinja
  syntax (`{{` or `{%`).
- An empty/unreadable template keeps today's behaviour: no `--jinja`.
- An operator override seam (`LLGENIE_JINJA`, legacy `LLAMA_JINJA`) wins over the
  derivation: `0`/`off`/`no`/`false` forces the flag off, any other non-empty
  value forces it on.
- `README.md` states the new rule in the serving-parameters section.

## Impact

- Affected code: `scripts/llgenie_serve.py` (new helper + the one `cmd +=`
  site), `tests/test_llgenie_serve.py`, `README.md`, `agent-wiki/`,
  `docs/changes.d/`.
- No existing gate or test is weakened: no test in the repo asserts the
  unconditional presence of `--jinja`.

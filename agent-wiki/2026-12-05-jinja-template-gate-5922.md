# `--jinja` gated on the template's own syntax (issue #5922)

**Verified against:** the OpenSpec change `jinja-template-gate` (proposal +
`specs/serving-parameters/spec.md`, 4 GIVEN/WHEN/THEN scenarios). Issue #5922,
split out of the llama.cpp serving-flag audit #91.

## What was measured

Before this change `scripts/llgenie_serve.py` emitted `--jinja` for *any* non-empty
`tokenizer.chat_template` string in the GGUF header:

```python
if meta.get("chat_template"):
    cmd += ["--jinja"]
```

The flag tells llama.cpp to render the chat template through its Jinja engine, so
the presence of a string is not the same fact as the presence of Jinja syntax.

## Decision

- `jinja_template(meta, env=None)` returns True only when the template carries a
  Jinja delimiter (`{{` or `{%`).
- No template, or an empty one: no flag — unchanged behaviour.
- `LLGENIE_JINJA` (legacy alias `LLAMA_JINJA`) overrides the measurement in either
  direction; an empty seam value is not an override.
- The test stubs that fed the existing `--jinja` assertions were plain strings
  (`"qwen"`, `"llama3"`, `"chat"`). They were replaced with realistic Jinja stubs
  (`JINJA_STUB` / `PLAIN_STUB`), so no assertion was deleted or weakened.

## Status

Implemented on `feat/jinja-template-gate`; hermetic tests cover the derivation,
both override directions, the deprecated alias, and the `build_command` branch.

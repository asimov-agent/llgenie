# The main-ruleset guard reads a key GitHub never returns

**Issue:** #6505

`scripts/check_main_ruleset.py` measures the `main` ruleset (id `24862727`) and fails when the
`required_status_checks` rule is missing or under-pinned. It read the contexts from
`parameters["contexts"]` — the key of the legacy `/branches/main/protection` endpoint. A ruleset
spells the same rule differently, measured 2026-12-08 with
`gh api repos/asimov-agent/llgenie/rulesets/24862727 --jq .rules`:

```json
{"type": "required_status_checks",
 "parameters": {"do_not_enforce_on_create": false,
                "required_status_checks": [{"context": "guard"}, ...],
                "strict_required_status_checks_policy": false}}
```

So a ruleset that pins every pinned context read as unprotected, and `make main-ruleset-apply` —
which built the PUT body with the same wrong key — was answered `422 Invalid property /rules/2:
data matches no possible input` (measured on a dry body sent with `APPLY=1`). A standing red gate on
a green state teaches every lane to ignore the one platform block that stops a red merge landing on
`main`.

`required_contexts()` now reads `parameters.required_status_checks` (objects with a `context` key, or
plain strings) and keeps `parameters.contexts` as a fallback, so an existing fixture or an org-level
ruleset still parses. `apply_body()` emits the accepted shape: the array of `{context: ...}` entries
plus `strict_required_status_checks_policy` and `do_not_enforce_on_create` at the parameter level,
still additive over whatever rules the ruleset already carries.

**Verified against the spec.** `openspec/changes/main-ruleset-schema/` (proposal, spec with four
Given/When/Then scenarios, tasks). `tests/fixtures/main-ruleset-live-shape.json` is the live ruleset
copied byte for byte; `tests/fixtures/main-ruleset-empty-array.json` is the rule present with no
contexts. `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_check_main_ruleset.py` runs 11
passed, and `make -s check-main-ruleset` reports
`[main-ruleset] GREEN: main's ruleset requires each pinned status check` against the live ruleset.

Related: [[2026-11-01-registry-liveness-main-red]] and [[2026-10-21-auto-merge-green-prs]] — both are
the "a merge landed without a check reading it" family this gate exists to close.

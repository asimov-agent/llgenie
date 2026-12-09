# Main ruleset schema fix — tasks

- [x] read the contexts from `parameters.required_status_checks` in `scripts/check_main_ruleset.py`, keeping the legacy `contexts` key as a fallback (`scripts/check_main_ruleset.py:96`, `pytest tests/test_check_main_ruleset.py` rc=0, 11 passed)
- [x] make `apply_body()` emit the ruleset array shape GitHub accepts, additive only (`scripts/check_main_ruleset.py:168`, `test_apply_body_is_add_only` asserts no `contexts` key)
- [x] add `tests/fixtures/main-ruleset-live-shape.json` copied from the measured live ruleset id 24862727 (`gh api repos/asimov-agent/llgenie/rulesets/24862727`, 2026-12-08)
- [x] add the four unit tests named in the spec scenarios and run them (`test_live_shape_fixture_is_green`, `test_legacy_contexts_key_still_parses`, `test_empty_array_rule_is_still_red`, updated `test_apply_body_is_add_only`)
- [x] verify the guard reads the live ruleset green: `make -s check-main-ruleset` rc=0, prints "GREEN: main's ruleset requires each pinned status check"
- [x] record the landing in a dated `agent-wiki/` note naming the issue and the PR (`agent-wiki/2026-12-08-main-ruleset-context-shape-6505.md`)

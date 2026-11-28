# Verification: agent model catalog and image profiles on the merged tree (#3087)

Verification-only PR for issue #3087. No model id, fallback order, referee constant, or checker policy is changed. The tree is `origin/main@6456f9e9ead053beb25b497af9044965f083d80c`, which already carries #3086's merge `be5009ee` and the documented known-absent policy. The branch was rebuilt onto that freshly fetched main before the first edit (main had advanced from the dispatch-time `c8651b03`).

## What was measured

Live Nous catalog check, `2026-11-28T20:36:58Z`, in a standalone clone of the pushed base (not a linked worktree):

```
make check-agent-model-catalog     rc=0
[agent-model-catalog] hermes-base-config.yaml declares 5 chain model ids
member meituan/longcat-2.5:free: absent from the catalog, tracked as #3087
[agent-model-catalog] catalog check: OK — every chain member is listed with a matching budget
```

`model.default` and the `nous-longcat` alias still point at `meituan/longcat-2.5:free`; the absence is informational under `model.catalog_known_absent: {meituan/longcat-2.5:free: 3087}` and is tracked to #3087. No re-pin was made.

Agent image profiles, same tree:

```
make agent-image-profiles-check    rc=0
[agent] [profiles-check] checking 13 manifest lanes under $HOME/.hermes
[agent] [profiles-check] OK: all 13 manifest lanes provisioned under $HOME/.hermes
[agent] [profiles-check] OK: all 13 manifest lanes resolve through Hermes locally
```

Tests: `python3 -m pytest tests/test_check_agent_model_catalog.py tests/test_agent_model_pin.py -q` -> `44 passed in 0.38s`, including `test_a_tracked_absence_is_informational_but_an_untracked_one_still_reds` and `test_a_config_declaring_no_models_refuses_to_pass_vacuously`. An untracked absence still reds.

`git diff --name-only origin/main..HEAD` was empty before this note was added: `PRIMARY_MODEL` at `scripts/agent_model_pin.py:43`, `fallback_providers[0]` (`tencent/hy4-flash:free`) and the silent-retry guard at lines 123-124 are untouched.

## Not covered

- No primary re-pin, no change to the #2929 chain policy, no elimination of the runtime first-hop 404, no re-litigation of #3026's two decided re-pins, and no merge/arm/approval by this lane.

# Fix: read the ruleset's required checks in the shape GitHub actually returns

## Why

`make check-main-ruleset` reports `required_status_checks contexts:` empty and exits RED even though the
`main` ruleset (id `24862727`) now carries a `required_status_checks` rule. Measured 2026-12-08 against
`gh api repos/asimov-agent/llgenie/rulesets/24862727`: the rule's parameters are

```json
{"do_not_enforce_on_create": false,
 "required_status_checks": [{"context": "guard"}, ...],
 "strict_required_status_checks_policy": false}
```

`scripts/check_main_ruleset.py::required_contexts` reads `parameters["contexts"]` — the key of the legacy
`/branches/main/protection` endpoint, not of a ruleset. So the guard cannot see the contexts it exists to
verify, and a protected `main` reads as unprotected.

The same wrong key is what the apply verb sends. Measured: a ruleset PUT whose parameters carry `contexts`
is answered `422 Invalid property /rules/2: data matches no possible input`, while the array-shaped body is
accepted. `make main-ruleset-apply` therefore cannot perform the repair it was written to prompt.

A standing red gate on a green state teaches every lane to ignore the one platform block that stops a red
merge landing on `main`.

## What changes

- `required_contexts()` reads `parameters.required_status_checks` (objects with a `context` key, or plain
  strings), and still accepts the legacy `contexts` list so existing fixtures and org-level rulesets parse.
- `apply_body()` emits the ruleset shape: an array of `{context: ...}` entries under
  `required_status_checks`, with `strict_required_status_checks_policy` at the parameter level. Additive
  only, existing non-status rules preserved verbatim.
- A fixture copied from the measured live ruleset joins the unit suite so the real shape is exercised
  offline; the gap fixture stays the red case.
- A dated change note records the measurement and the landing.

## Impact

The guard agrees with GitHub: a protected `main` reads green, an unprotected one still reads red, and
`make main-ruleset-apply` is a working add-only repair instead of a 422.

## Out of scope

- Nothing else. The ruleset mutation itself remains owner-admin-only and is not performed by this lane.

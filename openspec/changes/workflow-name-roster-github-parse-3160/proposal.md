## Why

At `12d4f1ce227eb991ec933764c5a83156619bce08` the shared workflow-name reader
(`scripts/verdict_roster.py::unquote`, used by `workflow_names`, `poster_workflows`, and
`check_workflows`) decodes a top-level `name:` with a line regex that keeps a bare ` #...` suffix.
GitHub parses that suffix as a YAML comment. **2 of 37** workflows therefore have a different name
in the guard/exemption fixture than in GitHub's own API:

```
arms.yml                  guard: 'arms — ... (rule 16, #873)'
                          GitHub: 'arms — ... (rule 16,'
engine-build-pr-trigger   guard: '... (issue #1633)'
                          GitHub: '... (issue'
```

`make check-workflows` is green on that tree. The guard that exists to stop a `workflow_run`
roster from rotting (#349) cannot see the drift: it reads one name, GitHub matches another, and a
fixture key carrying the correct GitHub-parsed name is reddened as `workflow-run-uncovered` plus
`workflow-run-exemption-stale` (measured rc=2). That is the #349 failure class one layer down.

## What Changes

- `scripts/verdict_roster.py::unquote` gains YAML plain-scalar semantics: a `#` preceded by
  whitespace ends an unquoted scalar (GitHub strips it), while a `#` inside quotes stays literal.
  One shared decoder keeps every consumer — `workflow_names`, `poster_workflows`,
  `workflow_run_lists`, `check_workflows` — on GitHub's side of the parse.
- The two exemption keys in `tests/fixtures/workflow-run-exemptions.json` are recorded under the
  names GitHub actually reports, so the fixture and the API agree.
- Regression tests prove a bare-`#` name is read exactly as GitHub reads it, a quoted-`#` name
  keeps its `#`, every shipped workflow's `name:` equals its YAML-parsed value, and a fixture key
  that still uses the pre-fix full string is reported stale (negative control: the guard is not
  merely made permissive).

## Impact

- Affected specs: `workflow-name-parity` (the guard's `name:` equals GitHub's parsed `name:`).
- Affected code: `scripts/verdict_roster.py`, `tests/fixtures/workflow-run-exemptions.json`,
  `tests/test_workflows_valid.py`.
- Affected lanes: `make check-workflows` (#349 roster coverage), `make test-unit`; no workflow
  file is renamed, so no `workflow_run.workflows:` roster and no `ci-verdict` file-identity
  comparison changes behaviour.

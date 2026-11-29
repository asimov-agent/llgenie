## 1. Make the shared name decoder match GitHub

- [x] 1.1 Added a plain-scalar comment rule to `scripts/verdict_roster.py::unquote`: a `#` preceded
      by whitespace ends an unquoted value; a quoted value keeps its `#` literal.
- [x] 1.2 Re-pointed the two `tests/fixtures/workflow-run-exemptions.json` keys to the names GitHub
      actually reports (bare-`#` names read as comments).

## 2. Prove the guard catches and accepts the right spelling

- [x] 2.1 Added regression tests: bare-`#` parses as GitHub does, quoted-`#` stays literal, every
      shipped workflow name equals its YAML parse, and a stale pre-fix key is still reported.
- [x] 2.2 Negative control run against the untouched base `12d4f1ce`: the new tests fail with 2
      mismatches / stale-key accepted (`3 failed, 43 deselected`, rc=1); on the fix they pass with 0
      mismatches (`3 passed`, rc=0).

## 3. Verify and land

- [x] 3.1 `make check-workflows` and `make test-unit` green at the branch head (4612 passed, rc=0);
      `make openspec-validate NAME=workflow-name-roster-github-parse-3160` rc=0.
- [x] 3.2 One atomic commit prepared with the AGENTS/BASE stamp, `## Acceptance criteria` and
      `closes #3160`, pushed as one ready-for-review PR; never hand-merge.

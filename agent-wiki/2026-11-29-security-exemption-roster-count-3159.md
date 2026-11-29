# 2026-11-29 — the security page states the real exemption roster count (#3159)

Measured at `origin/main 11681f11b4b1d28a79764fdb25c8d13bf228af2e`: `docs/SECURITY.md:73` said
that a workflow whose red is deliberately a work item is exempted in
`tests/fixtures/workflow-run-exemptions.json`, "today exactly one is: `security-scan`". The
fixture at the same sha holds **35** entries, not one:

```bash
python3 -c "import json; print(len(json.load(open('tests/fixtures/workflow-run-exemptions.json'))['workflows']))"
# 35
```

The predicate behind that number is the `workflows` map itself: each key is the exact top-level
`name:` of a workflow whose completed run no `workflow_run` consumer watches, and each value
carries the dated `reason` that makes the non-routing deliberate. `make check-workflows` refuses a
key that matches no workflow (STALE) or an entry with no `reason`, so the map cannot rot silently.
Re-measured at the same sha: 35/35 keys match a workflow `name:` and 35/35 carry a `reason`;
the `security-scan` entry is one of them (its findings go to `make security-issues` and
`security-bot`). Thirty of the 35 cite the manual-only owner directive of 2026-11-08 (#2293),
which grew the roster after the sentence was written.

The fix replaces the false sentence with the roster of record, the measured count, the command
that produced it and the predicate that defines it. No fixture, gate, test, script or workflow
changed — the record was wrong, not the routing. The PR closes #3159.

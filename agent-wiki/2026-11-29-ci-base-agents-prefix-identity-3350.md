# `BASE:` vs `AGENTS:` compares commit identity, not sha spelling (#3350)

Board task `t_395cddc6`, issue #3350. Measured at freshly fetched canonical `origin/main@b6b4043090925d2132e16da9e016feda9588e539` (`asimov-agent/llgenie`).

## The measured class

Run `46243919429` (`CI` / `guard`, job `141286658136`, head `a4e805e253e1542a63b70fc3c3b677b99ac1ac6e`, PR #3285) failed `make check-pr-agents-line` with:

```
[check-pr-hygiene] PR body: the `BASE:` line names 945fcb4f3c9b, but the `AGENTS:` line cites 945fcb4f3 — the base recorded must be the same origin/main commit the rulebook was measured at (issue #845)
```

Both logged values are prefixes of one commit:

```
git rev-parse 945fcb4f3^{commit}                                   -> 945fcb4f3c9b45089c38fbe6680b5990dde063f3
git rev-parse 945fcb4f3c9b45089c38fbe6680b5990dde063f3^{commit}  -> 945fcb4f3c9b45089c38fbe6680b5990dde063f3
```

`scripts/check_pr_hygiene.py:595` compared `mb.group(1) != sha` — literal spellings. A body that records the correct origin/main commit in two different prefix lengths was therefore refused. PR #3285's live body has since been re-stamped with the full sha on both lines, so that one run is stale; the class is not, because any bot PR body with a short `AGENTS:` sha and a full `BASE:` sha reproduces the same error.

## The fix

`agents_line_findings` resolves the `BASE:` sha through the same `git rev-parse --verify --quiet <sha>^{commit}` read already used for the `AGENTS:` sha, then compares the two resolved commit ids. A `BASE:` that does not resolve is its own refusal; a `BASE:` resolving to a different commit keeps the original `#845` message. `make check-pr-agents-line`, the `workflow_run` wiring and `bot_preflight.py`'s emitter are all unchanged — the canonical emitter still writes the identical full sha on both lines (`bot_preflight.py:158`, `:169`).

## Guard proof

With the script change reverted and the two new tests kept:

```
uv run --with pytest -- python -m pytest --noconftest tests/test_pr_hygiene_agents_line.py -q
  1 failed, 10 passed
  FAILED ...::test_a_base_recorded_as_a_shorter_prefix_of_the_same_commit_passes
```

With the fix restored: `11 passed`. The exact logged body shape (`AGENTS:` short prefix + `BASE:` full sha) now exits 0 through the real CLI, as does PR #3285's current body; a `BASE:` naming a different commit still exits non-zero. Gates `lint`, `check-pr-hygiene`, `check-docs`, `check-wiring`, `openspec-tasks-check` all rc=0 at the fixing head. No gate weakened, no merge, no arm, no push to `main`.

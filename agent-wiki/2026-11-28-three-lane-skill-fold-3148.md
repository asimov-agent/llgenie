# Fold three live-ahead skill files into the tree (#3148)

Board task `t_7e771c38` / issue #3148. At freshly fetched `origin/main=0e62f7c4c3537b0a30f0d4d3f19bcf642bf1dade`, `check_agent_profiles.py check` was rc=1. This PR copies the three live-only rulebook changes into their owning lanes under `agents/` and proves byte identity; no script, test or workflow is touched.

## Direction proved per hunk

Before copying, `diff -u <(git show HEAD:agents/<path>) <live>/<path>` showed **0 removed lines** for both SKILL.md files, with additions only:

- engine-improver: 5 added lines — machine-readable claim release via `bot_claims.done_comment(..., 'cancelled')` / `bot-done:`; a prose "stale/released" comment does not clear `bot_claims.occupied()`.
- pr-rebase: 6 added lines (the issue recorded 4 at measurement time; two more landed later this window) — "Claim-release and body-stamp lessons (2026-11-28)": only `bot-done:` releases a claim, `AGENTS:`/`BASE:` need the same sha plus the exact `(== origin/main at open)` annotation, and a rebase makes `check-pr-acceptance` proof-head reds expected.
- tester: no tree counterpart at all — the whole `escalation-relay-and-acceptance-gate.md` reference is live-only.

## Byte identity

Re-copied live → tree immediately before commit; `cmp` compared each tree file against its live source (paths rendered with `$HOME`, per #2145):

```
cmp agents/llgenie-engine-improver/skills/llgenie-engine-improver/SKILL.md \
    "$HOME/.hermes/profiles/llgenie-engine-improver/skills/llgenie-engine-improver/SKILL.md"   rc=0  (60937 b, f29ed70725aa)
cmp agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/SKILL.md \
    "$HOME/.hermes/profiles/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/SKILL.md"       rc=0  (87595 b, bae990ed1b0b)
cmp agents/llgenie-tester/skills/llgenie-pr-testing/references/escalation-relay-and-acceptance-gate.md \
    "$HOME/.hermes/profiles/llgenie-tester/skills/llgenie-pr-testing/references/escalation-relay-and-acceptance-gate.md" rc=0 (3661 b, 76aecad2ad02)
```

Profile gates at the same tree:

```
HERMES_PROFILES_HOME="$HOME/.hermes/profiles" python3 scripts/check_agent_profiles.py check
  rc=0 · 13 profile(s), 1406 live/tree pair(s), 0 live-only finding(s)
make -s sync-agent-profile PROFILE=llgenie-engine-improver CHECK=1     rc=0  (54 files)
make -s sync-agent-profile PROFILE=llgenie-pr-merge-conflict CHECK=1   rc=0  (42 files)
make -s sync-agent-profile PROFILE=llgenie-tester CHECK=1              rc=0  (20 files)
```

## Not covered

- No scripts, tests or workflows changed; no gate weakened; no self-tick, approval, arm or hand-merge. The owner force-dispatch for #3148 was correctly capped at 4/3, so this vehicle came from the host board task channel, not a second in-repo dispatch.

# Engine HOST skill arm rule matches SOUL.md (#3484, #3486)

## Change

At canonical `origin/main = d0d2cc7ea7efa14e92641ceed5b1e7b745120737` the engine lane's
`agents/llgenie-engine-improver/SOUL.md:11-14,94` said to arm auto-merge on completion of an own PR
and to read `autoMergeRequest` back, while `.hermes/skills/llgenie-engine-improver/SKILL.md:384`
(and its versioned profile copy) said "never arm auto-merge" and held merge AND arm for the owner.
Both byte-level gates were green: the two copies agreed with each other and with the live profile.
This change makes the HOST skill, the versioned `agents/` skill, its `non-negotiables.md` reference
and the live profile skill state the SOUL rule: arm an OWN finished PR with
`gh pr merge <n> --squash --auto`, read `autoMergeRequest` back (exit code is not the fact), never
hand-merge, never arm a peer's PR. SOUL.md is unchanged and remains the authority.

## Gate rather than prose

`scripts/check_agent_skills.py` now applies `arm_rule_findings()` to the engine HOST skill, and
`tests/test_agent_skills.py` asserts the corrected text plus a negative control. Restoring the old
clause produces `skill-arm-rule: ... restored clause 'never arm auto-merge' ...` and reds both
`make check-agent-skills` and the targeted pytest; the corrected tree is green on both. This is a
semantic assertion over the existing gate/test surface, not a new scanner.

## Verification

- `make check-agent-skills`: rc=0 (`OK: 11 agent leg(s) ... 15 skill(s)`).
- Targeted `python -m pytest tests/test_agent_skills.py -q`: 32 passed, rc=0.
- Negative control with the abolished clause restored: `2 failed, 30 passed` (pytest rc=1) and
  `[check-agent-skills] FAIL skill-arm-rule` (make rc=2); corrected text restored to green.
- `make sync-agent-profile PROFILE=llgenie-engine-improver CHECK=1`: rc=0, 54 files byte-identical.

## Related

Cross-reference #1076, whose SOUL half already landed; #1076 stays open. This finding came from the
engine lane's own-domain audit and is implemented by that lane's own PR, not handed to another lane.

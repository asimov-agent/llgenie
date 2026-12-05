# 2026-12-05 — SOUL-over-skill authority written into the agents contract (issue #3488)

Verified against the OpenSpec change `soul-skill-authority` (validated rc=0).

**What was verified.** `agents/README.md` now states the precedence: within a lane's
tree `SOUL.md` is authoritative for lane rules, skills must not contradict it, and a
rule change updates every versioned restatement in the lane in the same issue + PR.
`docs/BOT-FLEET.md`'s layer table mirrors the clause and names the verification
boundary — byte gates prove parity, not internal consistency. Both docs cross-reference
the observed instances as full URLs (issues 3484 and 3454). The pre-existing
"tree is the source; the live profile is a copy" sentence is byte-identical.

**Key decision.** No behavioural SOUL/SKILL text changes here; the instance fixes stay
with their owners (3484, 3454) — this vehicle writes only the layout-level rule PR #3489
never landed (it closed unmerged).

**Status.** PR open from `feat/soul-skill-authority`; merge left to CI/humans.

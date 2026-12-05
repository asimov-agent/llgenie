# 2026-12-05 — engine skills must keep the launch flags they document (issue #242)

Verified against the OpenSpec change `engine-skill-flag-coverage` (validated rc=0).

**What was verified.** A census over the 18 engine skills: every `--flag` quoted in a
`## Hardware parameters` or `## Fork-only` section (22 flags) was looked up in the engine's
`containers/engines/params/<engine>.json`. Exactly one — freetoken's `--moe-strategy` — is
emitted; the other 21 were documented and never emitted, across freetoken (3),
llama.cpp-laurentzuijdwijk (5), llama.cpp-prism (1), mlx (2), strata (6) and tensorfold (4).
`make check-engine-params` (`scripts/engine_skills.py params --check`) only detects params that
drift from the skills, never a flag the skill promises and the params never produce — the gap
issue #242 names.

**Key decision.** Two states are honest: the flag appears in the generated launch, or the bullet
that documents it (or its section heading) declares it `(operator-only)`. The gate reads the
declaration at the bullet level, so a bullet and its indented continuation count as one claim.
Six skills were annotated with that declaration, each pointing at the issue that would turn the
flag into a derived parameter (e.g. Strata's tier flags → #245). Flags outside the two section
kinds are not claimed, keeping upstream examples and manual command lines out of the contract.

**Status.** `make -s check-engine-skill-flags` rc=0 (22 documented flags, 0 missing);
`pytest tests/test_check_engine_skill_flags.py -q` rc=0, 8 passed, including a non-vacuity test
that strips a real declaration from a copy and re-opens the drift. PR open from
`feat/skill-flag-coverage`; merge left to CI/humans.

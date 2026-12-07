## Why

The weekly engine-bump lane aborts an engine bump because the engine's `SKILL.md` frontmatter is missing a
key the lane itself is responsible for maintaining. Measured on run 47909468085 (`main` `28254c2a74f9`):
`make engine-bump ENGINE=dflash2` printed `[engine-bump] SKILL.md: no frontmatter key 'version'` and exited
1 at `mk/engines.mk:459`, so the lane concluded `failure` while the surogate, llama.cpp and strata bumps in
the same wave each derived and applied their pins. Issue #6501.

Every bump PR stamps its acceptance criteria with the shared lane run id as its proof
(`(proven: make engine-bump ENGINE=<id> rc=0 run=<lane run>)`), and `check-pr-acceptance-body` reads that
run's LIVE conclusion. One thin skill therefore reddens every PR the wave opened: #6496, #6497 and #6499
are all held by `scope/check-pr-acceptance-body` for a job belonging to a different engine.

## What Changes

- `scripts/engine_bump.py`'s `_edit_frontmatter` **MUST** insert a frontmatter key it is asked to set when
  the key is absent, instead of exiting. The keys the bump owns are `pinned`, `verified`, `ref` and
  `version`.
- A created key is inserted immediately after the key it describes (`version` after `ref`), inside the
  existing frontmatter block; every other byte of the skill file is preserved.
- The bump **MUST** print which frontmatter keys it created, so a growing frontmatter is visible in the
  lane log rather than silent.
- No engine skill is pre-filled by hand: the lane fixes the frontmatter it reads, so the 7 skills
  currently missing `version` (dflash2, edge0, exllamav3-rocm, llama.cpp, llama.cpp-prism,
  mlx-fast-bonsai2, webllm) gain it on their next bump.

## Impact

Affected: `scripts/engine_bump.py` (`_edit_frontmatter`, `pin`), `tests/test_engine_bump.py`, the
engine-bump lane's green/red verdict, and the acceptance proofs of every bump PR. Existing behaviour for
skills that already carry the keys is unchanged.

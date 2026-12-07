# 2026-12-07 — the engine bump writes the frontmatter key it owns (#6501, PR #6502)

## What was verified against the spec

`openspec/changes/engine-bump-frontmatter-ownership/specs/engine-bump/spec.md` requires the bump to set
`pinned`, `verified`, `ref` and `version` in an engine skill, creating an absent owned key instead of
aborting, and to report the key it created. Verified on this tree: `scripts/engine_bump.py::_edit_frontmatter`
inserts `version` after `ref` and returns the created keys, `pin()` prints
`[engine-bump] <id>: created frontmatter key(s): version`, and a dry `pin('dflash2', 'v0.1.1', ...)` on the
real skill produced `ref: v0.1.1`, `version: v0.1.1` with the body byte-identical.
`~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_engine_bump.py -q -k "pin or frontmatter or version or anchor"`
exits 0 with 11 passed.

## Key decision

The lane owns these four keys, so a skill missing one is the lane's job, not a precondition. Only
`OWNED_KEYS` may be conjured: an unknown key still exits loudly, so a typo in a changes dict is caught
rather than silently added to a skill. The created key lands beside its anchor (`version` after `ref`,
`verified` after `pinned`, `ref` after `ref_kind`) so the frontmatter order stays readable, and the report
line makes the growth visible in the lane log.

Measured on `origin/main` `21297f9ad`: 18 engine skills, 12 with `ref_kind: tag`, 7 with no `version` key
(dflash2, edge0, exllamav3-rocm, llama.cpp, llama.cpp-prism, mlx-fast-bonsai2, webllm). Run 47909468085
(`main` `28254c2a74f9`) concluded `failure` on exactly this path, and because each bump PR's acceptance
tick cites that shared lane run as its proof, `check-pr-acceptance-body` held #6496, #6497 and #6499 red
for a job belonging to a different engine.

## Current status

Implemented in `scripts/engine_bump.py`, proven by `tests/test_engine_bump.py`
(`test_a_skill_without_a_version_key_still_bumps`,
`test_a_created_key_lands_beside_the_key_it_describes`, `test_the_bump_reports_the_key_it_created`,
`test_an_existing_key_is_edited_not_duplicated`,
`test_a_key_the_bump_does_not_own_still_fails_loudly`), validated by
`NAME=engine-bump-frontmatter-ownership make -s openspec-validate`, and landed through PR #6502 against issue #6501.

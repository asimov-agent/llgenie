# The strata engine build stamp (issue #6230)

Strata's `setup.py` reuses a compiled engine only when `engine/BUILD.json` sits next to it — its
reuse check reads `ROOT/engine/BUILD.json` (`engine_dir(toolkit)` returns `ROOT/"engine"`). A cell
that compiles the engine and never writes that stamp recompiles Strata on every container start, and
the verify stage's probe returns nothing, which is what run 47591450839 showed.

**What the lane must keep true.** In `skills/engines/strata/SKILL.md`, every variant (cuda, rocm)
has, in the same install list:

1. a compile step that writes the stamp — `eng=setup.ROOT/"engine"; (eng/"BUILD.json").write_text(...)`;
2. a check step immediately after it — `"cd {src} && test -f engine/BUILD.json && test -x engine/strata && cat engine/BUILD.json"`.

**Targets that maintain it.**

| Target | Behaviour |
|---|---|
| `make strata-stamp-report` | Prints the per-variant census (install step count, stamp written, stamp verified, advertised binary); never fails |
| `make check-strata-build-stamp` | Exits 1 on a variant missing the write, missing the check, ordering the check before the compile, stamping a path other than the binary's directory, or a Dockerfile that never runs `engine_runner.py install` |
| `make generate-engine-params ENGINE=strata` | Regenerates `containers/engines/params/strata.json` from the skill after a skill edit |

**Order of operations for a strata edit:** edit the SKILL, run `make generate-engine-params ENGINE=strata`,
then `make check-strata-build-stamp` and `make check-engine-params` locally. The image itself is built
by the CI engine lanes (owner directive, 2026-11-11), so the gate is the hermetic proof that the cell
the lanes build carries its stamp.

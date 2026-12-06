# 2026-12-06 — a strata cell that never stamped its engine now fails the build (issue #6230)

## What was done
- `skills/engines/strata/SKILL.md`: both variants (cuda and rocm) end their install list with
  `"cd {src} && test -f engine/BUILD.json && test -x engine/strata && cat engine/BUILD.json"`. The
  compile step in the same variant writes `engine/BUILD.json` (`eng=setup.ROOT/"engine";
  (eng/"BUILD.json").write_text(...)`), so the check runs immediately after the write, in the cell
  that produced it.
- `make generate-engine-params ENGINE=strata` regenerated `containers/engines/params/strata.json`:
  each variant now has 5 install steps, the last being the stamp check.
- `scripts/strata_build_stamp.py` is the only reader of the contract. It reports and checks, per
  strata variant: the stamp is written, the stamp is verified, the verification comes after the
  compile that writes it, the stamp directory matches the directory of the binary the skill
  advertises (`binary: "{src}/engine/strata"`), and the variant's Dockerfile runs
  `engine_runner.py install` so those steps actually execute in the build.
- Targets `strata-stamp-report` (prints, exits 0) and `check-strata-build-stamp` (exits 1 on a
  finding) in `mk/gates.mk`; `make check-strata-build-stamp` joins `scripts/ci_unit.py` directly
  after `make check-fleet-sop`, moving the roster 63 -> 65 in `tests/test_ci_unit_stage.py`; both
  targets are classified DEFERRED in `scripts/issue_bot_gates.py`; the module sits in the
  "Structural gates" layer of `scripts/package-layers.json`.
- `docs/BOTS.md` carries the lane section and the generated target table; the engine-improver skill
  points at `references/strata-engine-build-stamp.md`.

## Verified
- `make check-strata-build-stamp` rc=0 at this tree: "OK: every strata variant writes
  engine/BUILD.json and verifies it in the cell that compiles the engine (issue #6230)".
- `make strata-stamp-report` rc=0: cuda and rocm each report 5 install steps,
  `stamp written=True, stamp verified=True`.
- `pytest tests/test_strata_build_stamp.py` — 7 tests: a stamping-and-verifying variant passes; a
  variant without the check, a check ordered before the compile, a stamp path other than the
  advertised binary's directory, and a Dockerfile that never runs the install are each findings; the
  report never fails; the committed params pass the gate.
- `pytest tests/test_ci_unit_stage.py tests/test_issue_bot_gates.py` — green with the two new roster
  entries.

## Decisions
- The gate is hermetic (it reads the committed params and Dockerfiles), so it runs in the unit
  battery on every PR; the image itself is still built by the engine lanes, per the 2026-11-11
  owner directive that engine image builds belong to CI.
- The stamp check is a build-time assertion rather than a runtime one: an unstamped cell recompiles
  Strata on every start, which is the cost the portable build exists to avoid.

# Change: fail when an engine skill documents a launch flag the params never emit

## Why

`skills/engines/<id>/SKILL.md` is llgenie's declared single source of truth for how an engine is
launched, and `make check-engine-params` only fails when the committed params are STALE relative to
the skill's front matter. Nothing compares the *prose* a reviewer reads with the launch the
generator actually renders, so a documented flag can be dropped silently. Measured on `main`
(68d666dd0): six engine skills document 22 `--flag`s in their `## Hardware parameters` /
`## Fork-only …` sections, and 21 of them appear nowhere in `containers/engines/params/*.json` —
Strata's `--resident-budget-gib`/`--mmap-experts`/`--low-ram`/`--vram-reserve-mib`/`--kv-resident`
included, which is exactly how a 16 GB card lands at the engine's ~65k default (issue #245).

## What Changes

- `scripts/check_engine_skill_flags.py` reads every engine skill and, for each flag documented in a
  hardware/flag section, requires it to be either emitted by the generated params of at least one
  backend variant or annotated `(operator-only)` on the line that documents it.
- `make check-engine-skill-flags` (CI, deferred class in `scripts/issue_bot_gates.py`) exits 1 with
  one finding per drifted flag; `make engine-skill-flag-report` prints the census and exits 0.
- The Strata skill marks its tier flags operator-only and names the issue that turns them into
  derived parameters; the other five skills get the same annotation where the flag is genuinely a
  manual tuning knob rather than a derived one.

## Not covered

- Deriving the Strata tier/context values from the host's VRAM/RAM and emitting them into the
  launch — that is issue #245 (https://github.com/asimov-agent/llgenie/issues/245), filed as its
  own work item.

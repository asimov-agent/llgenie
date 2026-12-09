"""The `ci-unit` gate sequence lives in scripts/ci_unit.py now (issue #2675, #800 criterion 5).

The 51 `$(MAKE)` lines of the `ci-unit` recipe (mk/ci.mk at origin/main@dcfb96b7df) moved into
the entry point as `MAKE_SEQUENCE`; the target recipe became the thin wrapper
`@python3 scripts/ci_unit.py`. This file keeps the move honest:

- the target still exists and its recipe is exactly the wrapper (no stray `$(MAKE)` left);
- `MAKE_SEQUENCE` is byte-for-byte and in-order the base recipe's 51 commands
  (`tests/fixtures/ci-unit-sequence-base.txt`, captured from dcfb96b7df) plus the documented
  additions since that capture — `make check-ci-discipline` (issue #2701), inserted
  after `make check-wiring`, `make check-gh-json-fields` (issue #515), inserted after
  `make check-ci-discipline`, `make check-engine-docs` (issue #3444), inserted after
  `make check-engine-capabilities`, `make check-agent-access` (issue #2923), inserted after
  `make check-issue-bodies`, `make check-base-pins` (issue #4984) inserted after
  `make check-engine-params` (with `make check-engine-skill-flags`, issue #242, ahead of it),
  and `make check-conflict-markers` (issue #5040) inserted after
  `make check-file-hygiene`;
- `run` fail-fasts at the first failing sub-target and returns that sub-target's exit code;
- `--dry-run` prints all planned commands and executes nothing;
- the sub-makes run through the make binary make itself sets (`MAKE` env, fallback `make`),
  i.e. the `$(MAKE)` semantics that carry `MAKEFLAGS` into the sub-targets.

Only the subprocess seam is stubbed, to capture the argv make would receive; no gate logic
is mocked.
"""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader, #2458)
from scripts import ci_unit

BASE_FIXTURE = REPO / "tests" / "fixtures" / "ci-unit-sequence-base.txt"


def _recipe() -> str:
    mk = makefiles_text(REPO)
    m = re.search(r"^ci-unit:[^\n]*\n((?:[ \t].*\n)*)", mk, re.M)
    assert m, "ci-unit target not found in the flattened Makefile"
    return m.group(1)


def test_the_ci_unit_recipe_is_the_thin_wrapper_of_the_entry_point():
    # Given the flattened Makefile at this head
    # When the ci-unit recipe is read
    tab_lines = [l for l in _recipe().splitlines() if l.startswith("\t")]
    # Then it is one line, the entry-point call, with no leftover $(MAKE) sequence
    assert len(tab_lines) == 1, tab_lines
    assert tab_lines[0].strip() == "@python3 scripts/ci_unit.py"
    assert "$(MAKE)" not in _recipe()


def test_the_sequence_is_the_base_recipes_51_commands_byte_for_byte():
    # Given the base capture of the 51 `$(MAKE)` recipe lines (origin/main@dcfb96b7df)
    base = [l for l in BASE_FIXTURE.read_text().splitlines() if l.strip()]
    # When the entry point's sequence is compared to it
    # Then same commands, same order, plus the documented additions since the capture:
    # `make check-ci-discipline` (issue #2701), inserted directly after `make check-wiring`,
    # `make check-gh-json-fields` (issue #515), inserted directly after
    # `make check-ci-discipline`, `make check-engine-docs` (issue #3444), inserted
    # directly after `make check-engine-capabilities`, and `make check-agent-access`
    # (issue #2923), inserted directly after `make check-issue-bodies`, and
    # `make check-conflict-markers` (issue #5040), inserted directly after
    # `make check-file-hygiene`, and `make check-engine-skill-flags` (issue #242), inserted
    # directly after `make check-engine-params` and ahead of `make check-base-pins`; and
    # `make check-context-policy` (issue #244), inserted directly after
    # directly after `make check-engine-skill-gap`; `make fleet-sop-report` +
    # `make check-fleet-sop` (issue #6212), inserted directly after
    # `make check-architecture-census`; and `make check-wiki-index` (issue #6194),
    # inserted directly after `make check-docs`; and `make fleet-map-report` +
    # `make check-fleet-map` (issue #6213), inserted directly after
    # `make check-fleet-sop`; and `make check-wiki-entities` +
    # `make check-fleet-entity-pages` (issue #6215), inserted directly after
    # `make check-fleet-map`; and `make check-pr-proofs` (issue #6556), `make lane-scope-report`,
    # `make check-lane-scope` (issue #6563), inserted directly
    # after `make check-fleet-docs-freshness`.
    # `make check-fleet-sop`; and `make check-wiki-graph` (issue #6186), inserted directly
    # after `make check-wiki-schema`.
    assert base[0] == "make test-unit" and len(base) == 51
    expected = list(base)
    expected.insert(expected.index("make check-strata-models") + 1, "make strata-stamp-report")  # added by this lane
    expected.insert(expected.index("make strata-stamp-report") + 1, "make check-strata-build-stamp")  # added by this lane
    expected.insert(expected.index("make check-engine-skill-gap") + 1, "make check-context-policy")  # added by this lane
    expected.insert(expected.index("make check-engine-params") + 1, "make check-engine-skill-flags")  # added by this lane
    expected.insert(expected.index("make check-engine-skill-flags") + 1, "make check-base-pins")  # added by this lane
    expected.insert(expected.index("make check-base-pins") + 1, "make check-engine-distro-refresh")  # added by this lane
    expected.insert(expected.index("make check-engine-capabilities") + 1, "make check-engine-docs")  # added by this lane
    expected.insert(expected.index("make check-engine-docs") + 1, "make engine-headroom-report")  # added by this lane
    expected.insert(expected.index("make engine-headroom-report") + 1, "make check-engine-headroom")  # added by this lane
    expected.insert(expected.index("make check-wiring") + 1, "make check-ci-discipline")  # added by this lane
    expected.insert(expected.index("make check-ci-discipline") + 1, "make check-gh-json-fields")  # added by this lane
    expected.insert(expected.index("make check-docs") + 1, "make check-wiki-schema")  # added by this lane
    expected.insert(expected.index("make check-wiki-schema") + 1, "make check-wiki-graph")  # added by this lane
    expected.insert(expected.index("make check-wiki-graph") + 1, "make check-wiki-index")  # added by this lane
    expected.insert(expected.index("make check-file-hygiene") + 1, "make check-conflict-markers")  # added by this lane
    expected.insert(expected.index("make check-architecture-census") + 1, "make fleet-sop-report")  # added by this lane
    expected.insert(expected.index("make fleet-sop-report") + 1, "make check-fleet-sop")  # added by this lane
    expected.insert(expected.index("make check-fleet-sop") + 1, "make fleet-map-report")  # added by this lane
    expected.insert(expected.index("make fleet-map-report") + 1, "make check-fleet-map")  # added by this lane
    expected.insert(expected.index("make check-fleet-map") + 1, "make check-wiki-entities")  # added by this lane
    expected.insert(expected.index("make check-wiki-entities") + 1, "make check-fleet-entity-pages")  # added by this lane
    expected.insert(expected.index("make check-fleet-entity-pages") + 1, "make fleet-docs-freshness-report")  # added by this lane
    expected.insert(expected.index("make fleet-docs-freshness-report") + 1, "make check-fleet-docs-freshness")  # added by this lane
    expected.insert(expected.index("make check-issue-bodies") + 1, "make check-agent-access")  # added by this lane
    expected.insert(expected.index("make check-agent-model") + 1, "make portal-tags-report")  # added by this lane
    expected.insert(expected.index("make portal-tags-report") + 1, "make check-portal-tags")  # added by this lane
    expected.insert(expected.index("make check-fleet-docs-freshness") + 1, "make lane-scope-report")  # issue #6563 the lane-scope-report step
    expected.insert(expected.index("make lane-scope-report") + 1, "make check-lane-scope")  # issue #6563 the check-lane-scope step
    expected.insert(expected.index("make check-agent-profiles-ratchet") + 1, "make agents-budget-report")  # added by this lane
    expected.insert(expected.index("make agents-budget-report") + 1, "make check-agents-budget")  # added by this lane
    expected.insert(expected.index("make check-wiring") + 1, "make check-ci-discipline")
    expected.insert(expected.index("make check-docs") + 1, "make check-wiki-index")  # issue #6194 wiki index freshness
    expected.insert(expected.index("make check-ci-discipline") + 1, "make check-gh-json-fields")  # issue #515 gh --json field guard
    expected.insert(expected.index("make check-engine-capabilities") + 1, "make check-engine-docs")  # issue #3444 docs coverage
    expected.insert(expected.index("make check-engine-docs") + 1, "make engine-headroom-report")  # issue #6341 the derived cell disk floor
    expected.insert(expected.index("make engine-headroom-report") + 1, "make check-engine-headroom")  # issue #6341 a cell with no base image
    expected.insert(expected.index("make check-issue-bodies") + 1, "make check-agent-access")
    expected.insert(expected.index("make check-engine-params") + 1, "make check-engine-skill-flags")  # issue #242 documented launch flags
    expected.insert(expected.index("make check-engine-skill-flags") + 1, "make check-base-pins")  # issue #4984 base pins
    expected.insert(expected.index("make check-base-pins") + 1, "make check-engine-distro-refresh")  # issue #4984 an inherited base must refresh its distro
    expected.insert(expected.index("make check-file-hygiene") + 1, "make check-conflict-markers")  # issue #5040 stray conflict markers
    expected.insert(expected.index("make check-engine-skill-gap") + 1, "make check-context-policy")  # issue #244 context policy
    expected.insert(expected.index("make check-docs") + 1, "make check-wiki-schema")  # issue #6193 the agent-wiki page contract
    expected.insert(expected.index("make check-architecture-census") + 1, "make fleet-sop-report")  # issue #6212 fleet SOP census
    expected.insert(expected.index("make fleet-sop-report") + 1, "make check-fleet-sop")  # issue #6212 fleet SOP gate
    expected.insert(expected.index("make check-fleet-sop") + 1, "make fleet-map-report")  # issue #6213 derived fleet map
    expected.insert(expected.index("make fleet-map-report") + 1, "make check-fleet-map")  # issue #6213 fleet map gate
    expected.insert(expected.index("make check-agent-model") + 1, "make portal-tags-report")  # issue #6240 the identity tag census
    expected.insert(expected.index("make portal-tags-report") + 1, "make check-portal-tags")  # issue #6240 the Portal accepts the shape
    expected.insert(expected.index("make check-agent-profiles-ratchet") + 1, "make agents-budget-report")  # issue #6205 the corpus census
    expected.insert(expected.index("make agents-budget-report") + 1, "make check-agents-budget")  # issue #6205 the instruction-corpus budget
    expected.insert(expected.index("make check-wiki-schema") + 1, "make check-wiki-graph")  # issue #6186 the wiki graph artifact
    expected.insert(expected.index("make check-strata-models") + 1, "make strata-stamp-report")  # issue #6230 the strata build-stamp census
    expected.insert(expected.index("make check-fleet-map") + 1, "make fleet-docs-freshness-report")  # issue #6217 the fleet-doc census
    expected.insert(expected.index("make strata-stamp-report") + 1, "make check-strata-build-stamp")  # issue #6230 the build-stamp gate
    expected.insert(expected.index("make fleet-docs-freshness-report") + 1, "make check-fleet-docs-freshness")  # issue #6217 the fleet-doc freshness gate
    expected.insert(expected.index("make check-fleet-docs-freshness") + 1, "make check-pr-proofs")  # issue 6556 the check-pr-proofs step
    expected.insert(expected.index("make check-fleet-map") + 1, "make check-wiki-entities")  # issue #6215 entity layer
    expected.insert(expected.index("make check-wiki-entities") + 1, "make check-fleet-entity-pages")  # issue #6215 roster pointer
    assert list(ci_unit.MAKE_SEQUENCE) == expected


def test_sequence_targets_are_the_gate_roster_the_consumers_read():
    # When the target names are derived from the sequence
    targets = ci_unit.sequence_targets()
    # Then they are the 51 base gates in execution order plus the #2701, #515, #2923, #3444,
    # #5040, #4984, #242, #244, #6193, #6212, #6194, #6205, #6213, #6240 and #6215 additions,
    # gate-classification-usable
    # #5040, #4984, #242, #244, #6193, #6212, #6194, #6205, #6213, #6240, #6186 and #6217
    # additions, plus the #6230 strata build-stamp pair, gate-classification-usable
    assert len(targets) == 82
    assert targets[0] == "test-unit"
    for gate in ("check-wiring", "check-ci-discipline", "check-gh-json-fields",
                 "check-engine-capabilities", "check-engine-docs", "check-docs",
                 "check-wiki-schema", "check-wiki-index", "check-wiki-graph",
                 "fleet-sop-report", "check-fleet-sop",
                 "fleet-map-report", "check-fleet-map",
                 "fleet-docs-freshness-report", "check-fleet-docs-freshness",
                 "agents-budget-report", "check-agents-budget",
                 "check-wiki-entities", "check-fleet-entity-pages",
                 "strata-stamp-report", "check-strata-build-stamp",
                 "issue-bot-gates", "issue-bot-gates-check", "check-agent-access",
                 "check-engine-skill-flags", "engine-headroom-report", "check-engine-headroom"):
        assert gate in targets


def test_run_stops_at_the_first_failing_gate_and_returns_its_code(monkeypatch):
    # Given a make seam where check-wiring fails with rc 7
    calls: list[list[str]] = []

    def fake_run(argv, **kw):
        calls.append(list(argv))
        rc = 7 if "check-wiring" in argv else 0
        return type("Proc", (), {"returncode": rc})()

    monkeypatch.setattr(ci_unit.subprocess, "run", fake_run)
    # When the sequence runs
    rc = ci_unit.run(make_bin="make", cwd=str(REPO))
    # Then the entry point stops there and returns the failing step's own exit code
    assert rc == 7
    names = [argv[1] for argv in calls]
    assert names[-1] == "check-wiring"  # every later gate was never started


def test_dry_run_prints_all_planned_commands_and_executes_nothing(monkeypatch, capsys):
    # Given the sequence
    def no_execution(*a, **k):
        raise AssertionError("dry run must not execute anything")

    monkeypatch.setattr(ci_unit.subprocess, "run", no_execution)
    # When --dry-run is requested
    rc = ci_unit.main(["--dry-run"])
    out = capsys.readouterr().out.splitlines()
    # Then all 79 planned commands (51 base + the #2701, #515, #2923, #3444, #5040, #4984,
    # #242, #244, #6193, #6212, #6194, #6205, #6213, #6240, #6215, #6186, #6217, #6556, #6563,
    # the #4984 distro-refresh gate and the #6230 strata build-stamp pair) are printed,
    # none executed
    assert rc == 0
    assert len(out) == 82
    # And the distro-refresh check sits directly after the base pins it supplements
    assert out.index("make check-engine-distro-refresh") == out.index("make check-base-pins") + 1
    assert out[0].endswith("test-unit")


def test_the_sub_makes_run_through_the_make_binary_make_sets(monkeypatch):
    # Given MAKE points at another make binary (the $(MAKE) semantics the entry point keeps)
    monkeypatch.setenv("MAKE", "gmake")
    # Then every planned command starts with it
    assert all(argv[0] == "gmake" for argv in ci_unit.planned_commands())
    # And with MAKE unset it falls back to plain make
    monkeypatch.delenv("MAKE", raising=False)
    assert ci_unit.planned_commands()[0][0] == "make"

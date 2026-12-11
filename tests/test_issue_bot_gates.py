"""The issue-bot re-checks the FAST gates before it pushes (issue #475).

The run that implemented #407 opened six PRs (#443-#448) that were functionally green and red only
on bookkeeping: an unticked `- [ ]` in `tasks.md`, a stale README target list, a wiring count. Each
was detectable on the host in seconds, each cost CI a round trip and up to an hour of the hourly
`fix-bot`. `make issue-bot-gates` closes that gap, and this file is what keeps it wired:

- the six gates are the ones the issue names, in its order;
- the real tree passes the static check (`scripts/issue_bot_gates.py check`);
- the target really runs the script (a target that stopped naming it is a green no-op);
- the issue-bot's step sits BETWEEN `Detect what the implementation changed` and
  `Commit + push the feature branch`, conditioned on a changed tree;
- a `ci-unit` gate nobody classified is a finding (the lock on "a new fast gate cannot be
  silently skipped"), and so is a stale `DEFERRED` entry;
- `run` stops at the FIRST failing gate, names it, and never starts the next one.

Every scratch tree is a real directory with a real Makefile and a real workflow, and `run` is
exercised through real `make` - no mock stands in for the product.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]

from scripts import issue_bot_gates
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader, issue #2458)

#: What the issues name, in that order: an independent pin on the list. #475 fixed the original six;
#: issue #2484 adds `check-file-hygiene` because its acceptance requires the gate to run in `make
#: lane-preflight`, and lane-preflight IS `FAST_GATES` (the one imported list).
SPEC_GATES = (
    "lint",
    "check-workflows",
    "check-wiring",
    "check-docs",
    "check-file-hygiene",
    "check-pr-hygiene",
    "openspec-tasks-check",
)
WF = REPO / ".github" / "workflows" / "issue-bot.yml"


def _real_tree(tmp_path: Path, workflow: str | None = None) -> Path:
    """A copy of the real Makefile (optionally edited) and workflow, as a scratch checkout.

    (issue #2675) `scripts/ci_unit.py` travels with it: ci-unit is a thin wrapper now, so the
    gates the fixture tests add/remove ride the entry point's `MAKE_SEQUENCE`, not the recipe."""
    root = tmp_path / "tree"
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / "Makefile").write_text(makefiles_text(REPO))
    (root / "scripts").mkdir()
    (root / "scripts" / "ci_unit.py").write_text((REPO / "scripts/ci_unit.py").read_text())
    (root / ".github" / "workflows" / "issue-bot.yml").write_text(
        workflow if workflow is not None else WF.read_text())
    return root


def test_the_fast_gates_are_exactly_the_ones_the_issues_name():
    """The acceptance criterion is a fixed list, in order; widening it is a named issue."""
    # Given the guard module
    # When  its fast gates are read
    # Then  they are exactly the gates the issues name, in the order they name them
    assert issue_bot_gates.FAST_GATES == SPEC_GATES


def test_the_real_tree_is_wired():
    """The real checkout: every fast gate is a phony target a ci-* job runs, and the bot runs it."""
    # Given the real checkout
    # When  the static check runs
    # Then  it reports no finding
    assert issue_bot_gates.check(REPO) == []


def test_the_stamp_verb_is_classified_deferred_with_a_reason():
    """`make fleet-docs-stamp` enters `ci-unit` with this lane (issue #6362). An unclassified
    `ci-unit` gate is exactly the #475 finding the real-tree check reports, so the roster must name
    it and say why the bot does not re-run it before its own push.
    # Given the roster the bot classifies against
    # When  `fleet-docs-stamp` is looked up
    # Then  it is DEFERRED, not missing, and its reason carries a number
    """
    assert "fleet-docs-stamp" in issue_bot_gates.DEFERRED
    reason = issue_bot_gates.DEFERRED["fleet-docs-stamp"].strip()
    assert reason, "fleet-docs-stamp is deferred with no reason — say why the bot skips it"
    assert "#" in reason, reason
    assert "fleet-docs-stamp" not in issue_bot_gates.FAST_GATES


def test_check_agent_profiles_is_classified_deferred_with_a_reason():
    """`check-agent-profiles` reached ci-unit with no FAST/DEFERRED entry was #885's fifth finding, and reds
    every PR carrying the tree (the branch that added it to ci-unit failed its own gate). It is deferred in
    the style of its siblings — a static read, not in #475's fixed FAST list. An entry that is deleted or
    that rots to an empty reason is a regression this pin catches (the empty-reason form is a separate
    defect the guard names: a `DEFERRED` key with no text passes the real-tree check but is silt).
    """
    assert "check-agent-profiles" in issue_bot_gates.DEFERRED
    reason = issue_bot_gates.DEFERRED["check-agent-profiles"].strip()
    assert reason, "check-agent-profiles is deferred with no reason — say why it is not re-checked"
    assert "not in #475's list" in reason or "follow-up" in reason, reason


def test_the_issue_bot_runs_the_gate_between_detection_and_push():
    """Position is the whole contract: after the tree is known to have changed, before it is pushed."""
    # Given the real issue-bot workflow
    wf = yaml.safe_load(WF.read_text())

    # When  its implement job's steps are read in order
    steps = wf["jobs"]["implement"]["steps"]
    names = [s.get("name", "") for s in steps]
    gate = [i for i, s in enumerate(steps) if "make issue-bot-gates" in str(s.get("run") or "")]

    # Then  the gate is one step, BETWEEN the change detection and the push, gated on a change
    assert len(gate) == 1, f"expected one `make issue-bot-gates` step, found {len(gate)}"
    detect = names.index("Detect what the implementation changed")
    push = names.index("Commit + push the feature branch")
    assert detect < gate[0] < push
    assert "changed == 'true'" in str(steps[gate[0]].get("if") or "")


def test_the_target_runs_the_gate_script():
    """A target that stopped naming the script would report success having checked nothing."""
    # Given the real Makefile
    text = makefiles_text(REPO)

    # When  make is asked what the target would do (a dry run, nothing executes)
    out = subprocess.run(["make", "-n", "issue-bot-gates"], cwd=REPO, capture_output=True, text=True)

    # Then  it is declared .PHONY and its recipe is the script
    assert "issue-bot-gates" in issue_bot_gates._phony(text)
    assert out.returncode == 0, out.stderr
    assert "scripts/issue_bot_gates.py run" in out.stdout


def test_a_runner_ci_unit_stopped_calling_is_a_finding(tmp_path):
    """The runner and its own check must be reached from `ci-unit`, or they are dead code."""
    # Given checkouts whose ci-unit no longer calls one of the guard's own targets
    for target in ("issue-bot-gates", "issue-bot-gates-check"):
        # (issue #2675) ci-unit's calls ride scripts/ci_unit.py's MAKE_SEQUENCE
        text = (REPO / "scripts/ci_unit.py").read_text().replace(f'    "make {target}",\n', "", 1)
        root = _real_tree(tmp_path / target)
        (root / "scripts/ci_unit.py").write_text(text)

        # When  the static check runs
        errors = issue_bot_gates.check(root)

        # Then  it names the target `ci-unit` dropped
        assert any(f"`make {target}`" in e and "ci-unit" in e for e in errors), (target, errors)


def test_a_new_ci_unit_gate_nobody_classified_reds_the_check(tmp_path):
    """The requested lock: adding a gate to ci-unit must force a fast/deferred decision."""
    # Given a checkout whose ci-unit entry point runs one more gate than the guard classifies
    # (issue #2675: ci-unit's gates ride scripts/ci_unit.py's MAKE_SEQUENCE, not the recipe body)
    text = (REPO / "scripts/ci_unit.py").read_text().replace(
        '    "make issue-bot-gates-check",\n',
        '    "make issue-bot-gates-check",\n    "make brand-new-gate",\n', 1)
    root = _real_tree(tmp_path)
    (root / "scripts/ci_unit.py").write_text(text)

    # When  the static check runs
    errors = issue_bot_gates.check(root)

    # Then  it fails, naming the gate and both ways to classify it
    found = [e for e in errors if "brand-new-gate" in e]
    assert found, errors
    assert "FAST_GATES" in found[0] and "DEFERRED" in found[0]


def test_a_stale_deferred_entry_is_named(tmp_path):
    """A classification for a gate ci-unit no longer runs has to be deleted, not left to rot."""
    # Given a checkout whose ci-unit entry point dropped a gate DEFERRED still records
    # (issue #2675: the sequence lives in scripts/ci_unit.py)
    text = (REPO / "scripts/ci_unit.py").read_text().replace(
        '    "make check-strata-models",\n', "", 1)
    root = _real_tree(tmp_path)
    (root / "scripts/ci_unit.py").write_text(text)

    # When  the static check runs
    errors = issue_bot_gates.check(root)

    # Then  the stale entry is named
    assert any("check-strata-models" in e and "stale" in e for e in errors), errors


def test_a_step_moved_after_the_push_reds_the_check(tmp_path):
    """A guard that runs after the push buys nothing: the red branch is already published."""
    # Given a workflow whose gate step follows the push
    wf = """name: scratch
on: [workflow_dispatch]
jobs:
  implement:
    runs-on: ubuntu-latest
    steps:
      - name: Detect what the implementation changed
        if: always() && steps.diff.outputs.changed == 'true'
        run: make issue-bot-changed
      - name: Commit + push the feature branch
        if: always() && steps.diff.outputs.changed == 'true'
        run: git push -u origin "$BRANCH"
      - name: Re-check the fast gates BEFORE the branch is pushed (issue #475)
        if: always() && steps.diff.outputs.changed == 'true'
        run: make issue-bot-gates
"""
    root = _real_tree(tmp_path, wf)

    # When  the static check runs
    errors = issue_bot_gates.check(root)

    # Then  it names the ordering violation
    assert any("AFTER" in e and "Commit + push" in e for e in errors), errors


def test_a_gate_that_never_prepares_the_test_image_reds_the_check(tmp_path):
    """`lint` runs in llgenie/test: a fresh runner has no such tag, so the gate must pull it first."""
    # Given a workflow whose gate step follows the detection and precedes the push, with no
    # `make test-image`/`make test-env` before it
    wf = """name: scratch
on: [workflow_dispatch]
jobs:
  implement:
    runs-on: ubuntu-latest
    steps:
      - name: Detect what the implementation changed
        if: always() && steps.diff.outputs.changed == 'true'
        run: make issue-bot-changed
      - name: Re-check the fast gates BEFORE the branch is pushed (issue #475)
        if: always() && steps.diff.outputs.changed == 'true'
        run: make issue-bot-gates
      - name: Commit + push the feature branch
        if: always() && steps.diff.outputs.changed == 'true'
        run: git push -u origin "$BRANCH"
"""
    root = _real_tree(tmp_path, wf)

    # When  the static check runs
    errors = issue_bot_gates.check(root)

    # Then  it names the missing environment preparation
    assert any("test-image" in e and "test-env" in e for e in errors), errors


def test_run_stops_at_the_first_failing_gate_and_names_it(tmp_path):
    """A red gate must end the run there: the gates after it would report on a change nobody fixed."""
    # Given a scratch Makefile whose second gate fails and whose third writes a marker
    root = tmp_path / "gates"
    root.mkdir()
    (root / "Makefile").write_text(
        ".PHONY: lint check-docs check-wiring\n"
        "lint:\n\t@echo lint-ok\n"
        "check-docs:\n\t@echo docs-bad && false\n"
        "check-wiring:\n\t@echo ran > later.marker\n")

    # When  the gate runner runs three gates in order (the real script, over real make)
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "issue_bot_gates.py"), "run", "--root", str(root),
         "--gates", "lint", "check-docs", "check-wiring"],
        capture_output=True, text=True)

    # Then  it exits non-zero (make's own status for a failed recipe), names the failing gate,
    #       and never starts the next one
    assert out.returncode != 0, (out.returncode, out.stdout, out.stderr)
    assert "[issue-bot-gates] 1/3 make lint" in out.stdout
    assert "[issue-bot-gates] 2/3 make check-docs" in out.stdout
    assert "FAIL `make check-docs`" in out.stderr
    assert "3/3" not in out.stdout + out.stderr
    assert not (root / "later.marker").exists()

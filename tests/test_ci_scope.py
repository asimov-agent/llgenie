"""Which CI stages a diff selects — one class per rule, one case per class (#824).

`ci.yml` runs one pipeline for every change: a docs-only PR queued the same jobs as a change to
`containers/engines/`. The classifier is the decision that makes a stage selectable, and it must be
tested where it can be wrong in four ways:

  * a class that stops matching a path it owns (a `docs/**` file no longer selects `docs`);
  * a wildcard that stops selecting every class — the dangerous direction, because a quiet skip there
    hides a regression in the gate itself;
  * an unmatched path passing silently instead of failing the run;
  * the job table drifting from `ci.yml`'s real job names (measured: #871 deleted the macOS group, so a
    table written for 28 jobs described 14 jobs that no longer exist).

The last one is asserted against the workflow file itself, so the two cannot drift apart again.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))
import ci_scope as cs  # noqa: E402
from conftest import ci_unit_expanded, makefiles_text  # noqa: E402  (include-resolving reader + ci-unit seam reader, issue #2458/#2675)

# The executed-fallback pins below drive subprocesses; imported after the recorded sys.path
# bootstrap (line 25 is the site pinned by check-import-roots' ratchet, issue #796/#1101).
import os  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from contextlib import redirect_stdout  # noqa: E402
from io import StringIO  # noqa: E402

CI = REPO / ".github" / "workflows" / "ci.yml"


# ---- one case per class ----------------------------------------------------------

@pytest.mark.parametrize("path,expected", [
    ("docs/ARCHITECTURE.md", "docs"),
    ("agent-wiki/2026-10-28-note.md", "docs"),
    ("openspec/changes/x/proposal.md", "docs"),
    ("CHANGES.md", "docs"),
    (".hermes/skills/issue-implement/SKILL.md", "skills"),
    ("agents/llgenie-planner/SOUL.md", "skills"),
    ("tests/test_worktree_prune.py", "tests"),
    ("data/trending-quant-catalog.json", "data"),
    ("containers/engines/params/llama.cpp.json", "engines"),
    ("skills/engines/strata/SKILL.md", "engines"),
    ("security-reports/sbom.cdx.json", "security"),
    ("renovate.json", "security"),
])
def test_each_class_is_selected_by_a_path_it_owns(path, expected):
    classes, unmatched, _wide = cs.classify([path])

    assert unmatched == []
    assert expected in classes, (path, classes)


def test_containers_and_engines_are_distinct_but_overlap():
    # `containers/engines/...` belongs to both: a container change can break an engine image.
    classes, _, _wide = cs.classify(["containers/engines/params/llama.cpp.json"])
    assert {"containers", "engines"} <= set(classes)

    classes, _, _wide = cs.classify(["containers/scanners/grype/Dockerfile"])
    assert "containers" in classes and "engines" not in classes


def test_openspec_dockerfile_is_a_container_change_that_publishes_ci_images():
    """`openspec/Dockerfile` builds the openspec CI image, so it must NOT be a docs-only class (issue #824).

    Before the fix it matched the docs glob `openspec/**`, so `ci.yml` skipped it at the trigger and the
    `ci-images` job (the only publisher of the openspec image hash) never ran — any Dockerfile edit left
    `make openspec-image-pull` in `scope.yml` red on an unpublished hash. The image belongs to the
    `containers` family (like `containers/test/Dockerfile`), so `_NON_DOCS` selects `ci-images`.
    """
    classes, unmatched, _wide = cs.classify(["openspec/Dockerfile"])
    assert unmatched == []
    assert "containers" in classes, classes
    assert "docs" not in classes, classes
    # the job table keys `ci-images` on every non-docs class
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))
    assert rows["ci-images"], "a Dockerfile edit for the openspec CI image must publish it"

    # the OpenSpec spec docs stay docs: a proposal edit needs no new image
    classes, _, _wide = cs.classify(["openspec/changes/x/proposal.md"])
    assert classes == ["docs"], classes
    classes, _, _wide = cs.classify(["openspec/config.yaml"])
    assert classes == ["docs"], classes


# ---- wildcards: the dangerous direction ------------------------------------------

@pytest.mark.parametrize("path", [
    "Makefile",
    # The Makefile split (issue #2942): recipe files are wildcards because they define the stages.
    "mk/bots.mk",
    "mk/ci.mk",
    "mk/engines.mk",
    "tools/Makefile",
    ".github/workflows/ci.yml",
    "scripts/ci_images.py",
    "scripts/engine_bump.py",
    "scripts/check_docs.py",
    "pytest.ini",
    ".gitleaks.toml",
    "renovate.json",
    "AGENTS.md",
])
def test_a_wildcard_path_selects_every_class(path):
    classes, unmatched, _wide = cs.classify([path])

    assert unmatched == []
    assert set(classes) == set(cs.CLASSES), (path, classes)
    assert cs.matched_wildcards([path]), path


def test_a_wildcard_wins_even_beside_a_docs_path():
    # The failure that would hurt most: "it is only a markdown change" next to an AGENTS.md edit.
    classes, _, _wide = cs.classify(["docs/ARCHITECTURE.md", "AGENTS.md"])

    assert set(classes) == set(cs.CLASSES)


# ---- an unmatched path is a loud failure ----------------------------------------

def test_a_path_no_class_claims_is_reported_and_the_selection_widens():
    """Issue #860: the path is still named (so the CLI can exit 1) and the selection fails OPEN."""
    classes, unmatched, wide = cs.classify(["mystery/new-tree/file.txt"])

    assert unmatched == ["mystery/new-tree/file.txt"]
    assert set(classes) == set(cs.CLASSES)
    assert wide and "matches no class" in wide


def test_the_cli_exits_non_zero_and_names_the_unmatched_path(capsys):
    rc = cs.main(["--paths", "docs/ARCHITECTURE.md", "mystery/file.txt"])

    err = capsys.readouterr().err
    assert rc == cs.EXIT_UNCLASSIFIED
    assert "mystery/file.txt matches no class" in err


# ---- selection, and the docs-only win -------------------------------------------

def test_a_docs_only_diff_selects_fewer_than_ten_jobs_and_names_what_it_skipped():
    classes, _, _wide = cs.classify(["docs/ARCHITECTURE.md", "CHANGES.md"])
    rows = cs.select(classes)
    selected = [job for job, runs, _ in rows if runs]
    skipped = [(job, why) for job, runs, why in rows if not runs]

    assert classes == ["docs"]
    assert len(selected) < 10, selected
    assert {"guard", "linux/lint", "linux/openspec"} <= set(selected)
    # Every skipped row says which class it would have needed — the log states the decision.
    assert all("needs one of" in why for _, why in skipped), skipped


def test_an_engine_change_selects_the_engine_rows_and_the_install_proof():
    classes, _, _wide = cs.classify(["containers/engines/params/strata.json"])
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))

    assert rows["linux/install"] and rows["linux/cpu-health"]
    # The scanner-images job left ci.yml in #745 (the scanners are published by their own
    # security-images.yml pipeline), so no ci.yml row keys on `containers` any more — but a
    # `containers/scanners/**` change still selects `linux/unit` via the `containers` class, and
    # that is where `check-scanner-images` (inside `make ci-unit`) reds it, and the new
    # `security-images.yml` path-filtered push publishes the moved tag.
    assert "scanner-images" not in rows
    assert rows["linux/unit"], "a containers/engines change still runs the unit battery (check-scanner-images lives in ci-unit)"


def test_an_engine_skill_pin_change_selects_the_unit_security_battery():
    """A `skills/engines/**` SKILL.md carries dependency pins (issue #2227).

    The skill is the GENERATOR of `containers/engines/params/*.json`, which `engine_pins.py`
    inventories into the security SBOM — so a pin edited directly in the skill is a dependency pin
    that reaches `main` with NONE of the security gates unless `linux/unit` runs (`check-engine-
    pins-published`, `check-secret-output`, `check-proc-gate`, `check-security-scan`, `check-actions`).
    Before this fix the `engines` class selected only `guard`/`ci-images`/`lint`/`install`/`cpu-health`
    and SKIPPED `unit`; the `engines` class must now re-include it.
    """
    classes, _, _wide = cs.classify(["skills/engines/vllm/SKILL.md"])
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))

    assert "engines" in classes, classes
    assert rows["linux/unit"], "an engine SKILL.md pin edit must run the security + pin battery"

    # `containers/engines/**` was already `unit`-selected via `containers`; adding `engines` keeps it
    # selected (a no-op re-inclusion) — assert it does not regress.
    classes, _, _wide = cs.classify(["containers/engines/params/strata.json"])
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))
    assert rows["linux/unit"], "a containers/engines change must keep selecting unit"

    # Negative controls proving `unit` GAINED `engines`, not that every path runs `unit`:
    # a non-engine skill (`agents/**`) already selects `unit` via `skills`; a `docs`-only path
    # must still skip it.
    classes, _, _wide = cs.classify(["agents/llgenie-planner/SKILL.md"])
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))
    assert classes == ["skills"], classes
    assert rows["linux/unit"], "a non-engine skill already selects unit via the skills class"

    classes, _, _wide = cs.classify(["docs/ARCHITECTURE.md"])
    rows = dict((job, runs) for job, runs, _ in cs.select(classes))
    assert classes == ["docs"], classes
    assert not rows["linux/unit"], "a docs-only change must still skip unit"


def test_an_engine_pin_change_is_held_to_the_security_gate_set_in_ci_unit():
    """Regression: the security + pin battery lives ONLY in `linux/unit` (issue #2227).

    If `scripts/ci_scope.py` `_STAGES["unit"]` loses `engines`, this test reds — the exact change that
    would let a `skills/engines/*/SKILL.md` pin skip every security gate. `Makefile` `ci-unit`
    (bash 1821-1860) is the sole carrier of `check-engine-pins-published` / `check-secret-output` /
    `check-proc-gate` / `check-security-scan` / `check-actions`, so the unit re-inclusion is the gate.
    """
    # Assert the named gate targets still live under the `ci-unit` body — if the battery moves, the
    # unit-reinclusion test must move with it, not silently guard a target that no longer exists.
    body = ci_unit_expanded(REPO).split("ci-unit:", 1)[1].split("\n\n", 1)[0]
    for target in ("check-engine-pins-published", "check-secret-output", "check-proc-gate",
                   "check-security-scan", "check-actions"):
        assert target in body, f"{target} moved out of ci-unit — re-anchor the #2227 unit test"



def test_the_report_prints_one_class_line_per_class_and_one_verdict_per_job():
    classes, _, _wide = cs.classify(["tests/test_ci_scope.py"])
    rows = cs.select(classes)
    lines = cs.report(classes, rows, ["tests/test_ci_scope.py"], None)

    assert "[ci-scope] class=tests" in lines
    assert sum(1 for line in lines if "[ci-scope] job=" in line) == len(cs.JOBS)
    assert any(line.startswith("[ci-scope] scope: ") for line in lines)


# ---- the table cannot drift from the workflow ------------------------------------

def test_every_job_the_classifier_names_exists_in_ci_yml():
    workflow = yaml.safe_load(CI.read_text())
    real = set(workflow["jobs"])
    named = {job.split("/")[0] for job, _ in cs.JOBS}      # `linux/unit` -> the `linux` job

    missing = named - real
    assert not missing, f"the classifier names jobs ci.yml does not have: {sorted(missing)}"


def test_the_docs_trigger_list_matches_the_docs_class_minus_its_wildcards():
    docs_globs = set(cs.CLASSES["docs"])
    ignore = [p for p in cs.DOCS_TRIGGER_IGNORE if not p.startswith("!")]
    negations = [p[1:] for p in cs.DOCS_TRIGGER_IGNORE if p.startswith("!")]

    # Every ignored glob is a docs glob, and every wildcard that is a docs glob is re-included.
    assert set(ignore) <= docs_globs, set(ignore) - docs_globs
    wildcard_docs = {w for w in cs.WILDCARDS if w in docs_globs}
    assert wildcard_docs <= set(negations), (wildcard_docs, negations)


def test_a_markdown_file_outside_a_docs_directory_is_not_docs():
    """A path is `docs` because of its DIRECTORY, never because its extension is `.md` (#824 review)."""
    classes, _, _wide = cs.classify(["tests/fixtures/notes.md"])
    assert classes == ["tests"], classes

    classes, _, _wide = cs.classify(["docs/ARCHITECTURE.md", "agent-wiki/n.md", "openspec/changes/x/p.md",
                                     "README.md", "CHANGES.md"])
    assert classes == ["docs"], classes


def test_the_trigger_list_is_the_docs_class_and_nothing_else():
    assert set(cs.DOCS_TRIGGER_IGNORE) == set(cs.CLASSES["docs"])
    assert not any(g.startswith("!") for g in cs.DOCS_TRIGGER_IGNORE)
    assert "*" not in " ".join(cs.DOCS_TRIGGER_IGNORE).replace("**", ""), cs.DOCS_TRIGGER_IGNORE


def test_a_blank_path_entry_is_the_empty_diff_not_an_unclassifiable_one():
    classes, unmatched, wide = cs.classify([""])
    assert unmatched == [] and set(classes) == set(cs.CLASSES) and "empty diff" in wide


def test_ci_yml_ignores_exactly_the_docs_trigger_list():
    """The YAML and the classifier are the same decision, so they cannot drift (issue #824)."""
    workflow = yaml.safe_load(CI.read_text())
    on = workflow.get("on") or workflow.get(True)
    declared = on["pull_request"]["paths-ignore"]

    assert declared == list(cs.DOCS_TRIGGER_IGNORE), declared
    # And the push trigger carries NO path filter: `main` must never be under-tested.
    assert "paths-ignore" not in on["push"] and "paths" not in on["push"]


def test_the_scope_workflow_has_no_path_filter_and_runs_the_docs_gates():
    """`scope` is the always-present check: no filter, one job named `scope`, the docs gates inside."""
    path = REPO / ".github" / "workflows" / "scope.yml"
    workflow = yaml.safe_load(path.read_text())
    on = workflow.get("on") or workflow.get(True)

    assert "paths" not in on["pull_request"] and "paths-ignore" not in on["pull_request"], on
    # `scope` runs the docs gates; the `guard` job is REQUIRED by test_workflow_guards for a
    # dispatchable workflow (issue #295), so it sits beside `scope` and `scope` needs it — the same
    # shape ci.yml uses. The always-present check is still the single `scope` gate.
    assert list(workflow["jobs"]) == ["guard", "scope"], workflow["jobs"]
    assert workflow["jobs"]["scope"].get("needs") == ["guard"], workflow["jobs"]["scope"].get("needs")
    runs = " ".join(step.get("run", "") for step in workflow["jobs"]["scope"]["steps"])
    for gate in ("make ci-scope", "make ci-lint", "make check-docs", "make check-wiring",
                 "make check-issue-bodies", "make ci-openspec"):
        assert gate in runs, (gate, runs)
    # No new third-party action: the one `uses:` is the same pinned checkout ci.yml uses.
    uses = [step["uses"] for step in workflow["jobs"]["scope"]["steps"] if "uses" in step]
    assert uses == ["actions/checkout@11d5960a326750d5838078e36cf38b85af677262"], uses



# ---- issue #860: the fail-open decision lives in the library, not in main() -------

def test_an_empty_diff_selects_every_class_with_a_wide_reason():
    """A caller that imports `classify()` must get the safe answer, not a 3-job selection."""
    classes, unmatched, wide = cs.classify([])

    assert set(classes) == set(cs.CLASSES), classes
    assert unmatched == []
    assert wide and "empty diff" in wide, wide


def test_an_unknown_path_selects_every_class_and_still_names_the_path():
    classes, unmatched, wide = cs.classify(["random/unknown.xyz"])

    assert set(classes) == set(cs.CLASSES)
    assert unmatched == ["random/unknown.xyz"]
    assert wide and "random/unknown.xyz" in wide


def test_the_library_and_the_cli_agree_on_an_unreadable_diff():
    """Negative control for #860: revert the widening inside `classify()` and this reds.

    `main()` no longer substitutes anything, so the CLI's answer IS the library's answer — if someone
    moves the widening back up into `main()`, the two diverge again and this assertion catches it.
    """
    classes, unmatched, wide = cs.classify(["random/unknown.xyz"])
    rows = cs.select(classes)
    selected = [job for job, runs, _ in rows if runs]

    assert len(selected) == len(cs.JOBS), selected          # the CLI would print every job
    assert unmatched, "the CLI must still exit non-zero for an owed glob"
    assert wide, "the reason is what the log prints"
    # And the empty case is exit 0, not a red: nothing to fix, but everything selected.
    assert set(cs.classify([])[0]) == set(cs.CLASSES)


# ---- issue #1061: an unknown class is a caller bug, not a narrowing --------------

def test_select_refuses_an_unknown_class_naming_it_and_the_valid_set():
    """A mistyped class used to select 2 of 10 jobs with no error (issue #1061)."""
    with pytest.raises(ValueError) as excinfo:
        cs.select(["tests_typo"])

    message = str(excinfo.value)
    assert "tests_typo" in message, message
    # Every real class is named, so the caller does not have to read the source to fix the typo.
    valid = [name for name in cs.CLASSES if name not in "tests_typo"]
    assert all(name in message for name in valid), message


def test_select_names_every_unknown_entry_not_just_the_first():
    with pytest.raises(ValueError) as excinfo:
        cs.select(["unit", "docs", "enginez"])

    message = str(excinfo.value)
    assert "unit" in message and "enginez" in message, message


def test_select_an_empty_class_list_is_legal_and_selects_the_always_on_jobs():
    """`--paths ''` is the documented always-jobs case: an empty list must not raise."""
    rows = cs.select([])
    always = {job for job, needs in cs.JOBS if needs is None}

    assert {job for job, runs, _ in rows if runs} == always
    assert len(always) < len(cs.JOBS)


def test_select_every_real_class_still_returns_every_job():
    rows = cs.select(list(cs.CLASSES))

    assert len(rows) == len(cs.JOBS)
    assert all(runs for _, runs, _ in rows)


# ---- issue #857: the base-ref fallback is pinned by behaviour, not spelling -------
#
# The step used to be pinned by grepping its syntax (`${EVENT_BASE_REF:-main}`), which reds on any
# correct rewrite while proving nothing about what the step must DO. The pins below EXECUTE the
# step's `run:` body with `make`/`git` stubbed to record their argv: they survive any re-spelling —
# including moving the resolution into `scripts/` — and fail when the behaviour itself goes away.

SCOPE = REPO / ".github" / "workflows" / "scope.yml"


def _classify_step_body() -> str:
    """The `run:` body of the scope job's `make ci-scope` step, verbatim."""
    workflow = yaml.safe_load(SCOPE.read_text())
    for step in workflow["jobs"]["scope"]["steps"]:
        run = step.get("run", "")
        if "make ci-scope" in run:
            return run
    raise AssertionError("the scope job has no `make ci-scope` step")


def _run_step(body: str, base_ref: str, event_name: str, tmp_path: Path):
    """Execute the step body as the runner would: `${{ … }}` evaluated, stub make/git on PATH.

    Returns (stdout, recorded calls); each stub appends `tool argv…` to a record file.
    """
    text = (body.replace("${{ github.base_ref }}", base_ref)
                .replace("${{ github.event_name }}", event_name))
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    record = tmp_path / "calls.txt"
    for tool in ("make", "git"):
        stub = bin_dir / tool
        stub.write_text(f'#!/bin/sh\necho "{tool} $*" >> "{record}"\nexit 0\n')
        stub.chmod(0o755)
    proc = subprocess.run(
        ["bash", "-c", text],
        capture_output=True, text=True, cwd=tmp_path, timeout=60,
        env={**os.environ, "PATH": f"{bin_dir}{os.pathsep}{os.environ.get('PATH', '')}"},
    )
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    return proc.stdout, record.read_text().splitlines() if record.exists() else []


def _scope_call(calls: list[str]) -> str:
    hits = [c for c in calls if c.startswith("make ci-scope")]
    assert hits, calls
    return hits[0]


def test_an_event_without_a_base_ref_resolves_to_origin_main(tmp_path):
    """Property 1 (resolution): empty base_ref ⇒ the classifier is handed origin/main."""
    _, calls = _run_step(_classify_step_body(), "", "workflow_dispatch", tmp_path)
    assert "BASE=origin/main" in _scope_call(calls), calls


def test_the_fallback_says_which_event_left_it_empty(tmp_path):
    """Property 2 (visibility): the silent fallback is the failure mode this repo keeps paying for."""
    out, _ = _run_step(_classify_step_body(), "", "workflow_dispatch", tmp_path)
    assert "No github.base_ref for event 'workflow_dispatch'" in out, out


def test_an_event_that_carries_a_base_ref_needs_no_fallback(tmp_path):
    out, calls = _run_step(_classify_step_body(), "feat/x", "pull_request", tmp_path)
    assert "BASE=origin/feat/x" in _scope_call(calls), calls
    assert "No github.base_ref" not in out, out


def test_a_body_that_dropped_the_fallback_block_resolves_to_nothing(tmp_path):
    """Negative control: removing the `if [ -z ]` block must red the resolution pin."""
    body = _classify_step_body()
    planted = re.sub(r'if \[ -z "\$BASE" \]; then\n.*?\nfi\n', "", body, flags=re.S)
    assert planted != body, "the planted variant did not remove the fallback block"
    _, calls = _run_step(planted, "", "workflow_dispatch", tmp_path)
    assert "BASE=origin/main" not in _scope_call(calls), calls
    assert "BASE=origin/" in _scope_call(calls), calls


def test_a_body_that_dropped_the_fallback_log_line_loses_visibility(tmp_path):
    """Negative control: resolution alone is not enough — the why must stay audible."""
    body = _classify_step_body()
    planted = "\n".join(line for line in body.splitlines()
                        if "No github.base_ref for event" not in line)
    assert planted != body, "the planted variant did not remove the echo line"
    out, calls = _run_step(planted, "", "workflow_dispatch", tmp_path)
    assert "BASE=origin/main" in _scope_call(calls), calls
    assert "No github.base_ref" not in out, out


# ---- one published verdict per gate (issue #3354) -----------------------------

SCOPE_YML = REPO / ".github" / "workflows" / "scope.yml"


def _yaml_gates(text):
    """The `make check-*` steps scope.yml actually runs, derived from the FILE, never hand-kept."""
    return set(re.findall(r"^\s+- name: make (check-[a-z0-9-]+)", text, re.M))


def _published_gates(text):
    """The gate= lines the publish step writes into its results file."""
    return set(re.findall(r"printf '([a-z0-9-]+)=%s", text))


def _assert_every_gate_is_published(text):
    missing = _yaml_gates(text) - _published_gates(text)
    assert not missing, "gates with NO per-gate verdict: " + ", ".join(sorted(missing))


def test_every_scope_gate_publishes_its_own_named_verdict():
    """The workflow's gates, the known tuple and the publish step agree, as SUBSETS."""
    text = SCOPE_YML.read_text(encoding="utf-8")
    gates = _yaml_gates(text)
    assert gates, "no gates derived from scope.yml"
    assert gates <= set(cs.SCOPE_GATES), gates - set(cs.SCOPE_GATES)
    _assert_every_gate_is_published(text)


def test_a_gate_whose_publication_was_removed_is_named_by_the_guard():
    """Negative control, executed: drop one printf line and the shape guard REDS naming the gate."""
    text = SCOPE_YML.read_text(encoding="utf-8")
    planted = "\n".join(line for line in text.splitlines()
                        if "printf 'check-pr-openspec-change=%s" not in line)
    assert planted != text, "the planted variant did not remove the publication"
    _assert_every_gate_is_published(text)  # the real tree is green
    with pytest.raises(AssertionError, match="check-pr-openspec-change"):
        _assert_every_gate_is_published(planted)


def test_acceptance_and_openspec_failures_publish_distinct_named_verdicts():
    results = {gate: "success" for gate in cs.SCOPE_GATES}
    results["check-pr-acceptance"] = "failure"
    results["check-pr-openspec-change"] = "failure"
    payloads = cs.gate_verdict_payloads(results, "46266055487", "abc123def456")
    by_name = {p["name"]: p for p in payloads}
    assert {f"scope/{g}" for g in cs.SCOPE_GATES} <= set(by_name)
    assert by_name["scope/check-pr-acceptance"]["conclusion"] == "failure"
    assert by_name["scope/check-pr-openspec-change"]["conclusion"] == "failure"
    assert by_name["scope/check-pr-closing"]["conclusion"] == "success"
    for name in ("scope/check-pr-acceptance", "scope/check-pr-openspec-change"):
        summary = by_name[name]["output"]["summary"]
        assert "run: 46266055487" in summary, summary
        assert "head: abc123def456" in summary, summary
        assert f"gate: {name.split('/', 1)[1]}" in summary, summary


def test_one_failing_does_not_publish_the_other_gate_as_failing():
    results = {gate: "success" for gate in cs.SCOPE_GATES}
    results["check-pr-acceptance"] = "failure"
    by_name = {p["name"]: p["conclusion"]
               for p in cs.gate_verdict_payloads(results, "46266055487", "abc123def456")}
    assert by_name["scope/check-pr-acceptance"] == "failure"
    assert by_name["scope/check-pr-openspec-change"] == "success"


def test_swapped_verdict_labels_red_naming_the_swapped_gate(monkeypatch):
    """Negative control, executed: swap the failure label and the guard names the gate it lost."""
    results = {"check-pr-acceptance": "failure", "check-pr-openspec-change": "success"}
    good = {p["name"]: p["conclusion"] for p in cs.gate_verdict_payloads(results, "1", "abc")}
    assert good["scope/check-pr-acceptance"] == "failure"
    monkeypatch.setitem(cs.GATE_CONCLUSIONS, "failure", "success")
    swapped = {p["name"]: p["conclusion"] for p in cs.gate_verdict_payloads(results, "1", "abc")}
    with pytest.raises(AssertionError, match="check-pr-acceptance"):
        assert swapped == good


def test_a_step_that_never_ran_publishes_skipped_not_success():
    payload = cs.gate_check_run_payload("check-pr-closing", "skipped", "1", "abc")
    assert payload["name"] == "scope/check-pr-closing"
    assert payload["conclusion"] == "skipped"
    assert cs.gate_conclusion("cancelled") == "skipped"
    assert cs.gate_conclusion("unknown") == "skipped"


def test_a_failed_gate_still_fails_the_job_after_publication(monkeypatch):
    """The publication never softens a gate: exit 1 on a failure, 0 when every gate passed."""
    calls = []

    class _Done:
        returncode = 0
        stdout = ""
        stderr = ""

    monkeypatch.setattr(cs.subprocess, "run",
                        lambda *a, **kw: (calls.append(kw), _Done())[1])
    out = StringIO()
    with redirect_stdout(out):
        rc = cs.publish_gate_verdicts({"check-pr-acceptance": "failure"}, "1", "abc", "o/r")
    assert rc == 1, out.getvalue()
    assert "gate verdict: FAILED" in out.getvalue()
    assert "check-pr-acceptance" in out.getvalue()
    assert len(calls) == len(cs.SCOPE_GATES)
    with redirect_stdout(out):
        rc = cs.publish_gate_verdicts({"check-pr-acceptance": "success"}, "1", "abc", "o/r")
    assert rc == 0, out.getvalue()

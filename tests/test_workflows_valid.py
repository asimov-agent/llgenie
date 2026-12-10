"""The workflow gate (issues #330, #329): every YAML file is validated before it can merge.

GitHub refuses a whole workflow file whose `${{ ... }}` it cannot parse, and the refusal is silent — a
0-job run whose `name` is the file path, with no log. `.github/workflows/engine-bump-rebase.yml` shipped
exactly that: a `#` line inside a `run: |` block is script text, not a YAML comment, so a literal
`${{ ... }}` in it was parsed as an expression and the file was refused on every workflow-touching push.

Every rule is tested on a fixture tree first, then the gate is run over THIS repository, because a
convention the repo itself violates is not a convention. The strict YAML parse (no duplicate keys) is
here rather than in the make target on purpose: it needs a YAML library, and the make gate is stdlib-only
so `ci-unit` can run it on the host on Linux and macOS alike.

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
from scripts import check_workflows as cw

#: The exact text that shipped in engine-bump-rebase.yml and made GitHub refuse the file.
PRE_FIX_COMMENT = ("          # folded into one `${{ ... }}` so the mode this run took is readable "
                   "in the log.\n")

#: A workflow that passes every rule, so a fixture breaks exactly one thing. It declares its own
#: token scope (#2526, R1) and dispatches only — an internal trigger, so it needs no guard (#2526, R3).
WORKFLOW_OK = (
    "name: a-bot — does one thing\n"
    "on:\n"
    "  workflow_dispatch:\n"
    "\n"
    "permissions:\n"
    "  contents: read\n"
    "\n"
    "jobs:\n"
    "  go:\n"
    "    runs-on: ubuntu-latest\n"
    "    steps:\n"
    "      - run: echo \"${{ github.repository }}\"\n"
)


class _StrictLoader(yaml.SafeLoader):
    """`yaml.SafeLoader` that refuses a duplicate key, which GitHub also refuses."""


def _no_duplicate_keys(loader: _StrictLoader, node, deep=False):
    mapping: dict = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r} (GitHub refuses the file)", key_node.start_mark)
        mapping[key] = loader.construct_object(value_node, deep=deep)
    return mapping


_StrictLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicate_keys)


def _tree(tmp_path: Path, **files: str) -> Path:
    """A fixture root with the given relative paths written verbatim.

    A keyword cannot carry a path, so the keys are the file names under `.github/workflows/` and the
    extra `yaml_text` key writes a top-level `a.yml`. No `.git` is created, so the gate walks the tree.
    """
    root = tmp_path / "repo"
    (root / cw.WORKFLOWS).mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        path = root / "a.yml" if name == "yaml_text" else root / cw.WORKFLOWS / f"{name}.yml"
        path.write_text(text)
    return root


def _keys(root: Path) -> list[str]:
    return [f["key"].split("/")[0] for f in cw.findings(root)]


def _exempt(root: Path, *names: str) -> Path:
    """Record a dated exemption for each workflow name, the way the repository does (#349)."""
    path = root / cw.EXEMPTIONS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({
        "note": "fixture exemptions",
        "decided_utc": "2026-10-28",
        "workflows": {n: {"reason": "exempted by this fixture"} for n in names}}, indent=2) + "\n")
    return path


def _reactor_workflow(*names: str) -> str:
    """A consumer whose `workflow_run.workflows:` block lists `names`, one per line.

    It declares its token scope (#2526, R1); its guard is derived transitively when every name in
    the roster resolves to a guarded or internal-only workflow (#2526, R3) — the real
    `zero-job-pending.yml` shape.
    """
    block = "".join(f"      - {n}\n" for n in names)
    return (
        "name: a-bot \u2014 reacts to a run\n"
        "on:\n"
        "  workflow_run:\n"
        "    workflows:\n" + block +
        "    types: [completed]\n"
        "\n"
        "permissions:\n"
        "  contents: read\n"
        "\n"
        "jobs:\n"
        "  go:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: echo hi\n")


def test_a_malformed_expression_is_a_violation(tmp_path: Path):
    """The class GitHub refuses the whole file for: an expression that cannot be parsed."""

    # Given a workflow whose run block carries an unparseable expression
    root = _tree(tmp_path, a_bot=WORKFLOW_OK + "")

    # When  the same file carries `${{ ... }}`
    (root / cw.WORKFLOWS / "bad.yml").write_text(
        "name: bad — refuses to be parsed\non:\n  workflow_dispatch:\n\njobs:\n  go:\n"
        "    runs-on: ubuntu-latest\n    steps:\n      - run: echo \"${{ ... }}\"\n")

    # Then  the expression violation is reported for that file
    keys = _keys(root)
    assert "workflow-expression" in keys
    assert any("bad.yml" in f["where"] for f in cw.findings(root))


def test_a_valid_expression_is_accepted(tmp_path: Path):
    """The shapes this repo actually uses must not be false positives."""

    # Given the baseline workflow, whose only expression is `${{ github.repository }}`
    root = _tree(tmp_path, a_bot=WORKFLOW_OK)

    # When  the gate reads it
    keys = _keys(root)

    # Then  nothing is reported
    assert keys == []


def test_common_github_expression_shapes_all_parse():
    """Every expression form used in this repository parses — the parser has no false positives."""

    # Given the distinct expression forms this repo's workflows use
    forms = [
        " github.repository ", " matrix.engine != 'none' ", " steps.apply.outputs.rc == '0' && 'yes' "
        "|| 'no (see the step log)' ", " fromJSON(needs.engine-matrix.outputs.matrix) ",
        " !cancelled() && github.event_name == 'push' && needs.engine-image.result == 'success' ",
        " secrets.BUMP_TOKEN || github.token ", " inputs.check || 'make ci-unit' ",
        " github.event.issue.number || inputs.issue_number || '' ", " 3 * 2 + 1 ", " job.steps[0].name ",
        " runner.os == 'Linux' ", " null ", " -matrix.engine ",
        # issue #859: the row-selection axis of the top-tier stage
        " fromJSON(inputs.top_tier_rows) ", " matrix.row != 'none' && runner.os == 'Linux' ",
        " matrix.row != 'none' && always() ", " toJSON(github.event.pull_request.labels.*.name) ",
    ]

    # When  each is parsed
    failures = []
    for form in forms:
        try:
            cw.parse_expression(form)
        except cw.ExpressionError as exc:  # noqa: PERF203 - collect every failure
            failures.append((form, str(exc)))

    # Then  none of them fails
    assert failures == []


def test_the_pre_fix_comment_is_a_violation(tmp_path: Path):
    """The exact line that shipped on main is caught — this is the regression, pinned."""

    # Given a workflow carrying the comment that made GitHub refuse engine-bump-rebase.yml
    root = _tree(tmp_path, a_bot=WORKFLOW_OK + "\n# " + PRE_FIX_COMMENT.strip() + "\n")

    # When  the gate reads it
    keys = _keys(root)

    # Then  it is reported as an unparseable expression, with the offending token named
    assert "workflow-expression" in keys
    evidence = " ".join(f["evidence"] for f in cw.findings(root))
    assert "unexpected token '.'" in evidence


def test_a_missing_trailing_newline_is_a_violation(tmp_path: Path):
    """The repo's linefeed lint spec applies to the YAML files too."""

    # Given a YAML file whose last byte is not a newline
    root = _tree(tmp_path, a_bot=WORKFLOW_OK)
    (root / "a.yml").write_bytes(b"name: no-newline\non: workflow_dispatch")

    # When  the gate reads it
    keys = _keys(root)

    # Then  the missing newline is reported, and the file is otherwise clean
    assert "workflow-newline" in keys
    assert "workflow-expression" not in keys


def test_a_missing_workflow_name_is_a_violation(tmp_path: Path):
    """A workflow with no `name:` is what makes a 0-job run present itself as a path."""

    # Given a workflow with no top-level name
    root = _tree(tmp_path, a_bot="on:\n  workflow_dispatch:\n\njobs:\n  go:\n"
                                 "    runs-on: ubuntu-latest\n    steps:\n      - run: echo hi\n")

    # When  the gate reads it
    keys = _keys(root)

    # Then  the missing name is reported
    assert "workflow-name" in keys


def test_a_workflow_run_without_a_workflows_list_is_a_violation(tmp_path: Path):
    """GitHub refuses a `workflow_run` trigger that names no workflows — the file is never read."""

    # Given a workflow whose workflow_run lists nothing to react to
    root = _tree(tmp_path, a_bot=(
        "name: a-bot — reacts to a run\n"
        "on:\n"
        "  workflow_run:\n"
        "    types: [completed]\n"
        "\n"
        "jobs:\n"
        "  go:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: echo hi\n"))

    # When  the gate reads it
    keys = _keys(root)

    # Then  the missing workflows list is reported
    assert "workflow-run-refs" in keys


def test_a_workflow_run_that_names_existing_workflows_is_accepted(tmp_path: Path):
    """The shape this repository ships must not be a false positive."""

    # Given a workflow_run that names workflows that exist, and a consumer nothing watches
    root = _tree(tmp_path, a_bot=(
        "name: a-bot — reacts to a run\n"
        "on:\n"
        "  workflow_run:\n"
        "    workflows: [CI, pipeline]\n"
        "    types: [completed]\n"
        "\n"
        "permissions:\n"
        "  contents: read\n"
        "\n"
        "jobs:\n"
        "  go:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - run: echo hi\n"),
        ci_job=WORKFLOW_OK.replace("a-bot — does one thing", "CI"),
        pipe=WORKFLOW_OK.replace("a-bot — does one thing", "pipeline"))
    _exempt(root, "a-bot — reacts to a run")

    # When  the gate reads it
    keys = _keys(root)

    # Then  nothing is reported: every name exists and the consumer is an exempted decision
    assert keys == []


def test_a_roster_naming_a_workflow_that_does_not_exist_is_a_violation(tmp_path: Path):
    """The silent break #349 predicts: a workflow is renamed and its roster entry stops matching."""

    # Given a roster that still carries the OLD name of a workflow that has since been renamed
    root = _tree(tmp_path, a_bot=_reactor_workflow("a-bot — the OLD name"),
                 renamed=WORKFLOW_OK.replace("a-bot — does one thing", "a-bot — the NEW name"))
    _exempt(root, "a-bot — the NEW name")

    # When  the gate reads it
    items = cw.findings(root)

    # Then  the stale entry is reported, naming the string that matches nothing
    assert "workflow-run-unknown-name" in _keys(root)
    assert any("the OLD name" in f["title"] for f in items), cw.render(items)


def test_a_workflow_no_roster_names_is_a_violation(tmp_path: Path):
    """A new workflow is a one-file change today; nothing used to notice it was never watched."""

    # Given a consumer that watches one workflow while another exists unwatched
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"),
                 orphan=WORKFLOW_OK.replace("a-bot — does one thing", "orphan — a bot"))
    _exempt(root, "a-bot — reacts to a run", "watched — a bot")

    # When  the gate reads it
    items = cw.findings(root)

    # Then  the uncovered workflow is reported by file
    assert "workflow-run-uncovered" in _keys(root)
    assert any("orphan.yml" in f["title"] for f in items), cw.render(items)


def test_a_reasoned_exemption_is_accepted_and_a_reasonless_one_is_not(tmp_path: Path):
    """An omission has to be a dated decision with a reason, not an accident."""

    # Given a coverage gap recorded WITH a reason
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"),
                 quiet=WORKFLOW_OK.replace("a-bot — does one thing", "quiet — a bot"))
    _exempt(root, "a-bot — reacts to a run", "watched — a bot", "quiet — a bot")

    # When  the gate reads it, and then the same entry loses its reason
    with_reason = cw.findings(root)
    (root / cw.EXEMPTIONS).write_text(json.dumps({"workflows": {
        "a-bot — reacts to a run": {"reason": "a consumer cannot watch itself"},
        "watched — a bot": {"reason": "covered by this fixture's roster"},
        "quiet — a bot": {}}}))

    # Then  the reasoned exemption is clean and the reasonless one is a violation
    assert with_reason == [], cw.render(with_reason)
    assert "workflow-run-exemption-no-reason" in _keys(root)


def test_a_stale_exemption_is_a_violation(tmp_path: Path):
    """The exemption file rots the same way the roster does, so it is checked the same way."""

    # Given an exemption naming a workflow that no longer exists
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"))
    _exempt(root, "a-bot — reacts to a run", "watched — a bot", "gone — a bot that was renamed")

    # When  the gate reads it
    keys = _keys(root)

    # Then  the stale entry is reported
    assert "workflow-run-exemption-stale" in keys


def test_every_workflow_name_is_the_one_github_parses():
    """The guard's `name:` must equal GitHub's parsed name, or a roster key cannot match (#3160).

    GitHub reads a bare ` #...` in a top-level scalar as a comment, so a name ending in an issue
    reference is truncated in the API. The old line regex kept the suffix: 2 of 37 workflows
    disagreed and a fixture key carrying GitHub's own name was reported stale.
    """

    # Given the name a YAML parser reads from every shipped workflow
    parsed: dict[str, str] = {}
    for path in cw.workflow_files(REPO):
        parsed[str(yaml.safe_load(path.read_text(encoding="utf-8"))["name"])] = path.name

    # When the guard reads those names
    names = cw.workflow_names(REPO)

    # Then the two agree file by file — derived from the tree, never a hand-kept list
    assert names == parsed


def test_a_bare_hash_comment_and_a_quoted_hash_are_read_as_github_reads_them(tmp_path: Path):
    """GitHub strips a bare ` #comment` and keeps a quoted `#`; the guard must do both (#3160)."""

    # Given one workflow with a bare issue reference and one with it quoted
    root = _tree(
        tmp_path,
        bare=WORKFLOW_OK.replace("a-bot — does one thing", "a-bot — waits (issue #1633)"),
        quoted=WORKFLOW_OK.replace("a-bot — does one thing", '"a-bot — waits (issue #1633)"'),
    )

    # When the guard reads their names
    names = cw.workflow_names(root)

    # Then the bare name is truncated and the quoted name keeps its '#'
    assert names == {
        "a-bot — waits (issue": "bare.yml",
        "a-bot — waits (issue #1633)": "quoted.yml",
    }


def test_a_pre_fix_full_string_exemption_is_stale_but_the_parsed_name_is_accepted(tmp_path: Path):
    """Accepting GitHub's parsed name must not make the guard accept the old raw spelling (#3160)."""

    # Given a tree whose bare-`#` workflow is exempted under the pre-fix full string
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"),
                 bare=WORKFLOW_OK.replace("a-bot — does one thing", "a-bot — waits (issue #1633)"))
    full = "a-bot — waits (issue #1633)"
    parsed = "a-bot — waits (issue"
    _exempt(root, "a-bot — reacts to a run", "watched — a bot", full)

    # When the gate reads it, then the same key is corrected to GitHub's parsed name
    stale = cw.findings(root)
    _exempt(root, "a-bot — reacts to a run", "watched — a bot", parsed)
    corrected = cw.findings(root)

    # Then the full string is stale, the parsed name is accepted, and nothing else reddens
    assert "workflow-run-exemption-stale" in [f["key"].split("/")[0] for f in stale]
    assert corrected == [], cw.render(corrected)


def _documented_count(root: Path, count: int | None) -> Path:
    """Write the count sentence (or a page without it) into a fixture root."""
    path = root / cw.SECURITY_DOC
    path.parent.mkdir(parents=True, exist_ok=True)
    sentence = ("" if count is None else
                f"its `workflows` map has **{count}** entries at `11681f11b`, counted as\n")
    path.write_text("roster of record\n" + sentence + "one entry per workflow\n")
    return path


def test_a_drifted_documented_exemption_count_reddens_the_gate(tmp_path: Path):
    """A hand-counted sentence that lags the fixture is a red, not a reader's discovery (#3168)."""

    # Given a fixture with two exemptions but a page claiming three
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"))
    _exempt(root, "a-bot — reacts to a run", "watched — a bot")
    _documented_count(root, 3)

    # When  the gate reads the tree
    items = cw.findings(root)
    bad = [f for f in items if f["key"] == f"security-exemption-count-mismatch/{cw.SECURITY_DOC}:2"]

    # Then  the finding sits on the sentence line and names BOTH counts
    assert len(bad) == 1, cw.render(items)
    assert bad[0]["where"] == f"{cw.SECURITY_DOC}:2", cw.render(items)
    assert "3 exempted workflow(s)" in bad[0]["evidence"]
    assert "`tests/fixtures/workflow-run-exemptions.json` holds 2" in bad[0]["evidence"]
    assert cw.main(["check", "--root", str(root)]) == 1


def test_a_missing_exemption_count_sentence_is_a_violation(tmp_path: Path):
    """Deleting the claim is not a way to make the guard pass (#3168)."""

    # Given a security page with no count sentence
    root = _tree(tmp_path)
    _exempt(root, "watched — a bot")
    _documented_count(root, None)

    # When  the rule runs
    items = cw.check_security_exemption_count(root)

    # Then  it is a finding at the page, never a silent pass
    assert len(items) == 1, cw.render(items)
    assert items[0]["key"] == "security-exemption-count-missing"
    assert items[0]["where"] == cw.SECURITY_DOC


def test_the_correct_exemption_count_is_green(tmp_path: Path):
    """The guard passes when the documented count equals the fixture roster (#3168)."""

    # Given a fixture with two exemptions and a page claiming two
    root = _tree(tmp_path, a_bot=_reactor_workflow("watched — a bot"),
                 watched=WORKFLOW_OK.replace("a-bot — does one thing", "watched — a bot"))
    _exempt(root, "a-bot — reacts to a run", "watched — a bot")
    _documented_count(root, 2)

    # When  the gate reads the tree
    # Then  no rule (including the new one) reports a violation
    assert cw.findings(root) == [], cw.render(cw.findings(root))
    assert cw.main(["check", "--root", str(root)]) == 0



def test_a_workflow_may_not_watch_its_own_completion(tmp_path: Path):
    """A self-reference re-fires on its own completion — a loop, not a route."""

    # Given a workflow that lists itself
    root = _tree(tmp_path, a_bot=_reactor_workflow("a-bot — reacts to a run"))

    # When  the gate reads it
    keys = _keys(root)

    # Then  the self-reference is reported
    assert "workflow-run-self" in keys


def test_the_repository_roster_matches_the_workflows_on_disk():
    """The repo passes its own gate: each workflow is watched by name or exempted with a reason."""

    # Given this repository
    names = cw.workflow_names(REPO)
    exempt = cw._exemptions(REPO)
    covered = {n for path in cw.workflow_files(REPO)
               for _, listed in cw.workflow_run_lists(path) for n in listed}

    # When  every workflow is looked for in the roster
    unwatched = sorted(n for n in names if n not in covered and n not in exempt)

    # Then  none is left unwatched, and the roster is not empty
    assert covered, "no workflow_run roster was found — the reader is broken, not the repo"
    assert unwatched == []


def test_the_gate_reads_every_yaml_file_not_only_the_workflows(tmp_path: Path):
    """A top-level YAML file is read too — the rule is about every YAML file, not just `.github`."""

    # Given a non-workflow YAML file with an unparseable expression
    root = _tree(tmp_path, a_bot=WORKFLOW_OK, yaml_text="key: \"${{ ... }}\"\n")

    # When  the gate reads the tree
    seen = {str(p.relative_to(root)) for p in cw.yaml_files(root)}

    # Then  the top-level file is in scope and its expression is reported
    assert "a.yml" in seen
    assert "workflow-expression" in _keys(root)


def test_a_duplicate_key_is_refused_by_the_strict_loader():
    """GitHub refuses a file with duplicate keys; PyYAML's default loader hides it (last wins)."""

    # Given a workflow with a key declared twice
    text = "name: dup\nname: again\non:\n  workflow_dispatch:\n"

    # When  it is parsed strictly and loosely
    strict_failed = False
    try:
        yaml.load(text, Loader=_StrictLoader)
    except yaml.constructor.ConstructorError:
        strict_failed = True

    # Then  the strict loader refuses it while the default one silently accepts it
    assert strict_failed, "the strict loader must refuse a duplicate key"
    assert yaml.safe_load(text)["name"] == "again"


def test_every_yaml_file_in_this_repository_parses_with_no_duplicate_keys():
    """The whole point: every YAML file in the repo is parseable and has no duplicate key."""

    # Given this repository
    files = cw.yaml_files(REPO)

    # When  each YAML file is parsed strictly
    problems = []
    for path in files:
        try:
            yaml.load(path.read_text(), Loader=_StrictLoader)
        except yaml.YAMLError as exc:  # noqa: PERF203 - collect every failure
            problems.append((str(path.relative_to(REPO)), str(exc).splitlines()[0]))

    # Then  none of them fails, and the set is not empty
    assert files, "the gate found no YAML file at all — the listing is broken, not the repo"
    assert problems == []


def test_this_repository_passes_its_own_gate():
    """A convention the repo itself violates is not a convention."""

    # Given this repository
    # When  the gate reads it
    items = cw.findings(REPO)

    # Then  it reports no violation
    assert items == [], cw.render(items)


# ---------------------------------------------------------------------------
# manual-only (owner directive 2026-11-08, #2293): a re-added non-dispatch trigger in the
# run-failure-reactor or the fix-bot is a violation.
# ---------------------------------------------------------------------------
def _manual_only_wf(on_extra: str = "") -> str:
    return ("name: fix-bot — repairs a failing PR branch until its checks pass (never merges)\n"
            "on:\n" + on_extra +
            "  workflow_dispatch:\n"
            "    inputs:\n"
            "      pr_number:\n"
            "        description: print the PR to repair\n"
            "        required: false\n"
            "        default: \"\"\n"
            "\n"
            "jobs:\n"
            "  go:\n"
            "    runs-on: ubuntu-latest\n"
            "    steps:\n"
            "      - run: echo hi\n")


def _manual_only_tree(tmp_path: Path, on_extra: str = "") -> Path:
    """A fixture root whose `.github/workflows/fix-bot.yml` is the manual-only workflow under test."""
    root = tmp_path / "repo"
    (root / cw.WORKFLOWS).mkdir(parents=True, exist_ok=True)
    (root / cw.WORKFLOWS / "fix-bot.yml").write_text(_manual_only_wf(on_extra))
    return root


def test_a_manual_only_workflow_regaining_schedule_is_a_violation(tmp_path: Path):
    """Re-adding a `schedule` trigger to a manual-only file fails the gate (#2293)."""

    root = _manual_only_tree(tmp_path, "  schedule:\n    - cron: \"17 * * * *\"\n")

    assert "workflow-manual-only" in _keys(root), _keys(root)


def test_a_manual_only_workflow_regaining_workflow_run_is_a_violation(tmp_path: Path):
    """Re-adding a `workflow_run` trigger to a manual-only file fails the gate (#2293)."""

    root = _manual_only_tree(tmp_path, "  workflow_run:\n    workflows: [\"CI\"]\n    types: [completed]\n")

    assert "workflow-manual-only" in _keys(root), _keys(root)


def test_a_manual_only_workflow_with_no_extra_trigger_is_accepted(tmp_path: Path):
    """A manual-only file with only `workflow_dispatch` passes the manual-only rule."""

    root = _manual_only_tree(tmp_path)

    assert "workflow-manual-only" not in _keys(root), _keys(root)


def test_check_exits_non_zero_on_a_violation_and_zero_on_this_repo(tmp_path: Path):
    """`main(["check"])` is what `ci-unit` gates on."""

    # Given a fixture tree with an unparseable expression
    root = _tree(tmp_path, a_bot="name: bad — refuses\non:\n  workflow_dispatch:\n\njobs:\n  go:\n"
                                 "    runs-on: ubuntu-latest\n    steps:\n      - run: echo \"${{ ... }}\"\n")

    # When  the gate checks the fixture and this repository
    bad = cw.main(["check", "--root", str(root)])
    good = cw.main(["check", "--root", str(REPO)])

    # Then  the violation is non-zero and this tree is zero
    assert bad == 1
    assert good == 0


# ---------------------------------------------------------------------------------------------------
# issue #882: a `uses:` job with a job-level key makes GitHub reject the FILE, and the run then has no
# jobs at all - which every rollup reads as "nothing failed".
def _wf(tmp_path, name: str, body: str):
    d = tmp_path / ".github" / "workflows"
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text(body, encoding="utf-8")
    return tmp_path


def test_a_uses_job_with_a_timeout_is_reported(tmp_path):
    """The measured #882 shape: `uses:` + `timeout-minutes` → the workflow never produces a job."""
    root = _wf(tmp_path, "ci.yml", """
name: ci
on: push
jobs:
  linux:
    timeout-minutes: 150
    uses: ./.github/workflows/pipeline.yml
""")

    items = cw.check_uses_job_keys(root)

    assert [i["key"].split("/")[0] for i in items] == ["uses-job-key"], items
    assert "linux" in items[0]["title"], items[0]
    assert "0 jobs" in items[0]["evidence"], items[0]["evidence"]


def test_a_uses_job_with_only_inputs_is_accepted(tmp_path):
    """The legal shape: `uses:` plus `with:`/`permissions`/`secrets`, and nothing else."""
    root = _wf(tmp_path, "ci.yml", """
name: ci
on: push
jobs:
  linux:
    uses: ./.github/workflows/pipeline.yml
    permissions:
      contents: read
    secrets: inherit
    with:
      runner: ubuntu-latest
""")

    assert cw.check_uses_job_keys(root) == []


def test_a_workflow_with_no_jobs_is_reported(tmp_path):
    """A file that parses to no job can never run — the same invisible failure, one step earlier."""
    root = _wf(tmp_path, "empty.yml", "name: empty\non: push\njobs: {}\n")

    items = cw.check_uses_job_keys(root)

    assert [i["key"].split("/")[0] for i in items] == ["workflow-jobs"], items


def test_every_committed_workflow_has_a_runnable_shape():
    """The tree itself: every workflow parses into at least one job, and no `uses:` job carries a key
    GitHub rejects at load time (the defect that made #882 unapprovable and invisible)."""
    assert cw.check_uses_job_keys(REPO) == []


# ---------------------------------------------------------------------------------------------------
# issue #798: the ordered agent-leg preflight lives in ONE composite action, and a bot workflow that
# inlines it (both `make agent-jev-preflight` and `make agent-shell-keys-check` in its steps) instead
# of calling `.github/actions/agent-leg` is a regression the gate must refuse.
def _leg_workflow(inline: str) -> str:
    return (
        "name: a-leg — does one thing\n"
        "on:\n"
        "  workflow_dispatch:\n"
        "\n"
        "permissions:\n"
        "  contents: read\n"
        "\n"
        "jobs:\n"
        "  go:\n"
        "    runs-on: ubuntu-latest\n"
        "    timeout-minutes: 120\n"
        "    steps:\n"
        "      - run: make agent-image-ref\n"
        + inline
        + "      - uses: ./.github/actions/agent-leg\n"
        "        with:\n"
        "          phase: upload\n"
    )


def test_a_workflow_inlining_both_preflight_make_calls_is_reported(tmp_path):
    """The regression #798 exists to end: a bot leg spelling out both `make` calls by hand."""
    root = _wf(tmp_path, "a-leg.yml", _leg_workflow(
        "      - run: make agent-jev-preflight NERVE_REQUIRE=1\n"
        "      - run: make agent-shell-keys-check AGENT_SHELL_CHECK_KEYS=\"NOUS_API_KEY\"\n"))

    items = cw.check_inline_agent_preflight(root)

    assert [i["key"].split("/")[0] for i in items] == ["workflow-inline-agent-leg"], items
    assert ".github/actions/agent-leg" in items[0]["evidence"], items[0]
    # `make check-workflows` must exit non-zero on it
    assert cw.main(["check", "--root", str(root)]) == 1


def test_a_workflow_calling_the_composite_action_is_accepted(tmp_path):
    """The migrated shape: the leg calls the composite action for its preflight and upload."""
    root = _wf(tmp_path, "a-leg.yml", _leg_workflow(""))

    assert cw.check_inline_agent_preflight(root) == []
    assert cw.main(["check", "--root", str(root)]) == 0


def test_a_lone_single_preflight_call_is_not_the_block(tmp_path):
    """One of the two alone is a different control (engine-bump's JEV report, search-smoke /
    issue-dedupe's lone shell-keys proof), not the preflight block #798 reddens."""
    root = _wf(tmp_path, "a-leg.yml", _leg_workflow(
        "      - run: make agent-shell-keys-check AGENT_SHELL_CHECK_KEYS=FIRECRAWL_API_KEY\n"))

    assert cw.check_inline_agent_preflight(root) == []


def test_every_migrated_agent_leg_calls_the_composite_action():
    """The tree itself: after the migration, no `.github/workflows/*.yml` inlines the full
    agent-leg preflight (both make calls); they call `.github/actions/agent-leg` instead."""
    assert cw.check_inline_agent_preflight(REPO) == []
    for name in ("fix-bot.yml", "issue-bot.yml", "issue-refiner.yml", "rebase-bot.yml",
                 "architecture-bot.yml", "registry-sync-review.yml"):
        text = (REPO / cw.WORKFLOWS / name).read_text()
        assert "./.github/actions/agent-leg" in text, f"{name} no longer calls the agent-leg action"


# ---------------------------------------------------------------------------------------------------
# issue #2317: a job of a schedule-triggered workflow must declare `timeout-minutes`, or a hang
# inherits GitHub's 360-minute default.
def test_a_scheduled_job_with_no_timeout_is_reported(tmp_path):
    """The exact defect: a `schedule` workflow whose job declares no ceiling."""
    root = _wf(tmp_path, "jobrunner.yml", """
name: jobrunner
on:
  schedule:
    - cron: "17 3 * * *"
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
""")

    items = cw.check_scheduled_job_timeouts(root)

    assert [i["key"].split("/")[0] for i in items] == ["workflow-scheduled-timeout"], items
    assert "engine-bump" not in " ".join(i["evidence"] for i in items), items[0]["evidence"]


def test_a_scheduled_job_with_a_timeout_is_accepted(tmp_path):
    """The fixed shape: a `schedule` job with a `timeout-minutes` ceiling passes."""
    root = _wf(tmp_path, "jobrunner.yml", """
name: jobrunner
on:
  schedule:
    - cron: "17 3 * * *"
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - run: echo hi
""")

    assert cw.check_scheduled_job_timeouts(root) == []


def test_a_non_scheduled_workflow_is_out_of_scope(tmp_path):
    """Only `schedule`-triggered workflows are netted; a dispatch-only workflow with an unbounded
    bare job is the pipeline/timeout suite's concern, not this rule's (#2317)."""
    root = _wf(tmp_path, "manual.yml", """
name: manual
on:
  workflow_dispatch:
jobs:
  run:
    runs-on: ubuntu-latest
    steps:
      - run: echo hi
""")

    assert cw.check_scheduled_job_timeouts(root) == []


def test_a_scheduled_uses_job_is_skipped(tmp_path):
    """A `uses:` caller cannot carry a `timeout-minutes` (GitHub rejects the file, #882), so a
    scheduled workflow that delegates to a reusable one must not be flagged for a ceiling it cannot
    hold — the ceiling belongs inside the called workflow."""
    root = _wf(tmp_path, "caller.yml", """
name: caller
on:
  schedule:
    - cron: "17 3 * * *"
jobs:
  delegate:
    uses: ./.github/workflows/pipeline.yml
""")

    assert cw.check_scheduled_job_timeouts(root) == []


def test_every_scheduled_job_in_this_repository_declares_a_ceiling():
    """The tree itself: after #2317 every job of a schedule-triggered workflow carries a
    `timeout-minutes`, so a future edit that drops one (or adds a new unbounded scheduled job) reds
    `make check-workflows`."""
    assert cw.check_scheduled_job_timeouts(REPO) == [], cw.render(cw.findings(REPO))



# ---------------------------------------------------------------------------
# issue #5892: a ceiling that EXISTS but is too small still strands the lane.
# Measured: run 47270596227 died at the 60-minute bound of the daily security-scan `scan` job with
# `make security-issues` in progress and reconcile/bumps/SARIF/SBOM/verdict never reached.
def _scan_workflow(tmp_path, ceiling: str) -> Path:
    return _wf(tmp_path, "security-scan.yml", f"""
name: security-scan
on:
  schedule:
    - cron: "5 4 * * *"
jobs:
  guard:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - run: echo guard
  scan:
    needs: [guard]
    runs-on: ubuntu-latest
    timeout-minutes: {ceiling}
    steps:
      - run: echo scan
""")


def test_a_scan_ceiling_under_the_measured_bound_is_reported(tmp_path):
    """The exact defect: the daily scan declares a ceiling, and it is the 60 minutes that killed
    run 47270596227 mid-filing."""
    items = cw.check_security_scan_ceiling(_scan_workflow(tmp_path, "60"))

    assert [i["key"].split("/")[0] for i in items] == ["workflow-scan-ceiling"], items
    assert "60" in items[0]["title"] and "120" in items[0]["evidence"], items[0]


def test_a_scan_ceiling_at_the_measured_bound_is_accepted(tmp_path):
    """The fixed shape: the ceiling the measured work needs passes."""
    assert cw.check_security_scan_ceiling(_scan_workflow(tmp_path, "120")) == []


def test_a_scan_job_with_no_ceiling_at_all_is_still_reported(tmp_path):
    """No ceiling is a violation of both this rule and #2317; the ceiling rule names it too so the
    lane is never unbounded."""
    root = _wf(tmp_path, "security-scan.yml", """
name: security-scan
on:
  schedule:
    - cron: "5 4 * * *"
jobs:
  scan:
    runs-on: ubuntu-latest
    steps:
      - run: echo scan
""")

    items = cw.check_security_scan_ceiling(root)
    assert len(items) == 1 and "no timeout-minutes" in items[0]["title"], items


def test_the_shipped_scan_lane_carries_the_measured_ceiling():
    """The tree itself: the daily scan's ceiling is the measured 120 minutes, and an edit that
    lowers it back to 60 reds `make check-workflows` (issue #5892)."""
    assert cw.check_security_scan_ceiling(REPO) == [], cw.render(cw.findings(REPO))


def test_a_scan_ceiling_claim_is_in_the_ok_render():
    """The rule is stated in the gate's own OK line, so a reader learns the bound from the gate."""
    text = cw.render(cw.findings(REPO))
    assert "120-minute ceiling (#5892)" in text, text[-400:]


# ---------------------------------------------------------------------------
# issue #5887: a live battery must measure the head it landed on, never cancel a run in flight.


def _battery_root(tmp_path, group: str, cancel: str = "false",
                  batteries: tuple[str, ...] = ("registry-liveness.yml",)):
    """A tree whose only live battery is the workflow under test, plus the roster file the
    validator derives the battery list from (issue #5887)."""
    root = _wf(tmp_path, "registry-liveness.yml", f"""
name: registry-liveness
on:
  push:
    branches: [main]
concurrency:
  group: {group}
  cancel-in-progress: {cancel}
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - run: echo hi
""")
    scripts = root / "scripts"
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / "post_merge_live_check.py").write_text(
        "BATTERIES = (" + ", ".join(f'"{b}"' for b in batteries) + ")\n", encoding="utf-8")
    return root


def test_a_battery_with_a_bare_shared_group_is_reported(tmp_path):
    """The exact defect (#5887): one shared group means a queued landing run is cancelled when a
    newer run in the group is created, so the landing head has no battery measurement of its own."""
    root = _battery_root(tmp_path, "registry-liveness")

    items = cw.check_battery_concurrency(root)

    assert [i["key"].split("/")[0] for i in items] == ["battery-concurrency"], items
    assert "bare shared group" in items[0]["title"], items[0]
    assert "47310773975" in items[0]["evidence"], items[0]["evidence"]


def test_a_battery_keyed_to_its_head_or_run_is_accepted(tmp_path):
    """The fix shape: a group keyed to the head (push) or the run (schedule) measures every landing."""
    root = _battery_root(
        tmp_path, "${{ github.event_name == 'push' && github.sha || github.run_id }}")

    assert cw.check_battery_concurrency(root) == []


def test_a_battery_that_cancels_an_in_progress_run_is_reported(tmp_path):
    """Even keyed, `cancel-in-progress: true` kills a measurement in flight — the #275 rule says a
    bot never cancels an in-progress run."""
    root = _battery_root(tmp_path, "registry-liveness-${{ github.sha }}", cancel="true")

    items = cw.check_battery_concurrency(root)

    assert len(items) == 1 and "cancel-in-progress: true" in items[0]["title"], items


def test_the_battery_rule_follows_the_landing_checker_roster(tmp_path):
    """The roster is derived, not a literal list: a battery added to the landing checker is judged
    by the same rule with no edit to the validator (#3165's derived-roster precedent, #5887)."""
    root = _battery_root(tmp_path, "registry-liveness-${{ github.sha }}",
                        batteries=("registry-liveness.yml", "nightly-probe.yml"))
    (root / ".github" / "workflows" / "nightly-probe.yml").write_text("""
name: nightly-probe
on:
  schedule:
    - cron: "41 4 * * *"
concurrency:
  group: nightly-probe
  cancel-in-progress: false
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - run: echo hi
""", encoding="utf-8")

    items = cw.check_battery_concurrency(root)

    assert len(items) == 1 and items[0]["where"] == f"{cw.WORKFLOWS}/nightly-probe.yml", items


def test_every_live_battery_in_this_repository_measures_its_own_head():
    """The tree itself: the two batteries the landing checker reads are keyed per head/run."""
    assert cw.check_battery_concurrency(REPO) == [], cw.render(cw.findings(REPO))


def test_the_shipped_bad_cron_is_a_violation(tmp_path):
    """The exact defect (issue #2472): `1 6 * * 15` puts 15 in the DAY-OF-WEEK field (max 7) and
    GitHub refuses the whole file — every event then ghosts a 0-job `startup_failure` run named for
    the file PATH (186 measured), while PyYAML accepts it. GitHub's own dispatch call answered
    `422 failed to parse workflow: invalid cron attribute "1 6 * * 15"`."""
    root = _wf(tmp_path, "refresh.yml", """
name: a-refresh
on:
  schedule:
    - cron: "1 6 * * 15"
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - run: echo hi
""")

    items = cw.check_scheduled_crons(root)

    assert [i["key"].split("/")[0] for i in items] == ["workflow-cron"], items
    assert "1 6 * * 15" in items[0]["title"], items[0]
    assert items[0]["where"] == f"{cw.WORKFLOWS}/refresh.yml", items[0]


def test_the_intended_monthly_cron_is_accepted(tmp_path):
    """The fix shape: `17 6 15 * *` (06:17 UTC on the 15th) is the same intent in the field GitHub
    actually reads, and passes the rule — the free odd minute, because minute 1 is already owned
    daily by registry-liveness and the slot test ignores the hour (#275)."""
    root = _wf(tmp_path, "refresh.yml", """
name: a-refresh
on:
  schedule:
    - cron: "17 6 15 * *"
jobs:
  run:
    runs-on: ubuntu-latest
    timeout-minutes: 30
    steps:
      - run: echo hi
""")

    assert cw.check_scheduled_crons(root) == []


def test_githubs_whole_cron_grammar_is_accepted_or_rejected():
    """Every entry form GitHub's `on.schedule` table documents is accepted, and every classic
    out-of-bounds / wrong-field-count value is rejected. Day-of-week names are valid only in the
    day-of-week field."""
    for cron in ["1 6 15 * *", "47 */6 * * *", "3,33 * * * *", "19 */2 * * 0,2,3,4,5,6",
                 "53 6 * * 1", "1-5 * * * MON-FRI", "0 0 1 1 *", "25,57 * * * *",
                 "15,45 * * * *", "5 4 * * *"]:
        assert cw.cron_ok(cron), cron
    for cron in ["1 6 * * 15", "60 6 * * *", "1 24 * * *", "1 6 32 * *", "1 6 * 13 *",
                 "1 6 * *", "1 6 * * 15 2", "1 6 * * FOO", "SUN 0 * * SUN", "1 6 * * 8"]:
        assert not cw.cron_ok(cron), cron


def test_every_cron_in_this_repository_fits_githubs_grammar():
    """The tree itself: after #2472 every `- cron:` this repo ships must parse under the SAME
    grammar GitHub uses — a future edit that writes an out-of-grammar cron (or re-ships the 15th
    in the day-of-week field) reds `make check-workflows` instead of ghost-firing on every event."""
    assert cw.check_scheduled_crons(REPO) == [], cw.render(cw.findings(REPO))


# ---- full-ruleset actionlint step (issue #329) ---------------------------------------------
# `check-workflows` held the gate on the class of defect GitHub REJECTS. #329 fixed every live
# shellcheck finding, kept the one load-bearing actionlint finding (`concurrency.queue: max` in
# engine-bump.yml, issue #2294) documented, and chained a full-ruleset actionlint step onto the
# gate so the class cannot re-accumulate. The unit suite has no docker inside the test image, so
# these tests pin the WIRING — chain, digest pin, single narrow ignore — the same way
# `check-gitleaks-pin` pins that gate's image; the tree-wide finding sweep itself is the chained
# step's job in `make check-workflows`.

GATES_MK = (REPO / "mk" / "gates.mk").read_text(encoding="utf-8")
MAKEFILE = (REPO / "Makefile").read_text(encoding="utf-8")


def _recipe(text: str, target: str) -> str:
    """The tab-indented recipe of `target` in a make file (empty if the target has none)."""
    out: list[str] = []
    seen = False
    for line in text.splitlines():
        if line.startswith(f"{target}:"):
            seen = True
            continue
        if seen:
            if line.startswith("\t"):
                out.append(line)
            else:
                break
    return "\n".join(out)


def test_check_workflows_chains_the_full_ruleset_actionlint_step():
    """`make check-workflows` must run the expression parse AND the actionlint full ruleset.
    Dropping the chained line re-opens the #329 hole: shellcheck findings inside accepted files."""
    chain = _recipe(GATES_MK, "check-workflows")
    assert "python3 scripts/check_workflows.py check" in chain, chain
    assert "+$(MAKE) --no-print-directory check-workflows-shellcheck" in chain, chain
    step = _recipe(GATES_MK, "check-workflows-shellcheck")
    assert "$(ACTIONLINT_RUN)" in step, step
    assert "check-workflows check-workflows-shellcheck" in MAKEFILE, ".PHONY lost the step"


def test_the_actionlint_reference_is_a_digest_pin_like_every_other_gate_image():
    """Same discipline as GITLEAKS_IMAGE (#2235): a gate image is referenced by digest, never by
    a mutable tag — a retagged `latest` can turn the gate itself into the supply chain."""
    pin = re.search(r"^ACTIONLINT_IMAGE\s*:=\s*rhysd/actionlint@sha256:[0-9a-f]{64}\s*$",
                    MAKEFILE, re.M)
    assert pin, "ACTIONLINT_IMAGE is not a rhysd/actionlint@sha256:<64hex> digest pin"
    run = re.search(r"^ACTIONLINT_RUN\s*:=.*\$\(ACTIONLINT_IMAGE\)", MAKEFILE, re.M)
    assert run, "ACTIONLINT_RUN does not run the pinned image"
    assert "ACTIONLINT_IMAGE:latest" not in MAKEFILE


def test_actionlint_ignore_carries_only_the_queue_key_rule():
    """The documented exception is EXACTLY one regex, the queue-key message. A second ignore
    pattern is a silent gate weakening — this test is what forces it to be a filed decision."""
    ignore = re.search(r'^ACTIONLINT_IGNORE\s*:=\s*(.+?)\s*$', MAKEFILE, re.M)
    assert ignore, "ACTIONLINT_IGNORE is not declared"
    assert ignore.group(1) == 'unexpected key "queue" for "concurrency" section', ignore.group(1)
    step = _recipe(GATES_MK, "check-workflows-shellcheck")
    assert step.count("-ignore") == 1, step
    assert "$(ACTIONLINT_IGNORE)" in step, step


def test_the_load_bearing_queue_key_survives_the_cleanup():
    """#2294: `queue: max` on engine-build's concurrency is what stopped cancelled producers.
    A 'make actionlint quiet' edit that deletes it would pass every other gate; this pins it."""
    eb = (REPO / ".github" / "workflows" / "engine-build.yml").read_text(encoding="utf-8")
    assert re.search(r"^concurrency:\n(?:[^\n]*\n)*?\s{2}queue: max(?:\s*#.*)?$", eb, re.M), eb


_JOB_TOKEN_LOGIN = """
name: x
on: workflow_dispatch
jobs:
  p:
    runs-on: ubuntu-latest
    steps:
      - run: echo "${{ secrets.GITHUB_TOKEN }}" | docker login ghcr.io -u "${{ github.actor }}" --password-stdin
"""
_PAT_LOGIN = _JOB_TOKEN_LOGIN.replace("secrets.GITHUB_TOKEN", "secrets.BUMP_TOKEN")
_ENV_LOGIN = """
name: x
on: workflow_dispatch
jobs:
  p:
    runs-on: ubuntu-latest
    steps:
      - env:
          GHCR_LOGIN_TOKEN: "${{ secrets.GITHUB_TOKEN }}"
        run: |
          echo "$GHCR_LOGIN_TOKEN" | docker login ghcr.io -u me --password-stdin
"""


def test_a_publish_leg_on_the_job_token_is_a_violation(tmp_path):
    """A GHCR login with the Actions job token reds the gate (issue #6564)."""

    # Given a workflow that logs in to GHCR with secrets.GITHUB_TOKEN, directly and through an env var
    root = _tree(tmp_path, direct=_JOB_TOKEN_LOGIN, viaenv=_ENV_LOGIN)

    # When the credential gate reads it
    items = cw.check_ghcr_publish_credential(root)

    # Then both legs are findings naming the secret they use
    assert sorted(i["key"] for i in items) == ["ghcr-credential/direct.yml", "ghcr-credential/viaenv.yml"]
    assert all("GITHUB_TOKEN" in i["title"] for i in items), items


def test_a_leg_on_the_owner_pat_passes(tmp_path):
    """The owner PAT is the one accepted publish credential."""

    # Given a workflow logging in with secrets.BUMP_TOKEN
    root = _tree(tmp_path, ok=_PAT_LOGIN)

    # When the gate reads it
    # Then it has no finding
    assert cw.check_ghcr_publish_credential(root) == []


def test_a_recorded_exemption_passes_and_a_stale_one_fails(tmp_path, monkeypatch):
    """An exemption names its reason, and goes red once its workflow already uses the PAT."""

    # Given ci.yml-style exemption on the job token, and another exempt workflow already on the PAT
    monkeypatch.setattr(cw, "GHCR_JOB_TOKEN_EXEMPT", {"jt.yml": "why", "pat.yml": "why"})
    root = _tree(tmp_path, jt=_JOB_TOKEN_LOGIN, pat=_PAT_LOGIN)

    # When the gate reads them
    items = cw.check_ghcr_publish_credential(root)

    # Then only the stale exemption is reported
    assert [i["key"] for i in items] == ["ghcr-credential-exemption/pat.yml"], items


def test_every_ghcr_login_in_this_repository_is_the_owner_pat_or_recorded():
    """The shipped tree: every GHCR login is on the PAT or a recorded exemption (issue #6564)."""

    # Given the committed workflows
    # When the gate reads them
    items = cw.check_ghcr_publish_credential()

    # Then it is clean, and the three lanes of the issue log in with the PAT
    assert items == [], items
    pat = {n for n, _l, c in cw.ghcr_credentials() if c == "BUMP_TOKEN"}
    assert {"publish-agent-image.yml", "engine-build.yml", "registry-liveness.yml"} <= pat

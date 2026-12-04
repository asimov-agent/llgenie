#!/usr/bin/env python3
"""A bot's write uses the credential that can make it (issue #412, #3165).

Two bot legs were red or dead for a credential reason, not a code reason:

* `issue-refiner` (every scheduled run): its claim comment was refused —
  `GraphQL: Resource not accessible by personal access token (addComment)`.
* `fix-bot`'s sweep: `gh workflow run` was refused —
  `HTTP 403: Resource not accessible by personal access token .../dispatches`.

Both steps were handed `secrets.BUMP_TOKEN`, an owner PAT scoped for pushing a branch and opening a PR,
while the job's own `permissions:` block already granted the write they needed (`issues: write`,
`actions: write`). `github.token` is scoped to this repository and those permissions; the PAT is not.

These tests lock the split that must hold:
  * a step that WRITES an issue/PR comment, a label, or dispatches a workflow -> `github.token`,
    and its workflow/job must declare the write it uses;
  * a step that PUSHES a branch -> the owner PAT (a `GITHUB_TOKEN` push does not re-trigger CI).

Until #3165 the write-scope half of that contract was checked against a literal six-entry roster,
so a new issue-writing leg that reached `gh` through a make target was invisible: `rebase-bot.yml`'s
`make rebase-sweep-record` step posted with `github.token` but declared no `issues: write`, and eight
main-head runs red on `addComment` (#3163, run 46211597019, job 141186358864). The roster below is
now DERIVED from the tree: every workflow step that runs an issue-writing `gh` command directly, or
calls a make target whose recipe issues one (following the scripts the recipe runs), is judged for
the `issues: write` scope at job or workflow level. The set is a subset check — a new writer is
judged automatically, so no exact membership list can go stale.
"""
from __future__ import annotations

import ast
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
WF = REPO / ".github" / "workflows"
TOKEN = "${{ github.token }}"
AMBIENT = "<ambient>"
WRITE_VERBS = frozenset({"comment", "create", "edit", "close", "reopen", "label"})
ALLOWED_SECRETS = frozenset({"BUMP_TOKEN", "GITHUB_TOKEN"})

# A `gh issue <verb>` in shell text (workflow `run:`, a make recipe, or a .sh helper).
CLI_ISSUE_WRITE = re.compile(r"\bgh\s+issue\s+(?:" + "|".join(sorted(WRITE_VERBS)) + r")\b")
MAKE_CALL = re.compile(r"\bmake\s+([A-Za-z0-9][\w.-]*)\b")
SCRIPT_CALL = re.compile(r"(?:python3?|bash|sh)\s+(scripts/[\w./-]+\.(?:py|sh))")

DISPATCH_STEPS = [
    # fix-bot's own sweep job was removed with its schedule+workflow_run triggers (#2293): a "fix-bot
    # dispatches fix-bot" step no longer exists. The reactor still dispatches the fix-bot (its entry
    # below), and the fix-bot itself never self-dispatches anymore.
    ("run-failure-reactor.yml", "make run-failure-reactor", "actions"),
]

#: issue #5877: a step that comments on a PULL REQUEST needs `pull-requests: write`. `gh issue
#: comment <pr>` reaches the pull request through GraphQL `addComment` on the pull-request node, so
#: `issues: write` on its own is not enough — the stalled-job watchdog's cancel landed and its
#: comment was refused for exactly that reason (run `47298775344`, job `monitor`, target PR #5048).
PR_COMMENT_STEPS = [
    ("zero-job-pending.yml", "make check-stalled-jobs", "pull-requests"),
]

#: issue #5883: a step that READS through `gh` needs a credential too. The auto-merge landing's closure
#: half ran `make verify-closure` with only REPO and PR in its env and `gh` had no token: run 47309031061
#: (job `merge`, step 10 of 11, 2026-12-04T09:42:55Z, merged PR #5872) died on `gh: To use GitHub CLI in
#: a GitHub Actions workflow, set the GH_TOKEN environment variable`. A step that reaches `gh` through a
#: make target is judged for a declared token, derived from the target's own recipe.
GH_READ_STEPS = [
    ("auto-merge.yml", "make verify-closure"),
]

GH_IN_SHELL = re.compile(r"\bgh\s+(pr|issue|api|run|workflow|search|label)\b")
#: a script that builds the argv itself (`_gh(gh, ["pr", "view", ...])`, `subprocess.run(["gh", ...])`)
GH_IN_PY = re.compile(r"""["']gh["']""")


def _recipe_reaches_gh(target: str, recipes: dict[str, str], seen: frozenset[str] = frozenset()) -> bool:
    """Does this make target's recipe (or a script it runs) actually invoke `gh`?"""
    if target in seen or target not in recipes:
        return False
    seen = seen | {target}
    text = recipes[target]
    if GH_IN_SHELL.search(text):
        return True
    for script in SCRIPT_CALL.findall(text):
        path = REPO / script
        if path.exists() and (GH_IN_SHELL.search(path.read_text()) or GH_IN_PY.search(path.read_text())):
            return True
    return any(_recipe_reaches_gh(sub, recipes, seen) for sub in MAKE_CALL.findall(text))


@dataclass(frozen=True)
class Writer:
    workflow: str
    job_name: str
    job: dict
    step: dict
    sources: tuple[str, ...]  # "<direct>" or the make target(s) that reach the write


def workflow(name: str, root: Path = REPO) -> dict:
    return yaml.safe_load((root / ".github" / "workflows" / name).read_text())


def steps_of(wf: dict) -> list[tuple[str, dict, dict]]:
    """(job name, job, step) for every step in the workflow."""
    out = []
    for job_name, job in (wf.get("jobs") or {}).items():
        for step in job.get("steps") or []:
            out.append((job_name, job, step))
    return out


def find_step(name: str, phrase: str, root: Path = REPO):
    for job_name, job, step in steps_of(workflow(name, root)):
        if phrase in (step.get("run") or "") or phrase in (step.get("name") or ""):
            return job_name, job, step
    raise AssertionError(f"{name}: no step mentions {phrase!r}")


def permission(job: dict, wf: dict, key: str) -> str:
    job_perm = ((job.get("permissions") or {}).get(key))
    wf_perm = ((wf.get("permissions") or {}).get(key))
    return job_perm or wf_perm or "none"


def shell_writes(text: str) -> bool:
    """A real `gh issue <verb>` call, ignoring shell comments and docstrings."""
    return any(CLI_ISSUE_WRITE.search(line.split("#", 1)[0]) for line in text.splitlines())


def _string_args(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Tuple)):
        out: list[str] = []
        for item in node.elts:
            out.extend(_string_args(item))
        return out
    return []


def python_writes(text: str) -> bool:
    """A `_gh(gh, ["issue", "comment", ...])` / `run_gh(["issue", "create", ...])` call site.

    Parsing with `ast` is deliberate: a docstring that merely mentions `gh issue comment` is NOT a
    write, and a regex over raw source would flag the checker scripts that describe the class.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return shell_writes(text)
    for node in ast.walk(tree):
        # A call site (either the gh argv or `["issue", "comment"]` as one argument).
        if isinstance(node, ast.Call):
            args: list[str] = []
            for a in node.args:
                args.extend(_string_args(a))
            if any(args[i] == "issue" and args[i + 1] in WRITE_VERBS for i in range(len(args) - 1)):
                return True
            if any(shell_writes(a) for a in args):
                return True
        # Some callers build the argv first (`cmd = ["issue", "create", ...]`, #3165: the
        # reactor's issue arm). That assignment is as much a write as an inline call.
        if isinstance(node, ast.Assign) or (isinstance(node, ast.AnnAssign) and node.value is not None):
            argv = _string_args(node.value)
            if any(argv[i] == "issue" and argv[i + 1] in WRITE_VERBS for i in range(len(argv) - 1)):
                return True
    return False


def make_recipes(root: Path) -> dict[str, str]:
    """Target -> joined recipe text (line continuations folded) from the Makefile and mk/*.mk."""
    files = [root / "Makefile", *sorted((root / "mk").glob("*.mk"))]
    recipes: dict[str, str] = {}
    for f in files:
        if not f.exists():
            continue
        lines = f.read_text().splitlines()
        i = 0
        while i < len(lines):
            m = re.match(r"^([A-Za-z0-9][\w.-]*)\s*:(?!=)", lines[i])
            if not m:
                i += 1
                continue
            body, j = [], i + 1
            while j < len(lines) and (lines[j].startswith("\t") or not lines[j].strip()):
                if lines[j].startswith("\t"):
                    body.append(lines[j].lstrip("\t"))
                j += 1
            recipes[m.group(1)] = " ".join(body).replace("\\", " ")
            i = j
    return recipes


def discover_issue_writers(root: Path = REPO) -> list[Writer]:
    """Every workflow step that issues an issue write, directly or through a make target."""
    recipes = make_recipes(root)
    script_cache: dict[Path, bool] = {}

    def script_writes(rel: str) -> bool:
        p = root / rel
        if p not in script_cache:
            script_cache[p] = (python_writes(p.read_text()) if p.suffix == ".py"
                               else shell_writes(p.read_text())) if p.exists() else False
        return script_cache[p]

    def recipe_writes(target: str, seen: frozenset[str] = frozenset()) -> bool:
        if target in seen or target not in recipes:
            return False
        seen = seen | {target}
        text = recipes[target]
        if shell_writes(text):
            return True
        if any(script_writes(sc) for sc in SCRIPT_CALL.findall(text)):
            return True
        return any(recipe_writes(sub, seen) for sub in MAKE_CALL.findall(text))

    found: list[Writer] = []
    for path in sorted((root / ".github" / "workflows").glob("*.yml")):
        wf = yaml.safe_load(path.read_text())
        for job_name, job, step in steps_of(wf):
            run = step.get("run") or ""
            sources = []
            if shell_writes(run):
                sources.append("<direct>")
            sources += [t for t in dict.fromkeys(MAKE_CALL.findall(run)) if recipe_writes(t)]
            if sources:
                found.append(Writer(path.name, job_name, job, step, tuple(sources)))
    return found


def effective_token(w: Writer, wf: dict | None = None) -> str:
    if wf is None:
        wf = workflow(w.workflow)
    return (((w.step.get("env") or {}).get("GH_TOKEN")
             or (w.job.get("env") or {}).get("GH_TOKEN")
             or (wf.get("env") or {}).get("GH_TOKEN") or AMBIENT))


def describe(w: Writer) -> str:
    return (f"{w.workflow}:{w.job_name} step {w.step.get('name') or '<unnamed>'!r} "
            f"via {', '.join(w.sources)}")


def _find_writer(name: str, source: str) -> Writer:
    matches = [w for w in discover_issue_writers() if w.workflow == name and source in w.sources]
    assert matches, f"{name}: no derived issue writer via {source!r}"
    return matches[0]


def test_every_issue_writing_step_has_the_permission_it_uses():
    """Every DERIVED issue writer must declare `issues: write` at job or workflow level.

    A green gate is not proof a writing leg can write unless the roster is derived from the tree:
    rebase-bot's `make rebase-sweep-record` reached `gh issue comment` but was never in the old
    six-step list, so its missing scope passed CI and reddened eight runs (#3163, #3165).
    """
    writers = discover_issue_writers()
    assert writers, "no issue writer discovered — the check would pass vacuously"

    # A SUBSET check: the five legs already green at the measured sha plus the rebase-bot sweep
    # recorder must be judged. New writers are discovered automatically, never listed here.
    known = {"issue-bot.yml", "issue-refiner.yml", "queued-alarm.yml", "run-failure-reactor.yml",
             "registry-liveness.yml", "rebase-bot.yml"}
    missing = known - {w.workflow for w in writers}
    assert not missing, f"the derived roster lost known issue-writing legs: {sorted(missing)}"

    for w in writers:
        granted = permission(w.job, workflow(w.workflow), "issues")
        assert granted == "write", (
            f"{describe(w)} needs `issues: write`, has {granted!r} (#3163/#3165)"
        )

    for name, phrase, need in DISPATCH_STEPS:
        job_name, job, _step = find_step(name, phrase)
        granted = permission(job, workflow(name), need)
        assert granted == "write", (
            f"{name}:{job_name} needs `{need}: write` for {phrase!r}, has {granted!r}"
        )


def test_every_issue_writer_uses_an_allowlisted_credential():
    """No new secret and no widened token: keep the #412 / #2954 / #724 token seams as they are.

    The repo-token legs use `github.token`; the documented PAT legs keep `BUMP_TOKEN` or
    `secrets.GITHUB_TOKEN` (a separate seam owned by those issues). What this derived check adds is
    that no writer introduces an UNKNOWN secret — the gate must not quietly depend on a credential
    nobody declared. The write scope itself is judged for every writer by the test above.
    """
    for w in discover_issue_writers():
        token = effective_token(w)
        refs = set(re.findall(r"secrets\.([A-Za-z0-9_]+)", token))
        assert token in (TOKEN, "${{ secrets.GITHUB_TOKEN }}", AMBIENT) or refs <= ALLOWED_SECRETS, (
            f"{describe(w)} uses an undeclared credential {token!r}; no new secret or widened token"
        )


def test_the_rebase_sweep_recorder_uses_the_repo_token():
    """The measured instance (#3163) is discovered by target, not by a hand-written roster row."""
    w = _find_writer("rebase-bot.yml", "rebase-sweep-record")
    assert effective_token(w) == TOKEN, (
        f"{describe(w)} is handed {effective_token(w)!r}; an issue write through the job token "
        f"needs {TOKEN} (#412/#3165)"
    )


def _fixture_root(tmp_path: Path) -> Path:
    root = tmp_path / "tree"
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / "mk").mkdir()
    (root / "scripts").mkdir()
    (root / "Makefile").write_text("# fixture\n")
    return root


def _scope(text: str, present: bool) -> str:
    has = re.search(r"^\s*issues:\s*write\s*$", text, re.M) is not None
    if present and not has:
        return text.replace("permissions:\n", "permissions:\n  issues: write\n", 1)
    if not present and has:
        return re.sub(r"^[ \t]*issues:\s*write\s*\n", "", text, flags=re.M)
    return text


def _violations(root: Path) -> list[str]:
    out = []
    for w in discover_issue_writers(root):
        if permission(w.job, workflow(w.workflow, root), "issues") != "write":
            out.append(describe(w))
    return out


def test_negative_control_a_direct_issue_writer_without_scope_is_named(tmp_path):
    """A workflow writing an issue with no `issues: write` fails; restoring it passes."""
    root = _fixture_root(tmp_path)
    wf = ("name: Probe\npermissions:\n  contents: read\njobs:\n  probe:\n"
          "    runs-on: ubuntu-latest\n    steps:\n"
          "      - name: post\n        env:\n          GH_TOKEN: ${{ github.token }}\n"
          "        run: gh issue comment 1 --body hi\n")
    (root / ".github" / "workflows" / "probe.yml").write_text(_scope(wf, False))
    bad = _violations(root)
    assert bad and "probe.yml" in bad[0] and "probe" in bad[0] and "post" in bad[0], bad
    (root / ".github" / "workflows" / "probe.yml").write_text(_scope(wf, True))
    assert _violations(root) == [], "the positive control must be green with the scope restored"


def test_negative_control_the_rebase_sweep_recorder_without_scope_is_named(tmp_path):
    """The measured rebase-bot case: drop its write scope -> red; restore -> green.

    Both halves are built explicitly from the current tree, so the control keeps proving the class
    after PR #3164 lands and `rebase-bot.yml` itself gains `issues: write`.
    """
    root = _fixture_root(tmp_path)
    source = REPO / ".github" / "workflows" / "rebase-bot.yml"
    original = source.read_text()
    (root / ".github" / "workflows" / "rebase-bot.yml").write_text(_scope(original, False))
    for name in ("Makefile",):
        shutil.copy2(REPO / name, root / name)
    for mk in (REPO / "mk").glob("*.mk"):
        shutil.copy2(mk, root / "mk" / mk.name)
    shutil.copy2(REPO / "scripts" / "rebase_sweep_record.py",
                 root / "scripts" / "rebase_sweep_record.py")

    bad = _violations(root)
    assert any("rebase-bot.yml" in v and "rebase-sweep-record" in v for v in bad), bad
    (root / ".github" / "workflows" / "rebase-bot.yml").write_text(_scope(original, True))
    assert _violations(root) == [], "the current declaration must green the derived gate"


def test_a_pr_commenting_step_declares_the_pull_requests_scope():
    """Given a workflow step whose make target comments on a PULL REQUEST (issue #5877),
    When its effective permissions are read, Then `pull-requests` is declared `write`.

    Then: `tests/test_bot_write_tokens.py::test_a_pr_commenting_step_declares_the_pull_requests_scope`
    maps to the spec's "The scope is declared" scenario. `issues: write` is NOT enough: `gh issue
    comment <pr>` reaches the pull request through GraphQL `addComment` on the pull-request node,
    which is exactly how run `47298775344` lost its stalled-job comment.
    """
    for wf_name, phrase, need in PR_COMMENT_STEPS:
        job_name, job, step = find_step(wf_name, phrase)
        granted = permission(job, workflow(wf_name), need)
        assert granted == "write", (
            f"{wf_name}:{job_name} step {step.get('name')!r} comments on a pull request but "
            f"its permissions grant {need}: {granted!r} (issue #5877)"
        )
        assert effective_token(Writer(wf_name, job_name, job, step, ("<direct>",))) == TOKEN, (
            f"{wf_name}:{job_name} comments on a pull request without the repo-scoped token"
        )


def test_a_pr_commenting_step_without_the_scope_is_caught(tmp_path):
    """Given the stalled-jobs step with `pull-requests` stripped from its workflow,
    When the assertion runs on that copy, Then it is named as missing the scope.

    Then: `tests/test_bot_write_tokens.py::test_a_pr_commenting_step_without_the_scope_is_caught`
    maps to the spec's "The stalled-job watchdog has no pull-requests scope" scenario — and it keeps
    the trap visible: `issues: write` is still granted in the stripped copy, which is what made the
    original lane look correctly scoped.
    """
    wf_name, phrase, need = PR_COMMENT_STEPS[0]
    text = (REPO / ".github" / "workflows" / wf_name).read_text()
    stripped = re.sub(rf"^[ \t]*{need}:[^\n]*\n", "", text, flags=re.M)
    assert re.search(r"issues:\s*write", stripped), (
        "the negative control must remove only the pull-requests scope, leaving issues: write"
    )
    root = _fixture_root(tmp_path)
    (root / ".github" / "workflows" / wf_name).write_text(stripped)
    wf = workflow(wf_name, root)
    assert wf["permissions"].get(need) != "write", (
        f"the stripped copy still declares {need} in its permissions block: {wf['permissions']}"
    )
    job = next(j for j in wf["jobs"].values() if any(phrase in (s.get("run") or "")
                                                     for s in j.get("steps") or []))
    granted = permission(job, wf, need)
    assert granted != "write", f"the stripped copy still grants {need}"
    assert permission(job, wf, "issues") == "write", "issues: write alone must remain — that is the trap"


def declared_token(wf: dict, job: dict, step: dict) -> str:
    """The credential a step actually has: its own env, then the job's, then the workflow's."""
    for src in (step.get("env") or {}, job.get("env") or {}, wf.get("env") or {}):
        if src.get("GH_TOKEN") or src.get("GITHUB_TOKEN"):
            return "declared"
    return AMBIENT


def gh_read_findings(root: Path = REPO) -> list[str]:
    """Every rostered gh-reading step that reaches `gh` through a make target but declares no token."""
    recipes = make_recipes(root if (root / "Makefile").exists() else REPO)
    findings: list[str] = []
    for name, phrase in GH_READ_STEPS:
        target = phrase.split()[-1]
        if not _recipe_reaches_gh(target, recipes):
            findings.append(f"{name}: {phrase!r} names a target whose recipe never reaches gh — vacuous roster")
            continue
        wf = workflow(name, root)
        for job_name, job, step in steps_of(wf):
            if phrase in (step.get("run") or ""):
                if declared_token(wf, job, step) == AMBIENT:
                    findings.append(f"{name}:{job_name} step {step.get('name')!r} runs {phrase} "
                                    f"whose recipe reaches gh with no declared credential (issue #5883)")
                break
        else:
            findings.append(f"{name}: no step runs {phrase!r}")
    return findings


def test_a_gh_reading_step_declares_a_credential():
    """The closure read of a landing is a `gh` call site, so it must carry a token (issue #5883).

    Measured on `main`: run 47309031061, job `merge`, step 10 of 11 —
    `gh pr view 5872 ... failed (4): gh: To use GitHub CLI in a GitHub Actions workflow, set the GH_TOKEN
    environment variable`, `make: *** [mk/bots.mk:421: verify-closure] Error 1`.
    """
    findings = gh_read_findings()
    assert not findings, "\n".join(findings)


def test_a_gh_reading_step_without_a_credential_is_caught(tmp_path):
    """The negative control: strip the token and the same check names the step."""
    root = tmp_path / "repo"
    (root / ".github" / "workflows").mkdir(parents=True)
    text = (REPO / ".github" / "workflows" / "auto-merge.yml").read_text()
    stripped = text.replace("          GH_TOKEN: ${{ github.token }}\n", "")
    assert stripped != text, "the token line is not where the fix put it"
    (root / ".github" / "workflows" / "auto-merge.yml").write_text(stripped)
    findings = gh_read_findings(root)
    assert findings and "verify-closure" in findings[0], findings


def _recipe_reaches_gh_rooted(target: str, recipes: dict[str, str], root: Path,
                              seen: frozenset[str] = frozenset()) -> bool:
    """Does this make target's recipe — transitively, through the scripts it runs — invoke `gh`?

    Same walk as `_recipe_reaches_gh`, rooted at an arbitrary tree so a negative-control fixture can
    carry its own Makefile/mk/scripts (issue #5884).
    """
    if target in seen or target not in recipes:
        return False
    seen = seen | {target}
    text = recipes[target]
    if GH_IN_SHELL.search(text):
        return True
    for script in SCRIPT_CALL.findall(text):
        path = root / script
        if path.exists() and (GH_IN_SHELL.search(path.read_text()) or GH_IN_PY.search(path.read_text())):
            return True
    return any(_recipe_reaches_gh_rooted(sub, recipes, root, seen) for sub in MAKE_CALL.findall(text))


def gh_roster_findings(root: Path = REPO) -> list[str]:
    """Every workflow step that runs a make target whose recipe reaches `gh` with no declared token.

    DERIVED, never a literal roster: issue #5884 measured seven such steps on `origin/main`
    `cd7ab9dff22dd4107e5f72296a3c0f279374158e` — ci.yml/guard (`make ci-scope`, twice in one step),
    scope.yml/scope (`make ci-scope`), engine-build.yml/build (`make build-engine`,
    `make push-engine`), fix-bot.yml/fix (`make bot-body-write`), security-bot.yml/fix
    (`make check-security-bot`, `make security-bot`). A hand-written list would go stale the way the
    six-entry roster did for #3165.
    """
    recipes = make_recipes(root)
    findings: list[str] = []
    for path in sorted((root / ".github" / "workflows").glob("*.yml")):
        wf = yaml.safe_load(path.read_text())
        for job_name, job, step in steps_of(wf):
            run = "\n".join(line.split("#", 1)[0] for line in (step.get("run") or "").splitlines())
            targets = [t for t in dict.fromkeys(MAKE_CALL.findall(run))
                       if _recipe_reaches_gh_rooted(t, recipes, root)]
            if targets and declared_token(wf, job, step) == AMBIENT:
                findings.append(f"{path.name}:{job_name} step {step.get('name') or '<unnamed>'!r} "
                                f"runs make {' '.join(targets)} whose recipe reaches gh with no "
                                f"declared credential (issue #5884)")
    return findings


def test_a_make_step_that_reaches_gh_declares_a_credential():
    """Given every workflow step in this repository, When its make targets are walked into the
    scripts those recipes run, Then no step that reaches `gh` relies on an ambient token.

    Then: `tests/test_bot_write_tokens.py::test_a_make_step_that_reaches_gh_declares_a_credential`
    maps to the spec's "A make step that reaches gh names its credential" scenario. Issue #5883
    proved the ambient token is not a guarantee: the auto-merge closure step's tokenless `gh` call
    exited 4 with "set the GH_TOKEN environment variable" and reddened a run whose merge succeeded.
    """
    findings = gh_roster_findings()
    assert not findings, "\n".join(findings)


def test_negative_control_a_tokenless_make_step_reaching_gh_is_named(tmp_path):
    """Given a fixture step that runs `make probe-gh` whose recipe shells out to gh with no env,
    When the derived scan runs on that tree, Then the step is named; adding the token greens it.

    Then: `tests/test_bot_write_tokens.py::test_negative_control_a_tokenless_make_step_reaching_gh_is_named`
    maps to the spec's "The scan is derived, so a new step is named automatically" scenario.
    """
    root = _fixture_root(tmp_path)
    (root / "mk" / "probe.mk").write_text("probe-gh:\n\tpython3 scripts/probe_gh.py\n")
    (root / "scripts" / "probe_gh.py").write_text('import subprocess\nsubprocess.run(["gh", "issue", "view", "1"])\n')
    step = ("      - name: probe\n"
           "        run: make probe-gh\n")
    good = ("      - name: probe\n"
           "        env:\n          GH_TOKEN: ${{ github.token }}\n"
           "        run: make probe-gh\n")
    wf = ("name: Probe\npermissions:\n  contents: read\njobs:\n  probe:\n"
          "    runs-on: ubuntu-latest\n    steps:\n"
          "      - uses: actions/checkout@v4\n" + step)
    (root / ".github" / "workflows" / "probe.yml").write_text(wf)
    bad = gh_roster_findings(root)
    assert bad and "probe.yml" in bad[0] and "probe-gh" in bad[0], bad
    (root / ".github" / "workflows" / "probe.yml").write_text(wf.replace(step, good))
    assert gh_roster_findings(root) == [], "the declared credential must green the derived gate"


def test_a_push_still_uses_the_owner_pat():
    """A GITHUB_TOKEN push does not re-trigger CI, so a pushing job keeps the PAT.

    The credential a `git push` actually uses is the one `actions/checkout` persisted in the repo's
    remote URL — `GH_TOKEN` only authenticates the `gh` CLI. So the check accepts either: the step/job
    env carries the PAT, or the job's checkout step was given it.
    """
    pushes = []
    for name in ("issue-bot.yml", "fix-bot.yml", "rebase-bot.yml", "engine-bump.yml", "registry-sync.yml"):
        wf = workflow(name)
        for job_name, job, step in steps_of(wf):
            if re.search(r"git push", step.get("run") or ""):
                pushes.append((name, job_name, job, step))

    # Then  at least one push exists per pushing workflow, and each is backed by the PAT
    assert pushes, "no pushing step found — the check would pass vacuously"
    for name, job_name, job, step in pushes:
        step_token = (step.get("env") or {}).get("GH_TOKEN") or ""
        job_token = (job.get("env") or {}).get("GH_TOKEN") or ""
        checkout = [s for s in (job.get("steps") or []) if "actions/checkout" in (s.get("uses") or "")]
        checkout_token = ((checkout[0].get("with") or {}).get("token") if checkout else "") or ""
        backing = step_token or job_token or checkout_token
        assert "BUMP_TOKEN" in backing or "BUMP_TOKEN" in checkout_token, (
            f"{name}:{job_name} pushes and nothing in the job carries the owner PAT "
            f"(step={step_token!r}, job={job_token!r}, checkout={checkout_token!r})")


def test_the_run_failure_reactor_dispatch_uses_github_token_not_a_secret():
    """The reactor's dispatch credential is decided ONCE as github.token — never a backlog fallback (#2091).

    #2086 had the reactor dispatch with `secrets.BUMP_TOKEN`, an owner PAT with no `workflow`/
    `Actions: write` scope, so the dispatch was refused `403 … /dispatches` (run `42442836444`) and
    the repair leg was dead. The repo convention (`docs/BOTS.md`) is that a dispatch uses `github.token`,
    and fix-bot's guard now admits the repository bot on a `workflow_dispatch` (#1571). This locks
    the decision: the dispatch step carries `github.token` as `GH_TOKEN`, and NO other credential
    (DISPATCH_TOKEN / a secrets.* fallback) may lurk on the step.
    """
    job_name, job, step = find_step("run-failure-reactor.yml", "make run-failure-reactor")
    step_env = (step.get("env") or {}) or {}

    assert step_env.get("GH_TOKEN") == TOKEN, (
        f"run-failure-reactor.yml:{job_name} dispatch is handed GH_TOKEN={step_env.get('GH_TOKEN')!r}; "
        f"a dispatch needs {TOKEN} (the job declares actions: write, #412/#2091)"
    )
    secrets_leaked = {k: v for k, v in step_env.items() if "secrets." in v}
    assert "DISPATCH_TOKEN" not in step_env and not secrets_leaked, (
        f"run-failure-reactor.yml:{job_name} carries a second dispatch credential "
        f"(DISPATCH_TOKEN={step_env.get('DISPATCH_TOKEN')!r}, secrets refs={secrets_leaked!r}); "
        f"the dispatch identity must be github.token only (#2091)"
    )
    assert permission(job, workflow("run-failure-reactor.yml"), "actions") == "write"

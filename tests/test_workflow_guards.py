"""Every workflow a human can dispatch carries the same trigger guard (issue #295).

A `workflow_dispatch` workflow is started by a person, so each one must refuse anyone who is not the
owner or a collaborator with WRITE access — checked for `github.actor` AND `github.triggering_actor`,
before any secret is read. The audit that produced this file found the rules drifting: `queued-alarm.yml`
had **no** guard at all, four workflows used an older `curl` form that accepted ANY collaborator level
(`GET /collaborators/<user>` answers 204 for read and triage too), and `fix-bot.yml`'s step-level guard
ignored `triggering_actor` and `maintain`.

GitHub itself refuses `workflow_dispatch` from a user without write access, so this is the second line of
defence — it is what covers the non-dispatch paths (`issues: [labeled]`, a fork-side run, a re-run by
someone else) and what keeps the rule visible in the file. A convention without a guard drifts, so the
shared shape is pinned here: ONE guard body (byte-identical in all eleven guard sites — the ten
dispatchable workflows plus `ci.yml`, which is guarded though no human dispatches it), one rule, one test.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
WF = REPO / ".github" / "workflows"

#: The permission levels the guard accepts: anything a collaborator can do to a branch or an image.
ALLOWED_PERMISSIONS = ("admin", "maintain", "write")


def _load(path: Path) -> dict:
    return yaml.safe_load(path.read_text())


def _on(wf: dict) -> dict:
    """The triggers. YAML 1.1 reads the bare key `on` as the boolean True; a list form is possible."""
    on = wf.get("on") or wf.get(True)
    if isinstance(on, list):
        return {str(k): None for k in on}
    return on if isinstance(on, dict) else {}


def _dispatchable() -> list[Path]:
    return [p for p in sorted(WF.glob("*.yml")) if "workflow_dispatch" in _on(_load(p))]


def _runs(wf: dict) -> list[tuple[str, str]]:
    """(job name, its steps' run text) for every job with steps."""
    out = []
    for name, job in (wf.get("jobs") or {}).items():
        if not isinstance(job, dict):
            continue
        text = "\n".join(str(s.get("run") or "") for s in (job.get("steps") or [])
                         if isinstance(s, dict))
        if text.strip():
            out.append((name, text))
    return out


def _is_guard(text: str) -> bool:
    return "/collaborators/" in text and "permission" in text


#: A `case` arm that lists permission words, e.g. `admin|maintain|write)`. The refusal arm (`*)`) is
#: excluded because `*` is not a permission word — it cannot match this pattern.
_CASE_ARM = re.compile(r"^[ \t]*([a-z]+(?:\|[a-z]+)*)\)[ \t]*(.*)$", re.M)


def _accepted_levels(run: str) -> set[str]:
    """The permission words the guard's own `case` arm accepts.

    Read the DECISION — the arm's word list — not the whole step text. A substring check for the three
    allowed words is satisfied by `admin|maintain|write|read`, so it cannot fail for the case it exists
    to catch (issue #306). An arm whose line also `exit`s is a refusal arm, so it is skipped.
    """
    levels: set[str] = set()
    for arm, rest in _CASE_ARM.findall(run):
        if "exit" in rest:
            continue
        levels |= set(arm.split("|"))
    return levels


def _guard_runs(path: Path) -> str:
    """The run text of the guard step(s) in ONE workflow — the guard's own script, not the whole job's
    step text. The `204` check must read the guard, or an unrelated step mentioning `204` would trip it
    (issue #306)."""
    return "\n".join(str(step.get("run") or "") for p, step in _guard_steps() if p == path)


def test_every_dispatchable_workflow_has_the_guard():
    """A workflow a human can start by hand states who may start it."""
    missing = []
    for path in _dispatchable():
        wf = _load(path)
        if not any(_is_guard(text) for _, text in _runs(wf)):
            missing.append(path.name)
    assert not missing, (
        "these workflows are dispatchable and carry no actor guard (issue #295): " + ", ".join(missing))


def test_the_guard_checks_both_actors_and_a_write_level():
    """`github.actor` alone is not enough (a re-run is someone else), and any-collaborator is not a
    write level: `GET /collaborators/<user>` answers 204 for read/triage collaborators too.

    The accepted set is read from the guard's own `case` arm, not matched as substrings: a substring
    check for the three allowed words is satisfied by `admin|maintain|write|read`, so it cannot fail
    for the case it exists to catch (issue #306)."""
    weak = []
    for path in _dispatchable():
        text = path.read_text()
        run = _guard_runs(path)
        assert run, path.name
        accepted = _accepted_levels(run)
        if accepted != set(ALLOWED_PERMISSIONS):
            weak.append(f"{path.name}: the `case` arm accepts {sorted(accepted) or 'nothing'} — "
                        f"must be exactly {sorted(ALLOWED_PERMISSIONS)}")
        if "triggering_actor" not in text:
            weak.append(f"{path.name}: checks `github.actor` only, not `github.triggering_actor`")
        if "204" in run:
            weak.append(f"{path.name}: still uses the curl-204 form (any collaborator level)")
    assert not weak, "\n  ".join(["weak guards:"] + weak)


def test_the_write_level_rule_reads_the_decision_not_the_prose():
    """#306: the rule used to be a substring match — `all(level in joined for level in ALLOWED)` — which
    a guard that ADDS a weaker level satisfies, so the regression #295 fixed could come back silently.
    A guard that cannot be made to trip is vacuous, so each widening of the arm is shown to fail."""
    real = _guard_steps()[0][1].get("run") or ""
    assert _accepted_levels(real) == set(ALLOWED_PERMISSIONS), "the real guard must read as write-level"

    # A guard that ADDS read/triage keeps all three allowed words, so the substring check passes it —
    # this is the regression #306 exists for. Reading the `case` arm must reject it.
    for arm in ("admin|maintain|write|read", "admin|maintain|write|read|triage"):
        widened = real.replace("admin|maintain|write)", f"{arm})")
        assert widened != real, "the fixture did not change the arm"
        assert all(level in widened for level in ALLOWED_PERMISSIONS), "the old check cannot fail"
        assert _accepted_levels(widened) != set(ALLOWED_PERMISSIONS), f"{arm} must not pass"

    # A guard whose arm drops the write levels (or accepts anything) is rejected too — the substring
    # check happened to catch these, but the arm reader must catch them for the right reason.
    for arm in ("read", "triage", "*"):
        narrowed = real.replace("admin|maintain|write)", f"{arm})")
        assert _accepted_levels(narrowed) != set(ALLOWED_PERMISSIONS), f"{arm} must not pass"


def _guard_steps() -> list[tuple[Path, dict]]:
    """(workflow path, step) for every step whose run text is the guard."""
    out = []
    for path in sorted(WF.glob("*.yml")):
        for job in (_load(path).get("jobs") or {}).values():
            if not isinstance(job, dict):
                continue
            for step in job.get("steps") or []:
                if isinstance(step, dict) and _is_guard(str(step.get("run") or "")):
                    out.append((path, step))
    return out


def test_every_guard_step_is_byte_identical():
    """One guard body means ONE body: a rule fixed in one workflow cannot miss the other ten, and a
    reviewer reads one script instead of diffing eleven near-copies (issue #295)."""
    groups: dict[str, list[str]] = {}
    for path, step in _guard_steps():
        body = yaml.safe_dump({"name": step.get("name"), "env": step.get("env") or {},
                               "run": step.get("run")}, sort_keys=True)
        groups.setdefault(body, []).append(path.name)

    # Then there is exactly one body, and it is the one every guard site carries
    assert len(groups) == 1, (
        "the guard is not byte-identical everywhere — these bodies differ:\n"
        + "\n".join(f"  {', '.join(sorted(names))}" for names in groups.values()))
    # The count is DERIVED from the workflow files (every dispatchable workflow + `ci.yml`, which is
    # guarded though no human dispatches it): a hand-listed count is the roster defect of issue #301,
    # one new workflow later.
    assert len(next(iter(groups.values()))) == len(_dispatchable()) + 1, next(iter(groups.values()))


def test_the_guard_actually_gates_the_work():
    """A guard nothing depends on is decoration: the guarded job needs it (or the guarding step sits
    in the job itself, and that job can only start from a dispatch)."""
    unguarded = []
    for path in _dispatchable():
        wf = _load(path)
        jobs = wf.get("jobs") or {}
        guard_job = jobs.get("guard")
        if isinstance(guard_job, dict):
            consumers = []
            for name, job in jobs.items():
                if name == "guard" or not isinstance(job, dict):
                    continue
                needs = job.get("needs")
                needs = [needs] if isinstance(needs, str) else list(needs or [])
                if "guard" in needs:
                    consumers.append(name)
            if not consumers:
                unguarded.append(f"{path.name}: a `guard` job nothing needs")
            continue
        # step-level guard (fix-bot.yml): the guarded job must be dispatch-only
        step_guarded = [name for name, text in _runs(wf) if _is_guard(text)]
        if not step_guarded:
            unguarded.append(f"{path.name}: neither a `guard` job nor a guarded step")
            continue
        for name in step_guarded:
            if str((jobs.get(name) or {}).get("if") or "") != "github.event_name == 'workflow_dispatch'":
                unguarded.append(f"{path.name}: job `{name}` has a guard step but can also run on "
                                 f"another event")
    assert not unguarded, "\n  ".join(["ungated guards:"] + unguarded)


def test_no_guard_declares_an_output_nobody_reads():
    """ci.yml declared `outputs.allowed` and wrote `allowed=true|false`, while nothing consumed it —
    the refusal was the step's non-zero exit all along (issue #295). A declared, unread output is how
    a reviewer comes to believe a value is consulted."""
    dead = []
    # EVERY workflow, not just the dispatchable ones: the finding was in ci.yml, which no human
    # dispatches (it runs on pull_request/push) and which the dispatchable filter therefore misses.
    for path in sorted(WF.glob("*.yml")):
        wf = _load(path)
        text = path.read_text()
        guard = (wf.get("jobs") or {}).get("guard")
        for key in sorted(((guard or {}).get("outputs") or {})):
            if f"guard.outputs.{key}" not in text:
                dead.append(f"{path.name}: `jobs.guard.outputs.{key}` is never consumed")
    assert not dead, "\n  ".join(["dead guard outputs:"] + dead)


def test_every_guarded_workflow_is_covered_by_this_file():
    """The list of guarded workflows is read from the tree, so a NEW dispatchable workflow cannot
    ship without one: it appears here the moment it exists."""
    assert len(_dispatchable()) >= 8, [p.name for p in _dispatchable()]
    assert "queued-alarm.yml" in [p.name for p in _dispatchable()], (
        "queued-alarm.yml is the workflow the audit found unguarded — it must stay dispatchable AND "
        "guarded, not made undispatchable to pass")


def test_no_workflow_reads_an_undefined_secret():
    """Issue #311: the refiner's job read `secrets.OPENROUTER_API_KEY` / `secrets.OPENCODE_API_KEY`,
    neither of which the repo defines — GitHub substitutes an empty string for a missing secret, so
    the job ran with a blank key instead of failing at the point of use. A workflow must read only
    the secrets the repository actually defines."""

    # Given every workflow in the tree
    refs: dict[str, list[str]] = {}
    for path in sorted(WF.glob("*.yml")):
        # a commented example (`# ... secrets.X ...`) is documentation, not a reference
        text = "\n".join(line for line in path.read_text().splitlines()
                          if not line.strip().startswith("#"))
        found = sorted(set(re.findall(r"secrets\.([A-Za-z_][A-Za-z0-9_]*)", text)))
        if found:
            refs[path.name] = found

    # When the referenced names are collected
    named = {name for names in refs.values() for name in names}

    # Then none of them is a key the repo does not define ...
    assert "OPENROUTER_API_KEY" not in named, refs
    assert "OPENCODE_API_KEY" not in named, refs

    # ... and the workflows still read the secrets the repo DOES define
    assert "TYPESAFE_API_KEY" in named, refs
    assert "NOUS_PORTAL_API_TOKEN" in named, refs


# ---------------------------------------------------------------------------
# The guard's DECISION, executed: the real script, a real bash, a real fake `gh`.
# ---------------------------------------------------------------------------

BOT = "github-actions[bot]"


def _guard_step(path: Path) -> dict:
    """The guard step of ONE workflow (its run text is the script under test)."""
    for job in (_load(path).get("jobs") or {}).values():
        if not isinstance(job, dict):
            continue
        for step in job.get("steps") or []:
            if isinstance(step, dict) and _is_guard(str(step.get("run") or "")):
                return step
    raise AssertionError(f"{path.name} carries no guard step")


def _fake_gh(tmp_path: Path, write_logins: tuple[str, ...] = ("andyholst", "collaborator"),
             throttle_times: int = 0) -> str:
    """A `gh` answering the collaborator permission read; anything else is a 404, as GitHub answers.

    `throttle_times=N` makes the FIRST N permission reads answer the installation-token rate limit, so
    a test can prove the guard retries a throttle and does not mistake it for a permission level
    (issue #6156). Every permission read is counted in the file named by `GUARD_FAKE_CALLS`.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    gh = tmp_path / "gh"
    gh.write_text(f'#!{sys.executable}\n'
                  f'import sys, os, pathlib\n'
                  f'a = sys.argv[1:]\n'
                  f'counter = pathlib.Path(os.environ["GUARD_FAKE_CALLS"])\n'
                  f'calls = int(counter.read_text()) if counter.exists() else 0\n'
                  f'counter.write_text(str(calls + 1))\n'
                  f'if len(a) >= 2 and a[0] == "api" and "/collaborators/" in a[1] and a[1].endswith("/permission"):\n'
                  f'    login = a[1].split("/collaborators/")[1].rsplit("/", 1)[0]\n'
                  f'    if calls < {throttle_times}:\n'
                  f'        sys.stderr.write("gh: API rate limit exceeded for installation. (HTTP 403)\\n")\n'
                  f'        raise SystemExit(1)\n'
                  f'    if login in {write_logins!r}:\n'
                  f'        print("write")\n'
                  f'        raise SystemExit(0)\n'
                  f'sys.stderr.write("gh: Not Found (HTTP 404)\\n")\n'
                  f'raise SystemExit(1)\n')
    gh.chmod(0o755)
    return str(tmp_path)


def _gh_calls(tmp_path: Path) -> int:
    """How many times the guard actually called the fake `gh`."""
    counter = tmp_path / "ghcalls"
    return int(counter.read_text()) if counter.exists() else 0


def _run_guard(workflow: Path, tmp_path: Path, throttle_times: int = 0, **env_overrides: str) -> subprocess.CompletedProcess:
    """Run the REAL guard script from `workflow` with the given `github.*` values."""
    step = _guard_step(workflow)
    script = tmp_path / "guard.sh"
    script.write_text(step["run"])
    env = {
        "PATH": _fake_gh(tmp_path / "bin", throttle_times=throttle_times) + ":" + os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(tmp_path),
        # The retry pause is a CI courtesy; in the suite it is zero so the rule is still measured,
        # just without sleeping (issue #6156).
        "GUARD_FAKE_CALLS": str(tmp_path / "ghcalls"),
        "GUARD_RETRY_DELAY": "0",
        "ACTOR": "someone",
        "TRIGGER": "someone",
        "OWNER": "asimov-agent",
        "REPO": "asimov-agent/llgenie",
        "HEAD_REPO": "",
        # The event + ref the carve-out keys on; empty by default so existing tests simulate a
        # non-dispatch event (where the bot must still be refused, issue #510).
        "EVENT": "",
        "REF": "",
    }
    env.update(env_overrides)
    return subprocess.run(["bash", str(script)], capture_output=True, text=True, env=env)


def test_the_repository_bot_passes_on_a_same_repo_head(tmp_path):
    """Issue #510: the architecture bot's own PR (run 39650944430) was refused by the guard."""

    # Given the real guard and the bot as the run's actor, on a branch in THIS repository
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR=BOT, TRIGGER="andyholst", HEAD_REPO="asimov-agent/llgenie")

    # Then  it is allowed, and the log says why
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Repository bot" in done.stdout, done.stdout


def test_the_bot_is_refused_on_a_foreign_head(tmp_path):
    """A bot can also be the actor of a stranger's PR (a comment or a label); that must stay refused."""

    # Given the bot as the actor, on a head that lives in someone else's fork
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR=BOT, TRIGGER="andyholst", HEAD_REPO="stranger/llgenie")

    # Then  it is refused
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Refused" in done.stdout, done.stdout


def test_the_bot_is_refused_when_no_head_repo_exists(tmp_path):
    """A non-PR event (push, dispatch, schedule) has no head repository: the bot gets no allowance."""

    # Given the bot as the actor and no head repository at all
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path, ACTOR=BOT, HEAD_REPO="")

    # Then  it is refused, never allowed by an empty comparison
    assert done.returncode == 1, done.stdout + done.stderr


def test_a_stranger_is_refused_even_on_a_same_repo_head(tmp_path):
    """The bot allowance is for the BOT; a login with no permission is refused whatever the head is."""

    # Given a login with no collaborator permission, on a same-repo head
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR="stranger", TRIGGER="stranger", HEAD_REPO="asimov-agent/llgenie")

    # Then  it is refused
    assert done.returncode == 1, done.stdout + done.stderr
    assert "permission: none" in done.stdout, done.stdout


def test_a_stranger_is_refused_on_a_single_permission_read(tmp_path):
    """Issue #6156: only a rate limit is retryable. A 404 - GitHub's answer for a login that is not a
    collaborator at all - is a real refusal, so the guard must not burn attempts on it."""

    # Given a stranger whose every permission read answers 404
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR="stranger", TRIGGER="stranger", HEAD_REPO="asimov-agent/llgenie")

    # Then  it is refused after exactly one read - no retry
    assert done.returncode == 1, done.stdout + done.stderr
    assert _gh_calls(tmp_path) == 1, f"the 404 was retried {_gh_calls(tmp_path)} times: {done.stdout}"
    assert "rate limited" not in done.stdout, done.stdout


def test_a_throttled_permission_read_is_retried_and_the_collaborator_passes(tmp_path):
    """Issue #6156: on 2026-12-05 PR #6152's guard legs (check-runs 145803028335 and 145803027990)
    refused a write collaborator because the installation token was momentarily throttled and the
    fallback answered `none`. A rate limit is a transport failure, not a permission level."""

    # Given the first read throttled, the second answered `write`
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path, throttle_times=1,
                      ACTOR="andyholst", TRIGGER="andyholst", HEAD_REPO="andyholst/llgenie")

    # Then  the guard retries and allows the collaborator, naming the retry. The guard reads both
    # actors: the throttled one took two reads, the other a single one.
    assert done.returncode == 0, done.stdout + done.stderr
    assert _gh_calls(tmp_path) == 3, f"expected one retry, saw {_gh_calls(tmp_path)} reads: {done.stdout}"
    assert "rate limited (attempt 1/3)" in done.stdout, done.stdout
    assert "write access" in done.stdout or "allowed" in done.stdout.lower(), done.stdout


def test_a_permission_read_throttled_past_the_bound_is_refused_naming_the_throttle(tmp_path):
    """Issue #6156: when GitHub never answers, the guard refuses - but it says so honestly instead of
    claiming the actor has no write access, and the bound is finite."""

    # Given every read throttled
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path, throttle_times=10,
                      ACTOR="andyholst", TRIGGER="andyholst", HEAD_REPO="andyholst/llgenie")

    # Then  it is refused after exactly the bound, and the reason is the throttle
    assert done.returncode == 1, done.stdout + done.stderr
    assert _gh_calls(tmp_path) == 3, f"the bound is not finite: {_gh_calls(tmp_path)} reads"
    assert "could not be verified" in done.stdout, done.stdout
    assert "rate limited" in done.stdout, done.stdout


def test_the_bot_passes_on_workflow_dispatch_of_this_repo(tmp_path):
    """Issue #1571: the all-pipelines sweep dispatches every active workflow as the bot on a
    workflow_dispatch. On a dispatch HEAD_REPO is empty (there is no PR), so the same-repo-head
    carve-out cannot fire; the event carve-out admits the repo's own automation driving its own
    workflows. Because a workflow_dispatch can only target this repository's own refs (a fork cannot
    dispatch our workflows), the ref is not part of the security boundary."""

    # Given the real guard, the bot as the run's actor, a workflow_dispatch, no head repo
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR=BOT, TRIGGER=BOT, HEAD_REPO="",
                      EVENT="workflow_dispatch", REF="refs/heads/main")
    # A PR-head sweep dispatches its targets at the PR branch — the ref must not matter.
    done_pr = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                         ACTOR=BOT, TRIGGER=BOT, HEAD_REPO="",
                         EVENT="workflow_dispatch", REF="refs/heads/fix/1571-sweep-bot-dispatch")

    # Then the repo's own dispatch of its own workflows is allowed, on any of the repo's own branches
    assert done.returncode == 0, done.stdout + done.stderr
    assert done_pr.returncode == 0, done_pr.stdout + done_pr.stderr
    assert "workflow_dispatch" in done.stdout, done.stdout


def test_the_bot_still_refused_on_a_non_dispatch_event_with_no_head(tmp_path):
    """Issue #1571 / #510 negative control: the carve-out is scoped to the `workflow_dispatch` EVENT.
    A bot actor on a non-dispatch event with no head repository at all (a schedule, a push, a run
    without a PR) is still refused — only the repo's own dispatch path earns the allowance."""

    # Given the bot as the actor on a schedule event with no head repo (EVENT empty = non-dispatch)
    done = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                      ACTOR=BOT, TRIGGER=BOT, HEAD_REPO="", EVENT="schedule", REF="refs/heads/main")

    # Then it is refused
    assert done.returncode == 1, done.stdout + done.stderr
    assert "Refused" in done.stdout, done.stdout


def test_the_owner_and_a_write_collaborator_still_pass(tmp_path):
    """The allowance must not cost the two identities that already passed."""

    # Given the owner as the actor, and a write collaborator
    owner = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                       ACTOR="asimov-agent", TRIGGER="asimov-agent", HEAD_REPO="")
    collab = _run_guard(REPO / ".github" / "workflows" / "ci.yml", tmp_path,
                        ACTOR="collaborator", TRIGGER="collaborator", HEAD_REPO="")

    # Then  both are allowed
    assert owner.returncode == 0, owner.stdout + owner.stderr
    assert collab.returncode == 0, collab.stdout + collab.stderr
    assert "has write" in collab.stdout, collab.stdout


def test_every_guard_site_declares_the_head_repo():
    """The script needs `HEAD_REPO`; a site that forgets it would refuse every bot PR again."""

    # Given every guard site in the tree
    missing = [path.name for path, step in _guard_steps()
               if "HEAD_REPO" not in (step.get("env") or {})]

    # Then  every one of them passes it
    assert not missing, f"these guard sites do not declare HEAD_REPO: {missing}"

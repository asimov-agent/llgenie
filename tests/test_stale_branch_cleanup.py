"""The stale-branch-cleanup actor is only safe when the pipeline asserts itself.

Issue #1344: the repo accumulates non-`main` branches; most are squash-merged PR branches (tip is NOT
an ancestor of main — the #1317 lesson) or unmerged bot branches. Deleting by age alone would destroy
in-flight and squash-delivered work. The workflow and its script are governed by the repo's
workflow-hygiene gates (guard, dispatch-form, wiring), and THIS file proves the deletion decision is
gated on the safety predicate — never on age alone.

The script's output is real: each test drives the real `scripts/stale_branch_cleanup.py` with a fake
`gh` on PATH answering the exact API calls the production code makes (pr-list, compare, branch list,
dates). A pure-read fake — the script's own subprocess calls hit the fake binary, so the decision logic
is exercised end to end. Applies check_dispatch_forms-style fixture isolation: the guard/hygiene gates
run over the repo's real workflow file; deletion-safety is proven here.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone

import pytest

from scripts import stale_branch_cleanup as sbc


def _run(argv: list[str], gh_env: str) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    env["PATH"] = gh_env + ":" + env.get("PATH", "/usr/bin:/bin")
    return subprocess.run([sys.executable, str(sbc.__file__), *argv],
                          capture_output=True, text=True, env=env)


def _write_gh(tmp_path: Path, script_body: str) -> str:
    bindir = tmp_path / "bin"
    bindir.mkdir(parents=True, exist_ok=True)
    gh = bindir / "gh"
    gh.write_text("#!/usr/bin/env python3\n" + script_body)
    gh.chmod(0o755)
    return str(bindir)


def _newer_sha() -> str:
    return "a" * 40


def _old_days_ago() -> str:
    return (datetime.now(timezone.utc).replace(tzinfo=None)
            - __import__("datetime").timedelta(days=10)).isoformat()


def _fake_gh_script(branches: list[dict], prs: dict[str, str],
                    compare_status: str = "behind",
                    default: str = "main") -> str:
    """A `gh` answering exactly the calls stale_branch_cleanup makes."""
    bf = json.dumps(branches)
    old_date = (datetime.now(timezone.utc).replace(tzinfo=None)
                - __import__("datetime").timedelta(days=10)).isoformat()
    return ("import json, sys\n"
            "def out(x): print(x); sys.exit(0)\n"
            f"DEFAULT = {default!r}\n"
            f"B = {bf}\n"
            f"PRS = {json.dumps(prs)}\n"
            f"CSTAT = {compare_status!r}\n"
            f"OLD_DATE = {old_date!r}\n"
            "args = sys.argv[1:]\n"
            "if args[:2] == ['repo', 'view']:\n"
            "    out(DEFAULT) if '--jq' in args else out('{\"defaultBranchRef\": {\"name\": \"' + DEFAULT + '\"}}')\n"
            "if args[:2] == ['pr', 'list']:\n"
            "    head_branch = args[args.index('--head')+1]\n"
            "    st = PRS.get(head_branch, 'NONE')\n"
            "    stq = args[args.index('--state')+1]\n"
            "    if stq == 'open':\n"
            "        out('[{\"number\": 1, \"state\": \"OPEN\"}]') if st == 'OPEN' else out('[]')\n"
            "    else:\n"
            "        out(json.dumps([{'number': 1, 'state': st}])) if st in ('MERGED','CLOSED') else out('[]')\n"
            "if args[:1] == ['api']:\n"
            "    ep = next(a for a in args[1:] if a.startswith('repos/'))\n"
            "    if 'branches?' in ep:\n"
            "        out(json.dumps(B))\n"
            "    if '/branches/' in ep and '/protection' in ep:\n"
            "        sys.stderr.write('gh: Not Found (HTTP 404)\\n'); sys.exit(1)\n"
            "    if '/commits/' in ep and '/compare/' not in ep:\n"
            "        out(OLD_DATE)\n"
            "    if 'compare/' in ep:\n"
            "        out(CSTAT)\n"
            "    sys.exit(0)\n"
            "sys.exit(1)\n")


def _tree_with_repo(tmp_path: Path, branches: list[dict], prs: dict[str, str],
                    compare: str = "behind", default: str = "main") -> tuple[str, Path]:
    bindir = _write_gh(tmp_path, _fake_gh_script(branches, prs, compare, default))
    return bindir, tmp_path


def test_report_only_never_calls_delete(tmp_path):
    """A branch that is old, delivered, with no open PR is REPORTED as would-delete but NOT deleted."""
    branches = [{"name": "fix/123-old-delivered", "commit": {"sha": _newer_sha()}}]
    bindir, _ = _tree_with_repo(tmp_path, branches, {"fix/123-old-delivered": "MERGED"},
                                compare="behind")
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, out.stderr
    assert "report-only" in out.stdout
    assert "WOULD-DELETE fix/123-old-delivered" in out.stdout
    assert "DELETED" not in out.stdout, out.stdout
    assert "applied:" not in out.stdout


def test_open_pr_branch_is_never_deleted_even_with_APPLY(tmp_path):
    """A branch with an open PR is KEPT even when APPLY is passed."""
    branches = [{"name": "fix/123-open-pr", "commit": {"sha": _newer_sha()}}]
    bindir, _ = _tree_with_repo(tmp_path, branches, {"fix/123-open-pr": "OPEN"})
    out = _run(["--repo", "asimov-agent/llgenie", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert "KEEP fix/123-open-pr" in out.stdout
    assert "live vehicle (OPEN) — kept" in out.stdout
    assert "applied: 0 deleted" in out.stdout
    assert "WOULD-DELETE" not in out.stdout


def test_unreachable_commits_are_reported_not_deleted(tmp_path):
    """A branch whose tip is ahead of main (commits not delivered) and has no merged PR is kept."""
    branches = [{"name": "fix/456-unmerged", "commit": {"sha": _newer_sha()}}]
    bindir, _ = _tree_with_repo(tmp_path, branches, {"fix/456-unmerged": "NONE"},
                                compare="ahead")
    out = _run(["--repo", "asimov-agent/llgenie", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert "KEEP fix/456-unmerged" in out.stdout
    assert sbc.RESIDUE_LABEL in out.stdout
    assert "owner disposition required" in out.stdout
    assert "applied: 0 deleted" in out.stdout


def test_merged_pr_squash_branch_is_deleted_under_APPLY(tmp_path):
    """A squash-merged PR branch (tip NOT an ancestor) is recognised as delivered via PR MERGED."""
    branches = [{"name": "fix/789-squash-merged", "commit": {"sha": _newer_sha()}}]
    bindir, _ = _tree_with_repo(tmp_path, branches, {"fix/789-squash-merged": "MERGED"},
                                compare="ahead")
    out = _run(["--repo", "asimov-agent/llgenie", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert "DELETED fix/789-squash-merged" in out.stdout
    assert "applied: 1 deleted" in out.stdout


def test_default_branch_never_touched(tmp_path):
    """`main` and the default branch are never candidates even if present in the list."""
    branches = [{"name": "main", "commit": {"sha": _newer_sha()}},
                {"name": "develop", "commit": {"sha": _newer_sha()}}]
    bindir, _ = _tree_with_repo(tmp_path, branches, {"main": "MERGED", "develop": "MERGED"},
                                default="develop")
    out = _run(["--repo", "asimov-agent/llgenie", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert "KEEP main@" not in out.stdout and "KEEP develop@" not in out.stdout
    assert "WOULD-DELETE main" not in out.stdout
    assert "applied: 0 deleted" in out.stdout


def test_branch_list_read_does_not_suppress_body_with_silent(tmp_path):
    """`gh api --silent` suppresses the response BODY (stdout), not just progress noise (issue #1968).

    The `--silent` flag on `gh api` makes the branch-list read return rc=0 with an EMPTY stdout on
    EVERY call, so `_paged_json` retries (still empty) and raises `BranchListReadError` — the daily
    reds even though the API is perfectly healthy. This fake `gh` MODELS real `gh` behaviour: a
    `--silent` branch-list call prints nothing (the body is suppressed), a non-silent call prints
    the JSON. The test fails on the old tree (whose `_paged_json` adds `--silent`) and passes on the
    fix — the stub models the real CLI's projection instead of papering the bug over.

    The branch carries a MERGED PR (so it is a true would-delete candidate once the read works); a
    silent body that collapsed to [] would inflate the "kept" count with no WOULD-DELETE row.
    """
    branches = [{"name": "fix/123-old-delivered", "commit": {"sha": _newer_sha()}}]
    old_date = (datetime.now(timezone.utc).replace(tzinfo=None)
                - __import__("datetime").timedelta(days=10)).isoformat()
    lines = [
        "import json, sys",
        "def out(x): print(x); sys.exit(0)",
        "args = sys.argv[1:]",
        "if args[:2] == ['repo', 'view']:",
        "    out('main')",
        "if args[:2] == ['pr', 'list']:",
        "    head_branch = args[args.index('--head')+1]",
        "    stq = args[args.index('--state')+1]",
        "    if stq == 'open':",
        "        out('[]')",
        "    out('[{\"number\": 1, \"state\": \"MERGED\"}]')",  # this branch's PR is merged
        "if args[:1] == ['api']:",
        "    ep = next(a for a in args[1:] if a.startswith('repos/'))",
        "    silent = '--silent' in args",
        "    if 'branches?' in ep:",
        "        if silent:",
        "            sys.exit(0)   # real `gh api --silent` prints NOTHING to stdout, body suppressed",
        "        out(BR_1968)",
        "    if '/branches/' in ep and '/protection' in ep:",
        "        sys.stderr.write('gh: Not Found (HTTP 404)\\n'); sys.exit(1)",
        "    if '/commits/' in ep:",
        "        out(DATE_1968)",
        "    if 'compare/' in ep:",
        "        out('behind')",
        "    sys.exit(0)",
        "sys.exit(1)",
    ]
    script = f"BR_1968={json.dumps(branches)!r}\nDATE_1968={old_date!r}\n" + "\n".join(lines) + "\n"
    bindir = _write_gh(tmp_path, script)
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, f"silent-free branch-list read must complete, got rc={out.returncode}:\n{out.stdout}\n{out.stderr}"
    assert "WOULD-DELETE fix/123-old-delivered" in out.stdout, out.stdout
    assert "branch-list read failed" not in out.stdout and "branch-list read failed" not in out.stderr


def _faulted_gh(tmp_path: Path, rc: int = 1) -> str:
    """A `gh` that fails EVERY call with the given rc — a branch-list read must not read as a clean board."""
    bindir = _write_gh(tmp_path, f"import sys\nsys.stderr.write('gh: simulated failure\\n')\nsys.exit({rc})\n")
    return bindir


def test_faulted_branch_list_read_reds_even_in_report_only(tmp_path):
    """A `gh api .../branches` that fails (rc=1) must exit non-zero, never read as a clean sweep.

    Issue #1514: before the fix, `_paged_json` swallowed an rc != 0 / unreadable body into [],
    so the daily report-only run printed "0 would be deleted" and exited 0 — green while it
    deleted nothing it could not even see. This test plants a fake `gh` that fails and asserts
    the red; it FAILS when the fix is reverted.
    """
    bindir = _faulted_gh(tmp_path, rc=1)
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode != 0, f"faulted branch-list read must red, got rc=0:\n{out.stdout}"
    assert "branch-list read failed" in out.stdout or "branch-list read failed" in out.stderr, \
        f"expected a named read error, got:\nstdout={out.stdout}\nstderr={out.stderr}"
    assert "0 would be deleted" not in out.stdout, \
        f"a read failure must never report a clean sweep:\n{out.stdout}"


def test_faulted_paged_json_raises_named_error(monkeypatch):
    """`_paged_json`'s strict mode raises BranchListReadError (a named error) on a non-zero rc.

    This is the rule-only-on-fixed-tree half: the fake `gh` failure must be surfaced as a
    named `BranchListReadError`, the exact thing `main` turns into a non-zero exit.
    """
    def _fail(args):
        return 1, ""
    monkeypatch.setattr("scripts.stale_branch_cleanup._gh", _fail)
    with pytest.raises(sbc.BranchListReadError, match="branch-list read failed"):
        sbc._paged_json("repos/asimov-agent/llgenie/branches?per_page=100")

    # The non-strict caller (a hypothetical one that treats an unreadable result as "no data")
    # still gets [] and stays green.
    assert sbc._paged_json("repos/asimov-agent/llgenie/branches?per_page=100", strict=False) == []


def test_genuinely_empty_branch_list_still_exits_0(tmp_path):
    """A repo with no branches reports 0 candidates and exits 0 — an empty board is not a fault."""
    bindir, _ = _tree_with_repo(tmp_path, [], {}, compare="behind")
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, out.stderr
    assert "report-only: 0 would be deleted" in out.stdout
    assert "branch-list read failed" not in out.stdout and "branch-list read failed" not in out.stderr


def _transient_empty_branches_gh(tmp_path: Path, *, empty_forever: bool) -> str:
    """A `gh` whose `branches?` read returns rc=0 with EMPTY stdout once (or forever), then valid.

    This is the measured #1602 class (run 41459018440): `gh api .../branches` rc=0 stdout='' —
    a one-shot gh-CLI relay drop, not a board state, not auth, not a rate cap. Empty-ever-fail
    proves the retry does NOT turn a persistent empty into a clean board (#1514 preserved).

    Each `_gh` call spawns a fresh `gh` subprocess, so the "read once empty then valid" state is
    carried across calls by a counter file in the fake's bin dir.
    """
    branches = json.dumps([{"name": "fix/retry-delivered", "commit": {"sha": "a" * 40}}])
    counter = tmp_path / "bin" / ".branches_calls"
    script = (
        "import json, sys, os\n"
        "args = sys.argv[1:]\n"
        "HERE = os.path.dirname(os.path.abspath(__file__))\n"
        "CTR = os.path.join(HERE, '.branches_calls')\n"
        "def count():\n"
        "    try: n = int(open(CTR).read().strip() or '0')\n"
        "    except Exception: n = 0\n"
        "    n += 1\n"
        "    open(CTR, 'w').write(str(n))\n"
        "    return n\n"
        "if args[:2] == ['repo', 'view']:\n"
        "    print('main'); sys.exit(0)\n"
        "if args[:1] == ['api'] and 'branches?' in ' '.join(args):\n"
        "    if EMPTY_FOREVER:\n"
        "        print(''); sys.exit(0)   # every read empty\n"
        "    if count() == 1:\n"
        "        print(''); sys.exit(0)   # one-shot empty (transient blip)\n"
        "    print(BRANCHES123); sys.exit(0)\n"
        "if args[:2] == ['pr', 'list']:\n"
        "    print('[]'); sys.exit(0)\n"
        "if args[:1] == ['api'] and '/branches/' in ' '.join(args) and '/protection' in ' '.join(args):\n"
        "    sys.stderr.write('gh: Not Found (HTTP 404)\\n'); sys.exit(1)\n"
        "if args[:1] == ['api'] and 'compare/' in ' '.join(args):\n"
        "    print('behind'); sys.exit(0)\n"
        "if args[:1] == ['api'] and '/commits/' in ' '.join(args):\n"
        "    print('2026-01-01T00:00:00Z'); sys.exit(0)\n"
        "sys.exit(1)\n")
    script = (f"EMPTY_FOREVER={bool(empty_forever)!r}\n"
              f"BRANCHES123={branches!r}\n" + script)
    return _write_gh(tmp_path, script)


def test_transient_empty_branch_list_read_is_retried_and_recovers(tmp_path):
    """A one-shot rc=0+empty branch-list read (the gh-CLI relay drop, #1602) is retried and the sweep completes.

    The transient class must NOT red the whole daily — that erodes trust in every real red.
    """
    bindir = _transient_empty_branches_gh(tmp_path, empty_forever=False)
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, f"transient empty read must recover, got rc={out.returncode}:\n{out.stdout}\n{out.stderr}"
    assert "branch-list read failed" not in out.stdout and "branch-list read failed" not in out.stderr
    assert "fix/retry-delivered" in out.stdout or "0 would be deleted" in out.stdout


def test_persistent_empty_branch_list_read_still_reds(tmp_path):
    """An rc=0+empty read on BOTH attempts still reds — the retry never turns a broken read into a clean board (#1514/#1602)."""
    bindir = _transient_empty_branches_gh(tmp_path, empty_forever=True)
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode != 0, f"persistent empty read must still red, got rc=0:\n{out.stdout}"
    assert "branch-list read failed" in out.stdout or "branch-list read failed" in out.stderr
    assert "0 would be deleted" not in out.stdout


# --- issue #3448: different-PR delivery proof and named unproved residue -----------------------

_TIP = "a" * 40
_MAIN_PROOF_SHA = "c" * 40
_VEHICLE_BRANCH = "agent/issue-2131-second-vehicle"
_VEHICLE_COMMIT = {"sha": _MAIN_PROOF_SHA,
                   "commit": {"message": "Merge pull request #2854 from fix/2131-work (#2131)"}}


def _proof_gh(tmp_path: Path, *, branches: list[dict], prs: dict[str, str] | None = None,
              compare: str = "ahead", age_days: int = 10,
              main_commits: list[dict] | None = None,
              paths: dict[str, list[str]] | None = None) -> str:
    """A `gh` that answers the delivery-proof reads with a controllable main corpus and path map."""
    prs = prs or {}
    main_commits = main_commits or []
    paths = paths or {}
    date = (datetime.now(timezone.utc).replace(tzinfo=None)
            - __import__("datetime").timedelta(days=age_days)).isoformat()
    lines = [
        "import json, sys",
        "def out(x): print(x); sys.exit(0)",
        "args = sys.argv[1:]",
        "if args[:2] == ['repo', 'view']:",
        "    out('main')",
        "if args[:2] == ['pr', 'list']:",
        "    head = args[args.index('--head') + 1]",
        "    state = PRS.get(head, 'NONE')",
        "    if args[args.index('--state') + 1] == 'open':",
        "        out('[{\"number\": 1, \"state\": \"OPEN\"}]') if state == 'OPEN' else out('[]')",
        "    out(json.dumps([{'number': 1, 'state': state}])) if state in ('MERGED', 'CLOSED') else out('[]')",
        "if args[:1] == ['api']:",
        "    ep = next(a for a in args[1:] if a.startswith('repos/'))",
        "    if 'branches?' in ep:",
        "        out(json.dumps(BRANCHES))",
        "    if '/protection' in ep:",
        "        sys.stderr.write('gh: Not Found (HTTP 404)\\n'); sys.exit(1)",
        "    if '--jq' in args and '.commit.committer.date' in args:",
        "        out(DATE)",
        "    if 'commits?' in ep:",
        "        out(json.dumps(MAIN_COMMITS))",
        "    if 'compare/' in ep:",
        "        out(CSTAT)",
        "    if '/commits/' in ep:",
        "        sha = ep.rsplit('/', 1)[-1]",
        "        out(json.dumps({'files': [{'filename': p} for p in PATHS.get(sha, [])]}))",
        "    sys.exit(0)",
        "sys.exit(1)",
    ]
    script = (f"BRANCHES={branches!r}\nPRS={prs!r}\nDATE={date!r}\n"
              f"MAIN_COMMITS={main_commits!r}\nCSTAT={compare!r}\nPATHS={paths!r}\n"
              + "\n".join(lines) + "\n")
    return _write_gh(tmp_path, script)


def test_branch_delivered_through_a_different_pr_is_proved(tmp_path):
    """# Given an aged agent/issue-<n> branch with no PR of its own and its tip ahead of main.

    # When a main commit names the issue and changes a path changed by that tip,
    # Then the report proves delivery under the other PR vehicle and prints no residue row.
    """
    branches = [{"name": _VEHICLE_BRANCH, "commit": {"sha": _TIP}}]
    bindir = _proof_gh(
        tmp_path, branches=branches, prs={_VEHICLE_BRANCH: "NONE"}, compare="ahead",
        main_commits=[_VEHICLE_COMMIT],
        paths={_TIP: ["scripts/stale_branch_cleanup.py"],
               _MAIN_PROOF_SHA: ["scripts/stale_branch_cleanup.py"]},
    )
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, out.stderr
    assert f"WOULD-DELETE {_VEHICLE_BRANCH}@{_TIP[:8]}" in out.stdout, out.stdout
    assert ("issue #2131 delivered via main commit " + _MAIN_PROOF_SHA[:8]
            + " (shared path scripts/stale_branch_cleanup.py)") in out.stdout, out.stdout
    assert f"KEEP {_VEHICLE_BRANCH}" not in out.stdout, out.stdout
    assert "unreachable — kept (commits not in main, PR NONE)" not in out.stdout
    assert "residue: 0 " + sbc.RESIDUE_LABEL in out.stdout, out.stdout
    assert "0 deleted" in out.stdout and "DELETED" not in out.stdout, out.stdout


def test_open_pr_with_delivery_proof_is_never_a_candidate(tmp_path):
    """# Given an aged issue branch with an open PR even when main-commit proof is available.

    # When the report runs with --apply,
    # Then it stays a live vehicle, is not residue, and nothing is deleted.
    """
    branches = [{"name": _VEHICLE_BRANCH, "commit": {"sha": _TIP}}]
    bindir = _proof_gh(
        tmp_path, branches=branches, prs={_VEHICLE_BRANCH: "OPEN"}, compare="ahead",
        main_commits=[_VEHICLE_COMMIT],
        paths={_TIP: ["scripts/stale_branch_cleanup.py"],
               _MAIN_PROOF_SHA: ["scripts/stale_branch_cleanup.py"]},
    )
    out = _run(["--repo", "asimov-agent/llgenie", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert f"KEEP {_VEHICLE_BRANCH}@{_TIP[:8]}" in out.stdout
    assert "live vehicle (OPEN) — kept" in out.stdout
    assert "WOULD-DELETE" not in out.stdout, out.stdout
    assert "applied: 0 deleted" in out.stdout, out.stdout
    assert "residue: 0 " + sbc.RESIDUE_LABEL in out.stdout, out.stdout


def test_younger_than_threshold_branch_with_proof_is_never_a_candidate(tmp_path):
    """# Given a branch younger than the 3-day threshold whose issue is named on main.

    # When the report runs with --apply,
    # Then it is kept as young, never a candidate or residue, and nothing is deleted.
    """
    branches = [{"name": _VEHICLE_BRANCH, "commit": {"sha": _TIP}}]
    bindir = _proof_gh(
        tmp_path, branches=branches, prs={_VEHICLE_BRANCH: "NONE"}, compare="ahead",
        age_days=1, main_commits=[_VEHICLE_COMMIT],
        paths={_TIP: ["scripts/stale_branch_cleanup.py"],
               _MAIN_PROOF_SHA: ["scripts/stale_branch_cleanup.py"]},
    )
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3", "--apply"], bindir)
    assert out.returncode == 0, out.stderr
    assert f"KEEP {_VEHICLE_BRANCH}@{_TIP[:8]}" in out.stdout
    assert "younger than 3d — kept" in out.stdout
    assert "WOULD-DELETE" not in out.stdout, out.stdout
    assert "applied: 0 deleted" in out.stdout, out.stdout
    assert "residue: 0 " + sbc.RESIDUE_LABEL in out.stdout, out.stdout


def test_issue_number_without_shared_path_is_named_residue(tmp_path):
    """# Given a main commit that names the issue but changes no path the tip changed.

    # When the report runs,
    # Then the branch is named unproved residue with an owner note, never a candidate.
    """
    branches = [{"name": _VEHICLE_BRANCH, "commit": {"sha": _TIP}}]
    bindir = _proof_gh(
        tmp_path, branches=branches, prs={_VEHICLE_BRANCH: "NONE"}, compare="ahead",
        main_commits=[_VEHICLE_COMMIT],
        paths={_TIP: ["scripts/stale_branch_cleanup.py"],
               _MAIN_PROOF_SHA: ["docs/other.md"]},
    )
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, out.stderr
    assert f"KEEP {_VEHICLE_BRANCH}@{_TIP[:8]}" in out.stdout
    assert sbc.RESIDUE_LABEL in out.stdout
    assert "no delivery proof for issue #2131 in main commits" in out.stdout
    assert "owner disposition required" in out.stdout
    assert "residue: 1 " + sbc.RESIDUE_LABEL in out.stdout, out.stdout
    assert "0 deleted" in out.stdout and "WOULD-DELETE" not in out.stdout, out.stdout


def test_no_issue_number_branch_is_residue_with_owner_disposition(tmp_path):
    """# Given an aged ahead-of-main branch with no PR and no issue-number vehicle.

    # When the report runs,
    # Then the residue row states that its disposition belongs to the owner.
    """
    branch = "probe/839-audit"
    branches = [{"name": branch, "commit": {"sha": _TIP}}]
    bindir = _proof_gh(tmp_path, branches=branches, prs={branch: "NONE"}, compare="ahead",
                       main_commits=[])
    out = _run(["--repo", "asimov-agent/llgenie", "--age-days", "3"], bindir)
    assert out.returncode == 0, out.stderr
    assert f"KEEP {branch}@{_TIP[:8]}" in out.stdout
    assert sbc.RESIDUE_LABEL in out.stdout
    assert "no issue-number vehicle — owner disposition required" in out.stdout
    assert "residue: 1 " + sbc.RESIDUE_LABEL in out.stdout, out.stdout
    assert "0 deleted" in out.stdout and "WOULD-DELETE" not in out.stdout, out.stdout


def test_issue_number_predicate_needs_a_whole_token(tmp_path):
    """A stray `issue-2131abc` substring is not an issue-number vehicle."""
    assert sbc._issue_number(_VEHICLE_BRANCH) == "2131"
    assert sbc._issue_number("fix/issue2131") == "2131"
    assert sbc._issue_number("probe/issue-2131abc") is None
    assert sbc._issue_number("probe/839-audit") is None

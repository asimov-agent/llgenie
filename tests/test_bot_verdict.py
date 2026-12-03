#!/usr/bin/env python3
"""A bot review verdict is a comment MARKER, not a GitHub approval (issue #852).

Every bot pushes with the owner's token, so `gh pr review --approve` on its own PR is refused and
`reviewDecision` can never leave `REVIEW_REQUIRED`. The verdict therefore has to be machine-readable in
a place that DOES accept a bot's write — the PR thread — and must name the head it reviewed so a stale
one can never clear the merge gate.

These cases run the REAL module against a REAL fake `gh` binary (the repo's pattern: the product is
never mocked, only the external API is a stand-in).
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
from scripts import auto_merge as am  # noqa: E402
from scripts import bot_claims as bc  # noqa: E402
from scripts import bot_verdict as bv  # noqa: E402

HEAD = "1234567890abcdef1234567890abcdef12345678"
OLD = "0" * 40
RUN = "42796343593"
BOTS = (REPO / "docs" / "BOTS.md").read_text()


def _fake_gh(tmp_path: Path, existing: "list[dict] | None" = None, runs: "list[dict] | None" = None):
    """A `gh` that answers `pr view` (with comments) / `api …actions/runs` and records `pr comment`.

    A posted comment is APPENDED to the thread the next `pr view` returns, so the producer's
    idempotence is measured against a real second read rather than a static fixture. `runs` answers the
    head's `actions/runs` read (issue #2035's concluded-green check); it defaults to one completed-and-
    SUCCESSFUL run whose id is RUN, so a plain approve post passes the verification it adds. A test
    passes `runs=[{"id": "1", "status": "completed", "conclusion": "failure"}]` (etc.) to exercise the
    refusing direction.
    """
    tmp_path.mkdir(parents=True, exist_ok=True)
    log = tmp_path / "gh.log"
    thread = tmp_path / "thread.json"
    thread.write_text(json.dumps(existing or []))
    runs_default = [{"id": RUN, "status": "completed", "conclusion": "success"}]
    gh = tmp_path / "gh"
    gh.write_text(f'''#!{sys.executable}
import json, sys
args = sys.argv[1:]
with open({str(log)!r}, "a") as fh:
    print(json.dumps(args), file=fh)
THREAD = {str(thread)!r}
RUNS = {json.dumps(runs_default if runs is None else runs)}
if args[:2] == ["pr", "view"]:
    print(json.dumps({{"headRefOid": {HEAD!r}, "comments": json.load(open(THREAD))}})); sys.exit(0)
if len(args) >= 2 and args[0] == "api" and "actions/runs" in args[1]:
    print(json.dumps(RUNS)); sys.exit(0)
if args[:2] == ["pr", "comment"]:
    body = args[args.index("--body") + 1]
    comments = json.load(open(THREAD))
    comments.append({{"author": {{"login": "asimov-agent"}}, "body": body}})
    open(THREAD, "w").write(json.dumps(comments))
    print("commented"); sys.exit(0)
print("unexpected: " + " ".join(args)); sys.exit(1)
''')
    gh.chmod(0o755)
    return gh


def _calls(log: Path) -> "list[list[str]]":
    return [json.loads(l) for l in log.read_text().splitlines() if l.strip()] if log.exists() else []


def _comments_written(log: Path) -> "list[list[str]]":
    return [c for c in _calls(log) if c[:2] == ["pr", "comment"]]


def test_the_marker_round_trips():
    """The producer writes exactly what the parser reads — no second format to rot."""
    # Given a verdict
    text = bv.marker(HEAD, RUN, "approve", "asimov-agent")

    # When  it is parsed back
    got = bv.parse(f"some prose\n{text}\nmore prose")

    # Then  every field survives, and the verdict is normalised to lowercase
    assert got == {"head": HEAD, "run": RUN, "verdict": "approve", "reviewer": "asimov-agent"}, got
    assert bv.parse("no marker here") is None


def test_the_round_trip_refuses_a_marker_without_a_run_id():
    """A verdict that names only a sha cannot be audited (#1551): the run slot is REQUIRED.

    `head` alone is not enough — two heads could carry a marker for the same sha and no record of
    what was measured. So a marker with the run slot missing does not parse as a verdict at all.
    """
    # When  a marker in the old shape (no `run=`) is parsed
    got = bv.parse("<!-- bot-verdict: head=1234567890abcdef1234567890abcdef12345678 "
                   "verdict=approve reviewer=asimov-agent -->")
    # Then  it is NOT a verdict — it cannot clear the merge gate
    assert got is None, got


def test_only_a_verdict_at_the_named_head_is_returned():
    """The head IN the marker is the whole staleness rule."""
    # Given a thread with a verdict written for an older commit, then one for the current head
    comments = [
        {"author": {"login": "andyholst"}, "body": bv.marker(OLD, RUN, "approve", "andyholst")},
        {"author": {"login": "andyholst"}, "body": bv.marker(HEAD, RUN, "approve", "andyholst")},
    ]

    # When  the verdict for HEAD is read
    got = bv.verdict_for_head(comments, HEAD)

    # Then  it is the current-head one — and an unknown head answers nothing
    assert got and got["head"] == HEAD and got["author"] == "andyholst", got
    assert bv.verdict_for_head([comments[0]], HEAD) is None
    assert bv.verdict_for_head(comments, "") is None


def test_the_newest_verdict_at_a_head_wins():
    """A reviewer that changes its mind posts again; the thread order decides."""
    # Given an `approve` followed by a `changes` for the SAME head from a distinct reviewer
    comments = [
        {"author": {"login": "andyholst"}, "body": bv.marker(HEAD, RUN, "approve", "andyholst")},
        {"author": {"login": "andyholst"}, "body": bv.marker(HEAD, RUN, "changes", "andyholst")},
    ]

    # When  the verdict is read
    got = bv.verdict_for_head(comments, HEAD)

    # Then  the newest one is the verdict
    assert got and got["verdict"] == "changes", got


def test_the_verdict_author_allowlist_cannot_drift_from_the_merge_gate():
    """Two lists of "this repo's identities" would rot apart; they must be the same set."""
    assert set(bv.TRUSTED_VERDICT_AUTHORS) == set(am.ALLOWED_AUTHORS)
    assert set(bv.BOT_LOGINS) == set(am.BOT_LOGINS)


def test_an_approve_verdict_from_a_merger_identity_is_never_evidence():
    """Issue #2244 (approver != merger): an ACCEPTING verdict naming a merge-path identity — the owner
    PAT (`asimov-agent`) or the job/APPROVER token (`github-actions[bot]`) — is the merger approving
    its own gate evidence, so it counts for nothing, whether the marker is authored directly by that
    identity or relayed by the review-verdict workflow token.
    """
    for merger in ("asimov-agent", "github-actions[bot]", "app/github-actions"):
        direct = [{"author": {"login": merger}, "body": bv.marker(HEAD, RUN, "approve", merger)}]
        relayed = [{"author": {"login": "github-actions[bot]"},
                    "body": bv.marker(HEAD, RUN, "approve", merger)}]
        assert bv.verdict_for_head(direct, HEAD) is None, merger
        assert bv.verdict_for_head(relayed, HEAD) is None, merger


def test_a_relayed_approve_naming_a_distinct_reviewer_is_valid():
    """#2244 positive: the review-verdict workflow relays the TRUE review author into `reviewer=`, and
    a genuinely distinct identity (this repo's human reviewer, `andyholst`) still proves the head."""
    comments = [{"author": {"login": "github-actions[bot]"},
                 "body": bv.marker(HEAD, RUN, "approve", "andyholst")}]
    got = bv.verdict_for_head(comments, HEAD)
    assert got and got["reviewer"] == "andyholst", got
    assert got["author"] == "github-actions[bot]", got


def test_a_changes_verdict_from_a_merger_identity_still_holds():
    """A BLOCKING verdict from any trusted reviewer holds the PR (issue #2244's safe direction): the
    approver!=merger guard applies only to ACCEPTING verdicts, so a merger-identity `changes` marker is
    still read and the PR stays held."""
    comments = [{"author": {"login": "asimov-agent"}, "body": bv.marker(HEAD, RUN, "changes", "asimov-agent")}]
    got = bv.verdict_for_head(comments, HEAD)
    assert got and got["verdict"] == "changes", got


def test_the_marker_is_not_an_approval_and_the_docs_say_so():
    """The rule lives in `docs/BOTS.md`, and the producer never posts a review."""
    # Given the module source and the documentation of record
    source = (REPO / "scripts" / "bot_verdict.py").read_text()

    # When  the write path is read
    # Then  it comments (never `pr review --approve`), and the doc states the rule
    assert '"pr", "comment"' in source, source
    assert '"pr", "review"' not in source
    assert "never an approval" in BOTS
    assert "bot-verdict" in BOTS


def test_post_writes_one_comment_and_is_idempotent(tmp_path):
    """One verdict per (head, verdict): a repeated run is quiet, not a second comment."""
    # Given a PR with no verdict yet
    gh = _fake_gh(tmp_path)
    log = tmp_path / "gh.log"

    # When  the same verdict is posted twice
    rc1 = bv.post(str(gh), "asimov-agent/llgenie", 852, HEAD, RUN, "approve", "asimov-agent",
                  note="read the diff")
    rc2 = bv.post(str(gh), "asimov-agent/llgenie", 852, HEAD, RUN, "approve", "asimov-agent",
                  note="read the diff")

    # Then  exactly ONE `pr comment` was made, and the body carries the marker
    comments = _comments_written(log)
    assert (rc1, rc2) == (0, 0)
    assert len(comments) == 1, comments
    body = comments[0][comments[0].index("--body") + 1]
    assert bv.marker(HEAD, RUN, "approve", "asimov-agent") in body, body


def test_post_refuses_a_short_sha(tmp_path):
    """A short sha would let a stale verdict read as current: the producer refuses it."""
    # Given a 7-character sha
    gh = _fake_gh(tmp_path)

    # When  a verdict is posted for it
    rc = bv.post(str(gh), "asimov-agent/llgenie", 852, HEAD[:7], RUN, "approve", "asimov-agent")

    # Then  it is refused and nothing is written
    assert rc == 2
    assert not [c for c in _calls(tmp_path / "gh.log") if c[:2] == ["pr", "comment"]]


def test_post_refuses_an_unknown_verdict(tmp_path):
    """Only an accepting or a blocking verdict exists; anything else is a typo, not a decision."""
    # Given a verdict value the gate would not understand
    gh = _fake_gh(tmp_path)

    # When  it is posted
    rc = bv.post(str(gh), "asimov-agent/llgenie", 852, HEAD, RUN, "looks-fine", "asimov-agent")

    # Then  it is refused
    assert rc == 2
    assert not [c for c in _calls(tmp_path / "gh.log") if c[:2] == ["pr", "comment"]]


def test_post_refuses_a_missing_run_id(tmp_path):
    """A verdict that names only a sha cannot be audited (#1551): the producer refuses to post it."""
    # Given a PR with no verdict yet
    gh = _fake_gh(tmp_path)

    # When  a verdict is posted with no run id
    rc = bv.post(str(gh), "asimov-agent/llgenie", 852, HEAD, "", "approve", "asimov-agent")

    # Then  it is refused, the marker is never written, and nothing is commented
    assert rc == 2
    assert not [c for c in _calls(tmp_path / "gh.log") if c[:2] == ["pr", "comment"]]


# ---------------------------------------------------------------------------
# issue #2035: an APPROVE verdict's run= slot is the record of WHICH run proved
# that tree GREEN. It must verify --run is a concluded-SUCCESS run at --head.
# A `changes` verdict cites the run that named the problem, so it may cite any run.
# ---------------------------------------------------------------------------
RED = "1111111111"      # a run id that is at the head but concluded failure
GREEN = "2222222222"    # a run id that is at the head and concluded success
OTHER_HEAD_RUN = "3333333333"     # a run id not among the head's runs at all


def test_post_approve_refuses_a_run_that_concluded_failure_at_the_head(tmp_path):
    """An approve verdict's run= must be the run that proved the tree GREEN, not a red sibling (#2035).

    The head has a completed-and-FAILED run and an older completed-and-SUCCESSFUL run. The accepting
    verdict on that head must cite the green one; citing the failed one is refused (rc 2) and nothing
    is written.
    """
    # Given a head whose runs are concluded-failure and concluded-success
    gh = _fake_gh(tmp_path, runs=[
        {"id": RED, "status": "completed", "conclusion": "failure"},
        {"id": GREEN, "status": "completed", "conclusion": "success"},
    ])
    log = tmp_path / "gh.log"

    # When  an approve verdict cites the FAILED run
    rc = bv.post(str(gh), "asimov-agent/llgenie", 2035, HEAD, RED, "approve", "asimov-agent")

    # Then  it is refused, naming why, and nothing is written
    assert rc == 2
    assert not _comments_written(log)

    # And  the same verdict citing the GREEN run is accepted
    assert bv.post(str(gh), "asimov-agent/llgenie", 2035, HEAD, GREEN, "approve",
                   "asimov-agent") == 0
    assert len(_comments_written(log)) == 1


def test_post_approve_refuses_a_run_that_is_not_at_the_head(tmp_path):
    """A run id that never measured this head is not an evidence anchor, even if it was green (#2035).

    `--run` belonging to a DIFFERENT head (or a phantom id) must be refused for an approve verdict —
    the whole point of the slot is that it names the run that measured THIS tree.
    """
    # Given a head whose only run has a different id than the one cited
    gh = _fake_gh(tmp_path, runs=[{"id": RED, "status": "completed", "conclusion": "failure"}])
    log = tmp_path / "gh.log"

    # When  an approve verdict cites a run id that is not among this head's runs
    rc = bv.post(str(gh), "asimov-agent/llgenie", 2035, HEAD, OTHER_HEAD_RUN, "approve",
                 "asimov-agent")

    # Then  it is refused and nothing is written
    assert rc == 2
    assert not _comments_written(log)


def test_a_changes_verdict_can_cite_any_run(tmp_path):
    """A `changes` verdict names the run that found the problem, so it is not green-gated (#2035).

    Only the ACCEPTING direction proves the tree green; a changes verdict may cite a red run.
    """
    # Given a head whose run concluded failure
    gh = _fake_gh(tmp_path, runs=[{"id": RED, "status": "completed", "conclusion": "failure"}])
    log = tmp_path / "gh.log"

    # When  a changes verdict cites that red run
    rc = bv.post(str(gh), "asimov-agent/llgenie", 2035, HEAD, RED, "changes", "asimov-agent")

    # Then  it IS posted (the problem-run is exactly what a changes verdict names)
    assert rc == 0
    assert len(_comments_written(log)) == 1


def test_the_workflow_run_resolution_is_pinned_to_concluded_success(tmp_path):
    """review-verdict.yml must resolve the marker's run as a concluded-SUCCESS run, never the newest
    completed run whatever its conclusion (#2035). A head whose newest completed run failed but an
    older one succeeded must cite the GREEN id.

    The resolution step's jq is the pin — it must select `status == "completed"` AND
    `conclusion == "success"`. Dropping the conclusion filter (a future edit could) must flip this red.
    """
    wf_path = REPO / ".github" / "workflows" / "review-verdict.yml"
    text = wf_path.read_text()

    # When  the run-resolution jq is read
    # Then  it requires a concluded-SUCCESS run, and does not select newest-completed no matter what
    assert 'select(.status=="completed" and .conclusion=="success")' in text, (
        "review-verdict.yml's run-resolution must select .status==\"completed\" AND "
        ".conclusion==\"success\" so an approve verdict never cites a red run (issue #2035)."
    )

    # And  dropping the conclusion filter flips this RED (the guard reads the shape, not a fact told it)
    mutated = text.replace('select(.status=="completed" and .conclusion=="success")',
                           'select(.status=="completed")')
    assert mutated != text
    assert 'select(.status=="completed" and .conclusion=="success")' not in mutated


# ---------------------------------------------------------------------------
# the wiring guard (issue #1550): the producer ships, but a future producer must
# never again exist with NO caller. At least one lane behaviour or one workflow
# must run `make bot-verdict VERDICT=... HEAD=... RUN=... REPO=... PR=...`.
# ---------------------------------------------------------------------------
import re as _re

import yaml as _yaml

#: A caller runs the producer with every argument the make target requires. The head is a full 40-hex
#: sha and the run is the id that measured it (#1551), never a placeholder.
_CALLER = _re.compile(
    r"make\s+bot-verdict\s+(?=[^#]*(?:VERDICT|verdict))(?=[^#]*(?:HEAD|head))\s*"
    r"(?=[^#]*(?:RUN|run))(?=[^#]*(?:PR|pr))",
    _re.M)


def _caller_files(root: "Path") -> "list[Path]":
    """The workflow and lane files that invoke `make bot-verdict` (derived, never hand-listed)."""
    return sorted(
        [p for p in (root / ".github" / "workflows").glob("*.yml") if _CALLER.search(p.read_text())]
        + [p for p in (root / "agents").rglob("*.md") if _CALLER.search(p.read_text())]
        + [p for p in (root / "scripts").glob("*.py") if _CALLER.search(p.read_text())])


def _caller_job_lacks_checkout(root: "Path") -> "list[tuple[str, str]]":
    """(workflow, job) for every WORKFLOW caller whose invoking job has no checkout step (#1565).

    The text-probe above proves a file *calls* `make bot-verdict`, but a workflow that runs the make
    in an empty workspace still fails ("No rule to make target 'bot-verdict'") — the call alone does
    not make the producer runnable online. A workflow caller is runnable only when the JOB that
    invokes `make bot-verdict` first checks out the repo (a SHA-pinned `actions/checkout` step).
    Parsed from the workflow's own steps, never an assumed job name.
    """
    bad: "list[tuple[str, str]]" = []
    for p in (root / ".github" / "workflows").glob("*.yml"):
        if not _CALLER.search(p.read_text()):
            continue
        wf = _yaml.safe_load(p.read_text())
        for job_name, job in (wf.get("jobs") or {}).items():
            job_steps = job.get("steps") or []
            if not any("make bot-verdict" in str(s.get("run", "")) for s in job_steps):
                continue            # not the job that invokes the producer
            if not any(str(s.get("uses", "")).startswith("actions/checkout@") for s in job_steps):
                bad.append((p.name, job_name))
    return sorted(bad)


def test_the_producer_has_at_least_one_caller_on_the_real_tree():
    """`make bot-verdict` is not definition-only: a workflow or lane actually runs it (issue #1550).

    #852 shipped the producer, consumer, docs and tests — and no caller. Everyone agreed the verdict
    must reach the merge decision, and nothing ever wrote it. This is the pin: if every caller is
    deleted, this test fails by construction (proved below against a tree without the caller).
    """
    assert _caller_files(REPO), (
        "the bot-verdict producer has no caller anywhere under .github/workflows/, agents/ or "
        "scripts/ - a producer without a caller is a control that does not exist (issue #1550). "
        "Wire one: a lane or workflow must run `make bot-verdict VERDICT=... HEAD=<sha> RUN=<id> "
        "REPO=... PR=<n>` for the review verdict at the exact head judged."
    )


def test_the_wiring_guard_fails_when_the_caller_is_removed(tmp_path):
    """Removing the callers reds the guard: the wiring is pinned, not just the parser (#1550).

    The real-tree test passes because a caller exists. Deleting every caller (as a future edit
    could) must flip it to RED — this proves the guard reads the callers rather than a fact it was
    told. A tree WITHOUT the caller is a tree `test_the_producer_has_at_least_one_caller` is MISSING;
    running its own assertion against that tree must raise.
    """
    # Given a copy of this repo's workflows with every `make bot-verdict` caller removed
    root = tmp_path / "repo"
    (root / ".github" / "workflows").mkdir(parents=True)
    (root / "agents").mkdir(parents=True)
    (root / "scripts").mkdir(parents=True)
    for p in (REPO / ".github" / "workflows").glob("*.yml"):
        if _CALLER.search(p.read_text()):
            continue                        # remove every caller
        (root / ".github" / "workflows" / p.name).write_text(p.read_text())

    # When  the guard's own assertion runs against that caller-less tree
    raised = False
    try:
        assert _caller_files(root), (
            "the bot-verdict producer has no caller - a producer without a caller is a control "
            "that does not exist (issue #1550)."
        )
    except AssertionError:
        raised = True
    assert raised, "the guard did not fail on a tree with every caller removed"


def test_a_workflow_caller_job_checks_out_before_make_bot_verdict():
    """A workflow caller must check out the repo in the SAME job that runs `make bot-verdict` (#1565).

    The tree-probe above proves a caller *exists*, but review-verdict's `record` job ran make in an
    empty workspace — no checkout — and failed with `No rule to make target 'bot-verdict'` on every
    same-repo review (run 41418832262, PR #1563). A caller whose job does not check out the tree is
    exactly as dead as no caller at all: the marker it was built to write is never written. This pin
    holds the runtime: the WORKFLOW caller's invoking job must carry a checkout step.
    """
    assert not _caller_job_lacks_checkout(REPO), (
        "a workflow caller runs `make bot-verdict` in a job that has no checkout step — `make` runs "
        "in an empty workspace and dies with 'No rule to make target' on every event (issue #1565). "
        "Add a SHA-pinned `actions/checkout` step to that job before the make step."
    )


def test_the_checkout_guard_reds_when_a_workflow_caller_job_lacks_checkout(tmp_path):
    """Removing the checkout from a caller's invoking job reds the guard (#1565).

    The real-tree test passes because review-verdict's `record` job now checks out first. Deleting the
    checkout from that job (leaving the make call intact — a future edit could do exactly this) must
    flip it to RED, so the guard reads the job's steps rather than a fact the test was told alongside.
    """
    # Given a copy of the workflows with every `make bot-verdict` caller's checkout step removed
    root = tmp_path / "repo"
    (root / ".github" / "workflows").mkdir(parents=True)
    for p in (REPO / ".github" / "workflows").glob("*.yml"):
        if not _CALLER.search(p.read_text()):
            (root / ".github" / "workflows" / p.name).write_text(p.read_text())
            continue
        wf = _yaml.safe_load(p.read_text())
        for job in (wf.get("jobs") or {}).values():
            steps = job.get("steps") or []
            if not any("make bot-verdict" in str(s.get("run", "")) for s in steps):
                continue
            job["steps"] = [
                s for s in steps
                if not str(s.get("uses", "")).startswith("actions/checkout@")
            ]                                       # remove the checkout, keep the make call
        (root / ".github" / "workflows" / p.name).write_text(_yaml.safe_dump(wf, sort_keys=False))

    # When  the guard runs against that checkout-less tree
    bad = _caller_job_lacks_checkout(root)

    # Then  it names the caller whose job lost its checkout
    assert bad, (
        "the checkout guard did not fail on a workflow caller whose invoking job had its checkout "
        "removed — the wiring pin must hold the runtime, not just the call (issue #1565)."
    )


# --- verdict write-back claim (issue #3272) -------------------------------------------------
# A write-back re-pins prose onto a head. Before it starts, the reviewer announces the work on the
# PR with a `bot-claim:` naming the verdict, ttl and run/task id; the head is re-measured at write
# time; a done/expired claim frees the PR. Every direction below runs the real gate with injected
# comments/head/clock — no network, no mock of the module under test.

NOW = dt.datetime(2026, 11, 29, 8, 0, tzinfo=dt.timezone.utc)
STAMP = "2026-11-29T08:00:00Z"


def _claim(at=STAMP, bot=bv.REVIEWER_BOT, ttl=120, run="t_85e4f6f2", work="verdict"):
    return {"body": (f"<!-- bot-claim: {bot} {at} {work} ttl={ttl}m run={run} -->\n\n"
                     "writing the trusted verdict")}


def _done(at=STAMP, bot=bv.REVIEWER_BOT, what="done"):
    return {"body": f"<!-- bot-done: {bot} {at} {what} -->"}


def test_the_claim_marker_round_trips_and_names_the_verdict_work():
    """The producer and the gate share one marker shape; the work and ttl are in it."""
    # Given a verdict claim with a task id
    text = bv.claim_marker(bv.REVIEWER_BOT, STAMP, 45, "t_85e4f6f2")

    # When  the gate parses it
    found = bv.CLAIM_RE.search(text)

    # Then  bot / stamp / work / ttl / run all survive the round trip
    assert found is not None, text
    assert (found.group("bot"), found.group("at"), found.group("work")) == (
        "llgenie-pr-reviever", STAMP, "verdict")
    assert (found.group("ttl"), found.group("run")) == ("45", "t_85e4f6f2")


def test_a_write_back_without_a_claim_is_refused():
    """No claim, no write-back: the gate is the thing that rejects the unannounced verdict."""
    # Given a PR at the judged head whose thread has no reviewer claim (files drive the gate: no gh)

    # When  the claim check runs against that thread
    ok, why, claim = bv.claim_precheck([{"body": "BOT · working on #3272 — prose only"}],
                                       HEAD, HEAD, now=NOW)

    # Then  it refuses, names the missing claim, and returns no claim record
    assert ok is False and claim is None and "no live" in why


def test_a_live_verdict_claim_allows_the_write_back():
    """A live claim naming the verdict, ttl and task id clears the gate at the judged head."""
    # Given a live claim at the head that was judged
    comments = [_claim()]

    # When  the gate re-measures the same head
    ok, why, claim = bv.claim_precheck(comments, HEAD, HEAD, now=NOW)

    # Then  the write-back proceeds and the run/task id is the one in the marker
    assert ok is True, why
    assert claim["run"] == "t_85e4f6f2" and claim["work"] == "verdict"


def test_a_done_claim_frees_the_pr():
    """The release is load-bearing: once `bot-done:` lands, the same head needs a new claim."""
    # Given a claim followed by its release
    comments = [_claim(), _done(at="2026-11-29T08:01:00Z")]

    # When  a write-back is attempted at the same head
    ok, why, claim = bv.claim_precheck(comments, HEAD, HEAD, now=NOW)

    # Then  it is refused with the release, and no claim authorises it
    assert ok is False and claim is None and "bot-done" in why


def test_an_expired_claim_frees_the_pr():
    """ttl is a deadline, not a decoration: a stale claim cannot sit on a PR forever."""
    # Given a claim whose 30m window closed an hour ago
    comments = [_claim(at="2026-11-29T07:00:00Z", ttl=30)]

    # When  the gate runs at 08:00Z
    ok, why, claim = bv.claim_precheck(comments, HEAD, HEAD, now=NOW)

    # Then  it refuses with the expiry, so the PR cannot be parked on a dead marker
    assert ok is False and claim is None and "expired" in why


def test_a_moved_head_is_refused_even_with_a_live_claim():
    """Re-measure at write time: a live claim on an old head is exactly the #3262 failure."""
    # Given a live verdict claim and a head that moved mid-write-back
    comments = [_claim()]

    # When  headRefOid no longer matches the head the verdict was judged at
    ok, why, claim = bv.claim_precheck(comments, "abcdefabcdefabcdefabcdefabcdefabcdef", HEAD,
                                       now=NOW)

    # Then  it refuses with a head-correction note; the claim does not grant a stale re-pin
    assert ok is False and claim is None and "head moved" in why and "head-correction" in why


def test_another_bots_claim_does_not_authorise_this_reviewer():
    """A claim is a statement by one bot; another lane's marker cannot cover this write-back."""
    # Given a live claim from the rebase bot, not the reviewer
    comments = [_claim(bot="rebase-bot")]

    # When  the reviewer tries to write back
    ok, why, claim = bv.claim_precheck(comments, HEAD, HEAD, now=NOW)

    # Then  it refuses — the marker must be the reviewer's own
    assert ok is False and claim is None and "no live" in why


def test_claim_command_posts_the_marker_and_done_command_releases_it(tmp_path):
    """The two CLI commands put the exact marker/release on the thread the gate reads."""
    # Given a fake gh and a PR
    gh = _fake_gh(tmp_path)
    log = tmp_path / "gh.log"

    # When  the reviewer claims, then releases
    rc1 = bv.claim_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, 45,
                       "t_85e4f6f2", at=NOW)
    rc2 = bv.done_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, "done", at=NOW)

    # Then  one claim comment and one bot-done comment were written, both machine-readable
    bodies = [c[c.index("--body") + 1] for c in _comments_written(log)]
    assert (rc1, rc2) == (0, 0) and len(bodies) == 2, bodies
    assert bv.CLAIM_RE.search(bodies[0]) and bv.DONE_RE.search(bodies[1])
    assert "run=t_85e4f6f2" in bodies[0] and "ttl=45m" in bodies[0]


def test_claim_check_cli_refuses_an_unclaimed_head(tmp_path):
    """The gate a reviewer calls before a write-back exits 2, not 0, when no claim holds."""
    # Given a head file and an empty comment thread
    (tmp_path / "head").write_text(HEAD + "\n")
    (tmp_path / "comments.json").write_text("[]")

    # When  claim-check runs against it
    rc = bv.main(["claim-check", "--repo", "asimov-agent/llgenie", "--pr", "3272",
                  "--head", HEAD, "--comments-file", str(tmp_path / "comments.json"),
                  "--head-file", str(tmp_path / "head")])

    # Then  the process refuses the write-back
    assert rc == 2

def test_a_release_names_the_claim_it_closes(tmp_path):
    """A release must publish the END state of the run it closes (#5030).

    A `bot-done` that names no run is invisible to every CI lane: it has no kanban board to ask, so
    a task-id claim reads as held until its TTL expires. The writer has the token - the claim it
    posted - so the release must carry it.
    """
    # Given a live claim on a kanban task id
    gh = _fake_gh(tmp_path)
    log = tmp_path / "gh.log"
    rc1 = bv.claim_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, 45,
                       "t_85e4f6f2", at=NOW)
    # When  the reviewer releases it without spelling the run
    rc2 = bv.done_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, "done", at=NOW)

    # Then  the release carries the claim's token, and the shared reader sees the run closed
    bodies = [c[c.index("--body") + 1] for c in _comments_written(log)]
    done = bv.DONE_RE.search(bodies[-1])
    assert (rc1, rc2) == (0, 0) and done, bodies
    assert done.group("run") == "t_85e4f6f2", bodies[-1]
    closed = bc.closed_runs([{"body": bodies[-1]}])
    assert closed == {"t_85e4f6f2": NOW.replace(microsecond=0)}, closed


def test_a_release_with_no_claim_to_close_carries_no_token(tmp_path):
    """Releasing without a live claim still releases; it just publishes no end state (#5030)."""
    # Given an empty thread
    gh = _fake_gh(tmp_path)
    log = tmp_path / "gh.log"

    # When  a release is written with no claim in the thread
    rc = bv.done_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, "gave-up", at=NOW)
    body = _comments_written(log)[-1]
    body = body[body.index("--body") + 1]

    # Then  it parses as a release, names no run, and publishes nothing
    assert rc == 0 and bv.DONE_RE.search(body) and "run=" not in body, body
    assert bc.closed_runs([{"body": body}]) == {}


def test_an_explicit_run_overrides_the_thread_token(tmp_path):
    """`--run` is the escape hatch when the release closes a claim posted by another leg."""
    # Given a claim whose token is a decimal Actions run id
    gh = _fake_gh(tmp_path)
    log = tmp_path / "gh.log"
    bv.claim_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, 45, RUN, at=NOW)

    # When  the release names a different token
    bv.done_cmd(str(gh), "asimov-agent/llgenie", 3272, bv.REVIEWER_BOT, "done", at=NOW,
                run="t_9a1b2c3d")
    call = _comments_written(log)[-1]
    body = call[call.index("--body") + 1]

    # Then  the marker carries the token the caller gave, not the thread's
    assert bv.DONE_RE.search(body).group("run") == "t_9a1b2c3d", body

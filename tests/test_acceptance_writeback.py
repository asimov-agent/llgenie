"""The acceptance write-back seam (issue #1644): a review verdict ticks the boxes it proved.

Everything here is the real module — `tick_acceptance` / `acceptance_items` / `BodyError` are the
product. Nothing in `scripts/acceptance_writeback.py` talks to the network or to `gh` inside the
pure transformation; the `gh` wrapper behind `main` is exercised here only through a hermetic
fake-`gh` shim (#2288: the live `writeback` proves every cited run GREEN before a tick is written).

The two acceptance criteria under proof (issue #1644):

* a merged-and-reviewed issue carries `- [x]` where the reviewing verdict proved it, while an
  item the verdict did NOT prove stays `- [ ]` and is named `proven:/unproven:`;
* an auto-merged-only case (#1088-class, no reviewer verdict) never ticks anything — the seam
  requires an explicit `proven` list, so the absence of a verdict is an error, not a silent tick.

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

from scripts import acceptance_writeback as aw

#: #2288 grammar floor: every verdict-ref must name a 7–40 hex head sha. `abc1234567` is that token.
VERDICT = "llgenie-pr-reviever review=42 head=abc1234567 run=99"

# A body in the repository's six-section shape (issue #745) with three acceptance criteria.
BODY = (
    "## Problem\np\n\n## Why it matters\nw\n\n## How we fix it\n1. a\n2. b\n\n"
    "## Benefit\nb\n\n## Acceptance criteria\n\n- [ ] criterion one\n- [ ] criterion two proves it\n"
    "- [ ] criterion three\n\n## Technical\n\n- where: x\n"
)


def test_merged_and_reviewed_issue_carries_ticks_where_the_verdict_proved():
    """Verifying items 1 and 3 ticks exactly them; item 2 stays unticked and is named."""

    # Given a body whose issue was merged after a reviewer verified criteria 1 and 3
    # When  the write-back runs with those items proved
    out = aw.tick_acceptance(BODY, {1, 3}, VERDICT)

    # Then  the proved items are `- [x]` with the verdict reference, item 2 stays `- [ ]`
    assert "- [x] criterion one  (proven: " + VERDICT + ")" in out
    assert "- [x] criterion three  (proven: " + VERDICT + ")" in out
    assert "- [ ] criterion two proves it\n" in out
    # and item 2 (the unproven one) is named in a trailing bullet
    assert "unproven: 2. criterion two proves it" in out

    # The rest of the body is untouched (the six-section shape still holds).
    assert aw.issue_body.missing(out) == []


def test_all_proved_ticks_every_box():
    """A full reviewer verdict (all items) leaves no unticked box and no unproven list."""

    out = aw.tick_acceptance(BODY, {1, 2, 3}, VERDICT)

    assert out.count("- [x]") == 3
    assert "- [ ]" not in out
    assert "unproven:" not in out


def test_auto_merged_only_never_ticks_anything():
    """An #1088-class merge (no reviewer verdict) cannot tick: an empty `proven` is refused.

    The seam is driven by the verdict, not the merge — so the absence of a verdict is a
    contradiction (nothing to transcribe), surfaced as a `BodyError`, never a silent no-op.
    """

    with pytest.raises(aw.BodyError):
        aw.tick_acceptance(BODY, set(), VERDICT)


def test_out_of_range_proven_is_named():
    """Providing a position that is not an acceptance item is an error that names the range."""

    with pytest.raises(aw.BodyError):
        aw.tick_acceptance(BODY, {4}, VERDICT)


def test_no_acceptance_section_is_refused():
    """A body without `## Acceptance criteria` is not writable-shaped; the seam refuses."""

    stripped = BODY.replace("## Acceptance criteria", "## Acceptance-result")
    with pytest.raises(aw.BodyError):
        aw.tick_acceptance(stripped, {1}, VERDICT)


def test_idempotent_on_a_ticked_body():
    """Running the write-back twice does not double-tick or duplicate the provenance bullet."""

    once = aw.tick_acceptance(BODY, {1, 3}, VERDICT)
    twice = aw.tick_acceptance(once, {1, 3}, VERDICT)

    assert twice == once
    assert twice.count("- [x]") == 2


def test_check_command_requires_both_tick_and_untick():
    """The `check` contract: after a real write-back, a box was ticked AND one stayed unticked
    (the honest contrast to a fully #1088-auto-merged issue)."""

    # A write-back that ticks everything is still a legal PATCH, but `check` is the honest
    # reviewer-shaped gate: it refuses a body where nothing stayed unticked.
    out = aw.tick_acceptance(BODY, {1, 3}, VERDICT)
    assert "- [x]" in out and "- [ ]" in out


# --- issue #1802: a suffixed acceptance heading must still tick (lenient prefix match) ---

# A real reported shape (issue #1800): the producer authored `## Acceptance criteria (what
# closing means)`; the exact-match seam previously reds with "no section" on it.
BODY_SUFFIX = (
    "## Problem\np\n\n## Why it matters\nw\n\n## How we fix it\n1. a\n2. b\n\n"
    "## Benefit\nb\n\n## Acceptance criteria (what closing means)\n\n"
    "- [ ] criterion one\n- [ ] criterion two proves it\n- [ ] criterion three\n"
    "- [ ] criterion four\n- [ ] criterion five\n\n## Technical\n\n- where: x\n"
)


def test_suffix_acceptance_heading_ticks_all_proved():
    """A `## Acceptance criteria (what closing means)` heading still ticks items 1-5."""

    out = aw.tick_acceptance(BODY_SUFFIX, {1, 2, 3, 4, 5}, VERDICT)

    assert out.count("- [x]") == 5
    assert "- [ ]" not in out
    assert "unproven:" not in out
    for word in ("one", "two proves it", "three", "four", "five"):
        assert f"- [x] criterion {word}  (proven: {VERDICT})" in out


def test_suffix_heading_leaves_unproven_unticked():
    """A partial verdict on a suffixed heading ticks only the proved items and names the rest."""

    out = aw.tick_acceptance(BODY_SUFFIX, {1, 5}, VERDICT)

    assert "- [x] criterion one  (proven: " + VERDICT + ")" in out
    assert "- [x] criterion five  (proven: " + VERDICT + ")" in out
    assert "- [ ] criterion two proves it\n" in out
    assert "unproven: 2. criterion two proves it" in out


def test_suffix_heading_itself_is_preserved():
    """The seam ticks boxes under a suffixed heading but never rewrites the heading text.

    The producer's human-readable heading `## Acceptance criteria (what closing means)`
    survives verbatim — the write-back mutates only the checkbox lines, not headings."""

    out = aw.tick_acceptance(BODY_SUFFIX, {1, 3}, VERDICT)

    assert "## Acceptance criteria (what closing means)" in out
    assert out.count("- [x]") == 2
    assert "- [ ] criterion two proves it\n" in out


def test_unrelated_earlier_checkbox_is_never_ticked():
    """A checkbox under an earlier, differently-named section is not an acceptance criterion.

    The lenient match must not flank outward: `## Acceptance-result` (not starting with
    `Acceptance criteria`) is not the acceptance section, so its `- [ ]` must survive.
    """

    earlier_checkbox_body = (
        "## Problem\np\n\n## Why it matters\nw\n\n## How we fix it\n1. a\n2. b\n\n"
        "## Acceptance-result (a different section)\n\n- [ ] not a criterion\n\n"
        "## Acceptance criteria\n\n- [ ] criterion one\n- [ ] criterion two\n\n"
        "## Technical\n\n- where: x\n"
    )

    out = aw.tick_acceptance(earlier_checkbox_body, {1, 2}, VERDICT)

    # The unrelated `- [ ] not a criterion` survived; the two real criteria are ticked.
    assert "- [ ] not a criterion\n" in out
    assert "- [x] criterion one  (proven: " + VERDICT + ")" in out
    assert "- [x] criterion two  (proven: " + VERDICT + ")" in out


def test_missing_section_canary_names_actual_headings():
    """A body with no acceptance heading reds with a canary naming what IS present.

    The root cause (a spelling variant) is distinguishable from total absence by the
    message listing the headings actually found (issue #1802)."""

    no_acceptance = (
        "## Problem\np\n\n## Why it matters\nw\n\n## How we fix it\n1. a\n2. b\n\n"
        "## Benefit\nb\n\n## Technical\n\n- where: x\n"
    )

    with pytest.raises(aw.BodyError) as ei:
        aw.acceptance_items(no_acceptance)
    msg = str(ei.value)
    assert "no `## Acceptance criteria`" in msg
    assert "found headings:" in msg
    assert "Problem" in msg and "Technical" in msg


# --- issue #2288: the seam refuses evidence it cannot vouch for -------------------------------

#: A verdict-ref carrying only decimal ids (reviewer name, review id, short comment/run ids):
#: none of them can be re-checked against a revision, so the seam must refuse one.
NO_SHA_REF = "reviewer=llgenie-pr-reviever review=42 comment=180 run=99"


def _fake_gh(tmp_path, runs: dict, issue_body: str = "", drop_run: bool = False,
             closing_prs: list | None = None, check_runs: list | None = None,
             head_sha: str = "abc1234567"):
    """Hermetic fake `gh`: answers `actions/runs/<id>` / `issue view` / the PATCH, logs every call.

    `runs` maps a run id to (status, conclusion, head_sha); a None entry makes the run unreadable
    (exit 1). Every argv is appended to calls.log so tests can assert what WAS and WAS NOT called.
    `drop_run=True` simulates the #3503 defect: the PATCH lands the body with the `run=<id>`
    token stripped, so the write-back's own read-back must catch the lost evidence.
    `closing_prs` / `check_runs` (issue #3528) feed the vehicle guard's `pr list` and
    `commits/<sha>/check-runs` reads.
    """
    (tmp_path / "runs.json").write_text(json.dumps(runs))
    (tmp_path / "issue.json").write_text(issue_body)
    (tmp_path / "prs.json").write_text(json.dumps(closing_prs or []))
    (tmp_path / "checks.json").write_text(json.dumps(check_runs or []))
    (tmp_path / "head.json").write_text(json.dumps({"headRefOid": head_sha}))
    (tmp_path / "calls.log").write_text("")  # exists from setup: a zero-call run reads empty, not missing
    gh = tmp_path / "gh"
    gh.write_text(
        "#!/usr/bin/env python3\n"
        "import json, os, re, sys\n"
        "D = os.path.dirname(os.path.abspath(__file__))\n"
        "DROP = " + ("True" if drop_run else "False") + "\n"
        "def p(n):\n"
        "    return os.path.join(D, n)\n"
        "with open(p('calls.log'), 'a') as fh:\n"
        "    fh.write(' '.join(sys.argv[1:]) + '\\n')\n"
        "a = sys.argv[1:]\n"
        "if a[:2] == ['pr', 'list']:\n"
        "    print(open(p('prs.json')).read())\n"
        "    sys.exit(0)\n"
        "if a[:2] == ['pr', 'view']:\n"
        "    print(open(p('head.json')).read())\n"
        "    sys.exit(0)\n"
        "if a[:1] == ['api'] and 'check-runs' in ' '.join(a):\n"
        "    print(json.dumps({'check_runs': json.loads(open(p('checks.json')).read())}))\n"
        "    sys.exit(0)\n"
        "if a[:1] == ['api'] and any('actions/runs/' in t for t in a):\n"
        "    rid = [t for t in a if 'actions/runs/' in t][0].rsplit('/', 1)[-1]\n"
        "    rec = json.loads(open(p('runs.json')).read()).get(rid)\n"
        "    if rec is None:\n"
        "        sys.exit(1)\n"
        "    print('%s\\t%s\\t%s' % (rec[0], rec[1], rec[2]))\n"
        "    sys.exit(0)\n"
        "if a[:2] == ['issue', 'view']:\n"
        "    print(json.dumps({'body': open(p('issue.json')).read()}))\n"
        "    sys.exit(0)\n"
        "if a[:1] == ['api'] and 'PATCH' in a:\n"
        "    bodies = [t[5:] for t in a if t.startswith('body=')]\n"
        "    if not bodies:\n"
        "        sys.exit(1)\n"
        "    body = bodies[0]\n"
        "    if DROP:\n"
        "        body = re.sub(r' run=\\d+', '', body)\n"
        "    open(p('issue.json'), 'w').write(body)\n"
        "    sys.exit(0)\n"
        "sys.exit(1)\n"
    )
    gh.chmod(0o755)
    return gh, tmp_path / "calls.log", tmp_path / "issue.json"


def test_verdict_ref_without_a_head_sha_is_refused_before_the_body_is_touched():
    """Grammar floor (#2288): decimal ids name no measured tree; the seam refuses the ref."""

    with pytest.raises(aw.BodyError) as ei:
        aw.tick_acceptance(BODY, {1}, NO_SHA_REF)
    msg = str(ei.value)
    assert "no measured head sha" in msg and "#2288" in msg


def test_head_sha_grammar_accepts_a_seven_char_token():
    """A 7-hex head token satisfies the floor: the #1644 append-only tick lands unchanged."""

    ref = "reviewer=rr comment=180 head=abc1234 run=99"
    out = aw.tick_acceptance(BODY, {1}, ref)
    assert f"- [x] criterion one  (proven: {ref})" in out


def test_apply_command_enforces_the_floor_with_no_network(tmp_path):
    """The offline `apply` command carries the same grammar floor — no gh call, same refusal."""

    f = tmp_path / "body.md"
    f.write_text(BODY)
    with pytest.raises(aw.BodyError) as ei:
        aw.main(["apply", "--body-file", str(f), "--proven", "1", "--verdict-ref", NO_SHA_REF])
    assert "#2288" in str(ei.value)


def test_assert_runs_green_accepts_a_completed_success_run(tmp_path):
    gh, calls, _ = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567" + "0" * 30)})
    aw.assert_runs_green(str(gh), "o/r", "reviewer=rr head=abc1234567 run=99")
    assert "actions/runs/99" in calls.read_text()


def test_assert_runs_green_refuses_a_failure_run(tmp_path):
    gh, _, _ = _fake_gh(tmp_path, {"99": ("completed", "failure", "abc1234567" + "0" * 30)})
    with pytest.raises(aw.BodyError) as ei:
        aw.assert_runs_green(str(gh), "o/r", "reviewer=rr head=abc1234567 run=99")
    assert "run 99 concluded `failure`" in str(ei.value) and "#2288" in str(ei.value)


def test_assert_runs_green_refuses_a_run_that_never_concluded(tmp_path):
    gh, _, _ = _fake_gh(tmp_path, {"99": ("in_progress", "", "abc1234567" + "0" * 30)})
    with pytest.raises(aw.BodyError):
        aw.assert_runs_green(str(gh), "o/r", "reviewer=rr head=abc1234567 run=99")


def test_assert_runs_green_refuses_an_unreadable_run(tmp_path):
    gh, _, _ = _fake_gh(tmp_path, {"99": None})
    with pytest.raises(aw.BodyError) as ei:
        aw.assert_runs_green(str(gh), "o/r", "reviewer=rr head=abc1234567 run=99")
    assert "unreadable" in str(ei.value) and "#2288" in str(ei.value)


def test_assert_runs_green_never_looks_up_a_ref_citing_no_run(tmp_path):
    """Refs in the reviewer/comment + head-sha form have nothing to look up: zero gh calls."""

    gh, calls, _ = _fake_gh(tmp_path, {})
    aw.assert_runs_green(str(gh), "o/r", "reviewer=rr comment=180 head=abc1234567")
    assert calls.read_text() == ""


def test_writeback_refuses_a_red_cited_run_before_any_fetch_or_patch(tmp_path):
    """The AC proof (#2288): a red run stops `writeback` BEFORE the body fetch AND before the PATCH."""

    gh, calls, store = _fake_gh(
        tmp_path, {"42": ("completed", "failure", "abc1234567" + "0" * 30)}, issue_body=BODY)
    with pytest.raises(aw.BodyError) as ei:
        aw.main(["writeback", "--issue", "1", "--proven", "1,2,3",
                 "--verdict-ref", "reviewer=rr comment=180 head=abc1234567 run=42",
                 "--repo", "o/r", "--gh", str(gh)])
    assert "failure" in str(ei.value)
    log = calls.read_text()
    assert "actions/runs/42" in log       # the lookup happened
    assert "issue view" not in log        # the body was never fetched
    assert "PATCH" not in log             # no tick was written
    assert store.read_text() == BODY      # the issue body is byte-identical to the untouched input


def test_writeback_lands_when_the_cited_run_is_green(tmp_path):
    """Positive control: a completed `success` run lets the write-back fetch, tick, and PATCH once."""

    gh, calls, store = _fake_gh(
        tmp_path, {"42": ("completed", "success", "abc1234567" + "0" * 30)}, issue_body=BODY)
    rc = aw.main(["writeback", "--issue", "1", "--proven", "1,2,3",
                  "--verdict-ref", "reviewer=rr comment=180 head=abc1234567 run=42",
                  "--repo", "o/r", "--gh", str(gh)])
    assert rc == 0
    assert "PATCH" in calls.read_text()
    assert store.read_text().count("- [x]") == 3


# --- issue #3503: write, then read back — the stamp must survive the write -----------------------

GREEN_42 = {"42": ("completed", "success", "abc1234567" + "0" * 30)}
REF_42 = "reviewer=rr comment=180 head=abc1234567 run=42"


def test_readback_reds_when_the_written_body_drops_the_run_token(tmp_path):
    """Negative control (#3503 AC3): a PATCH that lands without the cited run token is refused,
    naming the body and the missing token — a write-back is not done until its evidence reads back."""

    gh, calls, store = _fake_gh(tmp_path, GREEN_42, issue_body=BODY, drop_run=True)
    with pytest.raises(aw.BodyError) as ei:
        aw.main(["writeback", "--issue", "1", "--proven", "1,2,3",
                 "--verdict-ref", REF_42, "--repo", "o/r", "--gh", str(gh)])
    msg = str(ei.value)
    assert "read-back of issue #1" in msg and "run=42" in msg and "#3503" in msg
    log = calls.read_text()
    assert "PATCH" in log              # the write happened
    assert "issue view" in log         # ... and was re-read before the step returned
    assert "run=42" not in store.read_text()  # the durable body really lost the token


def test_readback_greens_when_the_body_keeps_every_token(tmp_path, capsys):
    """Restored control (#3503): the same write-back without the defect passes its read-back."""

    gh, calls, store = _fake_gh(tmp_path, GREEN_42, issue_body=BODY)
    rc = aw.main(["writeback", "--issue", "1", "--proven", "1,2,3",
                  "--verdict-ref", REF_42, "--repo", "o/r", "--gh", str(gh)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "read-back OK: issue #1" in out
    body = store.read_text()
    assert "run=42" in body and "abc1234567" in body and body.count("- [x]") == 3


def test_writeback_mirrors_the_pr_and_reads_both_bodies_back(tmp_path):
    """#3503 AC1 shape: issue and PR mirror are written from one verdict-ref and both verified."""

    gh, calls, store = _fake_gh(tmp_path, GREEN_42, issue_body=BODY)
    rc = aw.main(["writeback", "--issue", "1", "--pr", "2", "--proven", "1,2,3",
                  "--verdict-ref", REF_42, "--repo", "o/r", "--gh", str(gh)])
    assert rc == 0
    log = calls.read_text()
    assert "pulls/2" in log  # the PR mirror was PATCHed
    out = store.read_text()
    assert out.count("- [x]") == 3 and "run=42" in out


# --- issue #3528: the closing vehicle must be green at the head the tick rides on ---------------

CLOSING_PR = [{"number": 7, "body": "Fix the gate.\n\ncloses #42"}]
GREEN = {"name": "linux / unit", "status": "completed", "conclusion": "success", "id": 10}
RED = {"name": "linux / lint", "status": "completed", "conclusion": "failure", "id": 11}
IN_FLIGHT = {"name": "linux / unit", "status": "in_progress", "conclusion": None, "id": 12}


def test_the_vehicle_guard_is_not_vacuous(tmp_path):
    """Given a head whose newest attempt of a check completed red, the guard names it (issue #3528)."""

    gh, _, _ = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567")}, BODY,
                       closing_prs=CLOSING_PR, check_runs=[RED, GREEN])
    with pytest.raises(aw.BodyError) as exc:
        aw.assert_vehicle_green(str(gh), "o/r", 42)
    assert "pr 7" in str(exc.value) and "linux / lint" in str(exc.value)


def test_writeback_refuses_a_red_closing_vehicle_before_any_patch(tmp_path):
    """Given/When/Then: a red check at the open closing PR head refuses the tick and writes nothing."""

    gh, calls, store = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567")}, BODY,
                               closing_prs=CLOSING_PR, check_runs=[RED])
    with pytest.raises(aw.BodyError) as exc:
        aw.main(["writeback", "--issue", "42", "--proven", "1,2",
                 "--verdict-ref", VERDICT, "--gh", str(gh), "--repo", "o/r"])
    assert "#3528" in str(exc.value)
    assert "pr list" in calls.read_text()          # the vehicle was read
    assert "PATCH" not in calls.read_text()        # nothing was written
    assert store.read_text() == BODY               # the boxes stayed `- [ ]`


def test_writeback_passes_when_no_open_pr_closes_the_issue(tmp_path):
    """No vehicle means nothing to guard — the #2288 proof still decides the tick."""

    gh, calls, store = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567")}, BODY,
                               closing_prs=[{"number": 8, "body": "no closing keyword here"}],
                               check_runs=[RED])
    rc = aw.main(["writeback", "--issue", "42", "--proven", "1,2",
                  "--verdict-ref", VERDICT, "--gh", str(gh), "--repo", "o/r"])
    assert rc == 0 and "PATCH" in calls.read_text()
    assert store.read_text() == aw.tick_acceptance(BODY, {1, 2}, VERDICT)


def test_an_unjudged_head_is_not_a_red(tmp_path):
    """Negative control (#3528): `in_progress` is not a failure, so the tick proceeds."""

    gh, calls, _ = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567")}, BODY,
                           closing_prs=CLOSING_PR, check_runs=[IN_FLIGHT])
    rc = aw.main(["writeback", "--issue", "42", "--proven", "1,2",
                  "--verdict-ref", VERDICT, "--gh", str(gh), "--repo", "o/r"])
    assert rc == 0 and "PATCH" in calls.read_text()


def test_only_the_newest_attempt_of_a_check_decides_the_vehicle(tmp_path):
    """A close+reopen leaves older failed attempts in the listing; the newest attempt is the verdict."""

    gh, _, _ = _fake_gh(tmp_path, {"99": ("completed", "success", "abc1234567")}, BODY,
                       closing_prs=CLOSING_PR,
                       check_runs=[RED, {"name": "linux / lint", "status": "completed",
                                        "conclusion": "success", "id": 21}])
    assert aw.head_red_check_runs(str(gh), "o/r", "abc1234567") == []

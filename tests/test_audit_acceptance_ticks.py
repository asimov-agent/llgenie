"""The acceptance-tick audit and its supersession sweep (issue #2631, follow-up #2288).

`gh` is a recorded fake (the test must not post to GitHub); every classification,
renderer shape, and idempotence rule is exercised through the real argument
handling and the real JSON plumbing of `scripts/audit_acceptance_ticks.py`.

Scenarios map one-to-one onto
`openspec/changes/audit-tick-supersession/specs/acceptance-evidence/spec.md`.
"""
from __future__ import annotations

import json
import os
import stat
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

from scripts import audit_acceptance_ticks as aat
from scripts import verdict_roster

FAKE_GH = '''#!/usr/bin/env python3
import json, os, re, sys
args = sys.argv[1:]
fix = json.loads(open(os.environ["GH_FIXTURES"], encoding="utf-8").read())
posts_path = os.environ["GH_POSTS"]
def posts(entry):
    with open(posts_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + chr(10))
if args[:2] == ["api", "graphql"]:
    query = " ".join(args)
    if "pullRequests" in query:
        pages = fix.get("pr_pages", [])
        prs = [n for p in (pages[1:] if "after:" in query else pages[:1]) for n in p["nodes"]]
        print(json.dumps({"data": {"repository": {"pullRequests": {
            "pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": prs}}}}))
        raise SystemExit(0)
    page = fix["pages"][1:] if "after:" in query else fix["pages"][:1]
    last = {"data": {"repository": {"issues": {
        "pageInfo": {"hasNextPage": False, "endCursor": None},
        "nodes": [n for p in page for n in p["nodes"]]}}}}
    print(json.dumps(last))
    raise SystemExit(0)
if args[:3] == ["api", "-X", "POST"]:
    endpoint = args[3]
    num = int(re.search(r"/issues/(\\d+)/comments", endpoint).group(1))
    body = json.loads(open(args[args.index("--input") + 1], encoding="utf-8").read())["body"]
    posts({"post": num, "body": body})
    print("{}")
    raise SystemExit(0)
endpoint = args[1]
m = re.search(r"/actions/runs/(\\d+)$", endpoint)
if m:
    rid = m.group(1)
    if rid not in fix["runs"]:
        sys.stderr.write("HTTP 404: Not Found" + chr(10))
        raise SystemExit(1)
    print("\\t".join(fix["runs"][rid]))
    raise SystemExit(0)
m = re.search(r"/actions/runs\\?head_sha=([0-9a-f]+)", endpoint)
if m:
    print(json.dumps(fix.get("head_runs", {}).get(m.group(1), [])))
    raise SystemExit(0)
m = re.search(r"/issues/(\\d+)/comments$", endpoint)
if m:
    # The real endpoint returns comment OBJECTS; the fixture stores bodies.
    print(json.dumps([{"body": b} for b in fix["comments"].get(m.group(1), [])]))
    raise SystemExit(0)
m = re.search(r"/commits/([0-9a-f]+)/check-runs$", endpoint)
if m:
    sha = m.group(1)
    if sha not in fix.get("check_runs", {}):
        sys.stderr.write("HTTP 404: Not Found" + chr(10))
        raise SystemExit(1)
    print(json.dumps({"check_runs": fix["check_runs"][sha]}))
    raise SystemExit(0)
sys.stderr.write("unexpected gh call: " + " ".join(args) + chr(10))
raise SystemExit(1)
'''


def _fake_gh(tmp_path: Path, fixtures: dict) -> Path:
    """A recorded fake `gh` on PATH (first on PATH wins) reading a fixture file."""
    scripts = tmp_path / "bin"
    scripts.mkdir(parents=True, exist_ok=True)
    fake = scripts / "gh"
    fake.write_text(FAKE_GH, encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC | stat.S_IXGRP | stat.S_IXOTH)
    fixture_file = tmp_path / "fixtures.json"
    fixture_file.write_text(json.dumps(fixtures), encoding="utf-8")
    os.environ["GH_FIXTURES"] = str(fixture_file)
    os.environ["PATH"] = f"{scripts}{os.pathsep}{os.environ['PATH']}"
    os.environ["GH_POSTS"] = str(tmp_path / "posts.jsonl")
    return tmp_path


RED_CRIT = "- [x] the ghost mint stops (proven: run=43000000001 failure) closes #2472"
GREEN_CRIT = "- [x] the bump landed (proven: run=43000000002 success)"
UNREAD_CRIT = "- [x] the sweep reported a verdict (proven: run=43000000003)"

HEAD_A = "aaa1111" * 5  # 40 hex chars
HEAD_B = "bbb2222" * 5
HEAD_C = "ccc3333" * 5

# Head AAA… has green runs only for UNRELATED workflows: the cited CI never
# re-proves the criterion there. This is the shape measured on the real corpus.
FIXTURES = {
    "pages": [{"nodes": [
        {"number": 10, "body": f"## Acceptance criteria\n{RED_CRIT}\n{GREEN_CRIT}\n"},
        {"number": 11, "body": f"## Acceptance criteria\n{UNREAD_CRIT}\n"},
    ]}],
    "runs": {"43000000001": ["completed", "failure", HEAD_A, "CI (unit)"],
             "43000000002": ["completed", "success", HEAD_B, "CI (unit)"]},
    "head_runs": {HEAD_A: [{"id": 43111111111, "name": "nightly-sweep"}]},
    "comments": {},
}

RUN_STATES = {
    "43000000001": ["completed", "failure", HEAD_A, "CI (unit)"],
    "43000000003": ["unreadable", "", "", ""],
}


def _fixtures(**over) -> dict:
    f = json.loads(json.dumps(FIXTURES))
    f.update(over)
    return f


def _note(entries, run_states=None, head_green=None):
    return aat.render_supersede_note(
        10, entries,
        run_states if run_states is not None else RUN_STATES,
        head_green if head_green is not None else {HEAD_A: [{"id": 43111111111, "name": "nightly-sweep"}]},
    )


# ------------------------------------------------------------- audit classification


def test_stale_requires_every_cited_run_to_be_non_green(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    _fake_gh(tmp_path, _fixtures())
    roster = tmp_path / "roster.json"
    rc = aat.audit("o/r", roster, quiet=True)
    data = json.loads(roster.read_text())
    assert rc == 1  # stale ticks remain
    stale = {int(k): v for k, v in data["stale"].items()}
    assert sorted(stale) == [10, 11]
    assert [c[1] for c in stale[10]] == [["43000000001"]]  # the green criterion left the set
    assert data["ticked_criteria_citing_runs"] == 3
    assert data["run_states"]["43000000003"] == ["unreadable", "", "", ""]
    # the head survey runs for heads cited by stale criteria only (HEAD_A, not HEAD_B)
    assert list(data["head_green"]) == [HEAD_A]
    assert data["head_green"][HEAD_A] == [{"id": 43111111111, "name": "nightly-sweep"}]
    assert data["counting_method"] == aat.COUNTING_METHOD


def test_a_superseded_criterion_leaves_the_denominator(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    note = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])])
    _fake_gh(tmp_path, _fixtures(comments={"10": [note]}))
    roster = tmp_path / "roster.json"
    rc = aat.audit("o/r", roster, quiet=True)
    data = json.loads(roster.read_text())
    assert rc == 1  # issue 11 is still unsuperseded
    assert str(10) not in data["stale"]
    assert data["superseded"]["10"][0][0] == RED_CRIT.strip()


def test_all_superseded_audit_reports_zero_and_exits_zero(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    note10 = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])])
    note11 = _note([(UNREAD_CRIT.strip(), ["43000000003"], ["unreadable"])])
    _fake_gh(tmp_path, _fixtures(comments={"10": [note10], "11": [note11]}))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 0
    data = json.loads(roster.read_text())
    assert data["stale"] == {}
    assert sum(len(v) for v in data["superseded"].values()) == 2


# ------------------------------------------------------------------ note renderer


def test_the_note_is_marker_first_quoted_and_append_only():
    note = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])])
    assert note.startswith(aat.SUPERSEDE_MARKER)
    assert "- cited: run=43000000001 (failure)" in note
    assert f"> {RED_CRIT.strip()}" in note
    assert "ticks stay as written" in note
    assert "append-only" in note
    assert "AUDIT-2288" in note


def test_the_note_states_per_head_whether_the_cited_workflow_ever_went_green():
    # greens at the head belong to UNRELATED workflows: never re-proves the tick
    note = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])])
    headline = next(l for l in note.splitlines() if l.startswith("  head "))
    assert headline.startswith(f"  head {HEAD_A[:10]}")
    assert "CI (unit)) never went green at this head" in headline
    assert "nightly-sweep" in headline

    # no green run at all at the head
    note_none = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])], head_green={})
    assert f"  head {HEAD_A[:10]}: no completed/success run exists at this head" in note_none

    # the cited workflow itself has a green run at the head: the note names it
    note_same = _note(
        [(RED_CRIT.strip(), ["43000000001"], ["failure"])],
        head_green={HEAD_A: [{"id": 43222222222, "name": "CI (unit)"}]},
    )
    assert "green run(s) of the cited workflow at this head: 43222222222" in note_same

    # an unreadable run contributes no head line (no head recorded)
    note_unread = _note([(UNREAD_CRIT.strip(), ["43000000003"], ["unreadable"])])
    assert "  head " not in note_unread


def test_covered_criteria_only_reads_supersede_notes():
    plain = aat.AUDIT_MARKER + "\n> " + RED_CRIT.strip() + "\n"
    assert aat.covered_criteria([plain]) == set()
    supersede = _note([(RED_CRIT.strip(), ["43000000001"], ["failure"])])
    # head-fact lines sit between `- cited:` and the quoted criterion; the
    # parser must not lose the quote there (regression for the #2631 note shape)
    assert any(l.startswith("  head ") for l in supersede.splitlines())
    assert aat.covered_criteria([supersede]) == {RED_CRIT.strip()}


# ------------------------------------------------------------------- notes + post


def test_post_uses_the_renderer_verbatim_and_is_marker_idempotent(tmp_path):
    _fake_gh(tmp_path, _fixtures())
    roster = tmp_path / "roster.json"
    notes_dir = tmp_path / "notes"
    assert aat.audit("o/r", roster, quiet=True) == 1  # no notes on the issues yet
    assert aat.notes("o/r", roster, notes_dir) == 0
    rendered = {p.name: p.read_text() for p in notes_dir.glob("*.md")}
    assert set(rendered) == {"10.md", "11.md"}
    assert rendered["11.md"].startswith(aat.SUPERSEDE_MARKER)
    assert f"  head {HEAD_A[:10]}" in rendered["10.md"]

    assert aat.post("o/r", roster, notes_dir) == 0
    posts = [json.loads(line) for line in (tmp_path / "posts.jsonl").read_text().splitlines()]
    # Both issues got exactly one comment, each body the rendered note verbatim.
    assert sorted(p["post"] for p in posts) == [10, 11]
    assert {p["post"]: p["body"] for p in posts} == {10: rendered["10.md"], 11: rendered["11.md"]}

    # Second run: both issues now carry the marker — posting is a no-op, not a second comment.
    fixtures_path = Path(os.environ["GH_FIXTURES"])
    data = json.loads(fixtures_path.read_text())
    data["comments"] = {"10": [rendered["10.md"]], "11": [rendered["11.md"]]}
    fixtures_path.write_text(json.dumps(data))
    assert aat.post("o/r", roster, notes_dir) == 0
    posts2 = [json.loads(line) for line in (tmp_path / "posts.jsonl").read_text().splitlines()]
    assert sorted(p["post"] for p in posts2) == [10, 11]  # unchanged: nothing posted twice


def test_the_audit_and_poster_share_the_proc_seam():
    src = (REPO / "scripts" / "audit_acceptance_ticks.py").read_text()
    assert "from proc import" in src
    assert "subprocess.run" not in src  # one subprocess policy, the seam (issue #797)


# ------------------------------------------------ #3425: the proven marker is the proof

QUOTE_CRIT = ("- [x] `claim_comment(..., run_id='t_8d737592')` returns a marker containing "
              "`run=t_8d737592`; decimal `run_id=327001` still emits `run=327001` "
              "(proven: pytest rc=0 101 passed, run=43000000002)")
RED_NARRATIVE_CRIT = ("- [x] a fresh registry-sync run green at the resulting head, or the "
                      "unblock condition recorded (proven: unblock condition recorded in the "
                      "AC1 comment; lane stays red by design — first red `run=42608937982`)")
RED_NARRATIVE_PLAIN_CRIT = ("- [x] the lane lands green (proven: unblock condition recorded; "
                           "first red run=43000000001)")
LEGACY_CRIT = "- [x] the bump was confirmed in CI run=43000000001"


def test_proof_tokens_are_read_only_from_the_proven_marker():
    assert aat.proof_run_ids(QUOTE_CRIT) == ["43000000002"]
    assert aat.proof_run_ids(RED_NARRATIVE_CRIT) == []
    assert aat.proof_run_ids(RED_NARRATIVE_PLAIN_CRIT) == []
    assert aat.proof_run_ids(RED_CRIT) == ["43000000001"]
    assert aat.proof_run_ids(GREEN_CRIT) == ["43000000002"]
    assert aat.proof_run_ids(LEGACY_CRIT) == ["43000000001"]


def test_quoted_and_red_narrative_ticks_are_not_stale_while_real_ones_still_red(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path) + ":" + os.environ["PATH"])
    fixtures = _fixtures(pages=[{"nodes": [
        {"number": 10, "body": f"## Acceptance criteria\n{RED_CRIT}\n{GREEN_CRIT}\n"},
        {"number": 11, "body": f"## Acceptance criteria\n{UNREAD_CRIT}\n"},
        {"number": 12, "body": f"## Acceptance criteria\n{QUOTE_CRIT}\n"},
        {"number": 13, "body": f"## Acceptance criteria\n{RED_NARRATIVE_CRIT}\n"},
        {"number": 14, "body": f"## Acceptance criteria\n{RED_NARRATIVE_PLAIN_CRIT}\n"},
        {"number": 15, "body": f"## Acceptance criteria\n{LEGACY_CRIT}\n"},
    ]}])
    _fake_gh(tmp_path, fixtures)
    roster = tmp_path / "roster.json"
    rc = aat.audit("o/r", roster, quiet=True)
    data = json.loads(roster.read_text())
    assert rc == 1
    assert sorted(int(k) for k in data["stale"]) == [10, 11, 15]
    # 12/13/14 are the #3425 shapes: narrative tokens are not proof, so they leave
    # the stale set (and 12's green proven token keeps it honest).
    assert str(12) not in data["stale"] and str(13) not in data["stale"] and str(14) not in data["stale"]
    # denominator: RED, GREEN, UNREAD, QUOTE (green token) and LEGACY; the two
    # red-narrative ticks cite no proof and drop out.
    assert data["ticked_criteria_citing_runs"] == 5

# ------------------------------------------------------------ the vehicle leg (#5911)

PR_CLOSE_10 = {"number": 900, "body": "Fix the gate.\n\ncloses #10", "headRefOid": HEAD_B}
PR_CLOSE_11 = {"number": 902, "body": "Ship the sweep.\n\nCloses #11", "headRefOid": HEAD_C}
PR_PROSE = {"number": 901, "body": "Related to **#10**; the remainder stays open.", "headRefOid": HEAD_A}

CHECKS_RED = [{"id": 1, "name": "linux / lint", "status": "completed", "conclusion": "failure"},
              {"id": 2, "name": "linux / unit", "status": "completed", "conclusion": "success"}]
CHECKS_NEWEST_GREEN = [{"id": 1, "name": "linux / lint", "status": "completed", "conclusion": "failure"},
                       {"id": 2, "name": "linux / lint", "status": "completed", "conclusion": "success"}]
CHECKS_INFLIGHT = [{"id": 3, "name": "linux / unit", "status": "in_progress", "conclusion": None}]


def test_closing_prs_need_adjacency_and_only_adjacency():
    mapping = aat.closing_prs([PR_CLOSE_10, PR_CLOSE_11, PR_PROSE])
    assert mapping == {10: [{"pr": 900, "head": HEAD_B}], 11: [{"pr": 902, "head": HEAD_C}]}


def test_head_checks_keeps_only_the_newest_attempt_of_a_check(tmp_path):
    _fake_gh(tmp_path, _fixtures(check_runs={HEAD_A: CHECKS_NEWEST_GREEN}))
    assert aat.head_checks("o/r", HEAD_A, {}) == [["linux / lint", "success"]]


def test_an_unjudged_check_is_never_red(tmp_path):
    _fake_gh(tmp_path, _fixtures(check_runs={HEAD_A: CHECKS_INFLIGHT}))
    assert aat.head_checks("o/r", HEAD_A, {}) == []


def test_an_unreadable_vehicle_is_not_clean(tmp_path):
    _fake_gh(tmp_path, _fixtures())
    assert aat.head_checks("o/r", HEAD_A, {}) is None
    assert aat.head_checks("o/r", "", {}) is None


# ----------------------------------------------------- the per-head cache (#5912)

CACHE_ISSUE = [{"number": 13, "body": f"## Acceptance criteria\n{RED_CRIT}\n"}]
CACHE_PRS = {13: [{"pr": 905, "head": HEAD_B}]}
CACHE_PATH = lambda tmp_path: tmp_path / "vehicle-cache.json"  # noqa: E731


def test_a_second_run_reads_the_head_from_cache_not_from_github(tmp_path):
    # First run measures the head; the second run has NO check-runs fixture for it
    # at all, so a re-query would report the vehicle unreadable. The cached verdict
    # survives, which is the whole point of the cache.
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    first = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=CACHE_PATH(tmp_path))
    assert first["cache"]["reused"] == 0 and first["cache"]["read"] == 1
    assert first["red"] == {"13": [{"pr": 905, "head": HEAD_B,
                                    "checks": [["linux / lint", "failure"]]}]}

    fixtures_path = Path(os.environ["GH_FIXTURES"])
    data = json.loads(fixtures_path.read_text())
    data["check_runs"] = {}
    fixtures_path.write_text(json.dumps(data))
    second = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=CACHE_PATH(tmp_path))
    assert second["cache"]["reused"] == 1 and second["cache"]["read"] == 0
    assert second["red"] == first["red"]
    assert second["cache"]["heads"] == 1


def test_a_moved_head_is_never_answered_from_the_cache(tmp_path):
    # The cache is keyed by head sha: an amended or rebased PR is a different head,
    # so its check set is measured fresh instead of inherited from the old head.
    cache = CACHE_PATH(tmp_path)
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)

    fixtures_path = Path(os.environ["GH_FIXTURES"])
    fixture = json.loads(fixtures_path.read_text())
    fixture["check_runs"][HEAD_C] = [{"id": 9, "name": "linux / lint",
                                      "status": "completed", "conclusion": "success"}]
    fixtures_path.write_text(json.dumps(fixture))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, {13: [{"pr": 905, "head": HEAD_C}]},
                               cache_path=cache)
    assert census["cache"]["reused"] == 0 and census["cache"]["read"] == 1
    assert census["red"] == {}
    assert HEAD_B in json.loads(cache.read_text())["heads"]


def test_a_cache_entry_closed_out_by_the_ttl_is_re_read(tmp_path):
    cache = CACHE_PATH(tmp_path)
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    data = json.loads(cache.read_text())
    data["heads"][HEAD_B]["measured_unix"] = aat._now() - 10 * 3600.0
    cache.write_text(json.dumps(data))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache, ttl_hours=6.0)
    assert census["cache"]["read"] == 1  # too old to trust, so it was measured again
    assert census["red"] == {"13": [{"pr": 905, "head": HEAD_B,
                                    "checks": [["linux / lint", "failure"]]}]}


def test_a_stale_record_never_rescues_an_unreadable_head(tmp_path):
    cache = CACHE_PATH(tmp_path)
    cache.write_text(json.dumps({"schema": aat.CACHE_SCHEMA, "generated_at": "",
                                 "heads": {HEAD_B: {"pr": 905, "max_run_id": 0,
                                                   "checks": None,
                                                   "measured_unix": aat._now()}}}))
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}]))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    assert census["unreadable"] == {"13": [905]}
    assert census["red"] == {}
    # the failed measurement is recorded, so a later run still re-reads it
    assert json.loads(cache.read_text())["heads"][HEAD_B]["checks"] is None


def test_the_cache_is_written_atomically_with_a_date_and_method(tmp_path):
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=CACHE_PATH(tmp_path))
    record = json.loads(CACHE_PATH(tmp_path).read_text())
    assert record["schema"] == aat.CACHE_SCHEMA
    assert record["generated_at"].endswith("Z")
    assert record["heads"][HEAD_B]["measured_at"].endswith("Z")
    assert not (CACHE_PATH(tmp_path).with_suffix(".json.tmp")).exists()
    assert census["cache"]["written_at"] == record["generated_at"]
    assert "vehicle-cache" in aat.COUNTING_METHOD or "per-head record" in aat.COUNTING_METHOD


def test_a_green_cited_run_on_a_red_vehicle_is_counted(tmp_path):
    _fake_gh(tmp_path, _fixtures(pr_pages=[{"nodes": [PR_CLOSE_10, PR_CLOSE_11, PR_PROSE]}],
                                check_runs={HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 1
    data = json.loads(roster.read_text())
    assert data["vehicle_red"] == {
        "10": [{"pr": 900, "head": HEAD_B, "checks": [["linux / lint", "failure"]]}]
    }
    assert data["vehicle_unreadable"] == {"11": [902]}  # HEAD_C never resolves


def test_the_note_names_the_vehicle_and_stays_append_only():
    note = aat.render_supersede_note(
        10, [(GREEN_CRIT.strip(), ["43000000002"], ["success"])], RUN_STATES, {},
        vehicle=[{"pr": 900, "head": HEAD_B, "checks": [["linux / lint", "failure"]]}])
    assert note.startswith(aat.SUPERSEDE_MARKER)
    assert "Closing vehicle (#5911)" in note
    assert f"- PR #900 head {HEAD_B[:10]}: linux / lint (failure)" in note
    assert "- cited: run=43000000002 (success)" in note


def test_a_vehicle_red_with_no_stale_tick_still_needs_and_gets_a_note(tmp_path):
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 12, "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 903, "body": "Ship the sweep.\n\ncloses #12",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    notes_dir = tmp_path / "notes"
    assert aat.audit("o/r", roster, quiet=True) == 1
    assert json.loads(roster.read_text())["stale"] == {}
    assert aat.notes("o/r", roster, notes_dir) == 0
    assert "Closing vehicle (#5911)" in (notes_dir / "12.md").read_text()
    assert aat.post("o/r", roster, notes_dir) == 0

    # once the note exists, the vehicle-red criterion is covered: the sweep is green
    fixtures_path = Path(os.environ["GH_FIXTURES"])
    data = json.loads(fixtures_path.read_text())
    data["comments"] = {"12": [(notes_dir / "12.md").read_text()]}
    fixtures_path.write_text(json.dumps(data))
    assert aat.audit("o/r", roster, quiet=True) == 0
    assert json.loads(roster.read_text())["vehicle_red"] == {}


def test_a_narrative_only_tick_has_no_vehicle_to_read(tmp_path):
    # issue #3425: a tick whose `run=` token is narrative proof has no run to
    # invalidate, so a red closing head is not a vehicle finding for it.
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 13,
                           "body": f"## Acceptance criteria\n{RED_NARRATIVE_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 904, "body": "Ship it.\n\ncloses #13",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 0
    assert json.loads(roster.read_text())["vehicle_red"] == {}


# ------------------------------------------------ the denominator is the roster (#5913)

#: A red from a lane the verdict does not judge, with the run link the leg reads.
ENGINE_RED = [{"id": 1, "name": "linux / lint", "status": "completed", "conclusion": "success"},
              {"id": 9001, "name": "engine image builds", "status": "completed",
               "conclusion": "failure",
               "html_url": "https://github.com/o/r/actions/runs/9001/job/9001"}]
CI_RED = [{"id": 9002, "name": "linux / unit", "status": "completed", "conclusion": "failure",
           "html_url": "https://github.com/o/r/actions/runs/9002/job/9002"}]
RUN_ROSTER = {HEAD_B: [{"id": 9001, "name": "engine-build-pr-trigger"},
                       {"id": 9002, "name": "CI"}]}


def test_the_denominator_is_what_the_verdict_roster_judges():
    judged = aat.judged_denominator()
    assert judged and "CI" in judged
    assert "engine-build-pr-trigger" not in judged
    assert judged == verdict_roster.judged_workflows(REPO)


def test_a_red_from_a_lane_the_verdict_does_not_judge_is_demoted(tmp_path):
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 14,
                           "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 905, "body": "Ship the fix.\n\ncloses #14",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: ENGINE_RED}, head_runs=RUN_ROSTER))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 0
    data = json.loads(roster.read_text())
    assert data["vehicle_red"] == {}
    assert data["vehicle_unjudged"] == {
        "14": [{"pr": 905, "head": HEAD_B,
                "checks": [["engine image builds", "failure", "engine-build-pr-trigger"]]}]
    }


def test_a_red_from_a_judged_lane_is_still_a_vehicle_finding(tmp_path):
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 15,
                           "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 906, "body": "Ship the fix.\n\ncloses #15",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CI_RED}, head_runs=RUN_ROSTER))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 1
    data = json.loads(roster.read_text())
    assert data["vehicle_red"] == {
        "15": [{"pr": 906, "head": HEAD_B, "checks": [["linux / unit", "failure"]]}]}
    assert data["vehicle_unjudged"] == {}


def test_an_unattributed_red_is_never_dropped(tmp_path):
    # A check row with no run link cannot be placed inside or outside the roster;
    # the leg counts it rather than assuming it is outside (#5913).
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 16,
                           "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 907, "body": "Ship the fix.\n\ncloses #16",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: ENGINE_RED}, head_runs={}))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 1
    assert json.loads(roster.read_text())["vehicle_red"]["16"]


def test_a_roster_that_cannot_be_read_narrows_nothing(tmp_path):
    saved = aat.REPO_ROOT
    aat.REPO_ROOT = tmp_path  # no data/verdict-roster.json, no ci-verdict.yml here
    try:
        assert aat.judged_denominator() is None
    finally:
        aat.REPO_ROOT = saved


# ----------------------------------- the notes/post legs read the cache (#5919)

def _no_head_reads(monkeypatch):
    """Any attempt to read a head from GitHub in these legs is a failure."""
    def boom(*_args, **_kwargs):
        raise AssertionError("the notes/post leg re-read a head instead of using the cache")
    monkeypatch.setattr(aat, "head_checks", boom)
    monkeypatch.setattr(aat, "_head_check_rows", boom)
    monkeypatch.setattr(aat, "head_green", boom)


def test_the_cache_stores_the_verdict_the_audit_leg_measured(tmp_path):
    """The head record carries the verdict the audit leg derived, not only the rows."""

    # Given a closing PR whose head carries a judged red
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    # When  the vehicle leg measures that head and writes the cache
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=CACHE_PATH(tmp_path))

    # Then  the record stores the judged verdict beside the raw rows
    record = json.loads(CACHE_PATH(tmp_path).read_text())["heads"][HEAD_B]
    assert record["judged_reds"] == [["linux / lint", "failure"]]
    assert record["unjudged"] == []
    assert census["red"] == {"13": [{"pr": 905, "head": HEAD_B,
                                    "checks": [["linux / lint", "failure"]]}]}


def test_notes_report_the_vehicle_verdicts_the_audit_measured(tmp_path, monkeypatch):
    """`audit-ticks-notes` reports the vehicle verdicts `audit-ticks` measured (#5919)."""

    # Given a vehicle-red issue whose head the audit leg measured into the cache
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 12, "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 903, "body": "Ship the sweep.\n\ncloses #12",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    cache = CACHE_PATH(tmp_path)
    assert aat.audit("o/r", roster, quiet=True, vehicle_cache=cache) == 1
    audit_verdicts = json.loads(roster.read_text())["vehicle_red"]

    # When  the head becomes unreadable from GitHub and the notes leg runs with that cache
    fixtures_path = Path(os.environ["GH_FIXTURES"])
    data = json.loads(fixtures_path.read_text())
    data["check_runs"] = {}
    fixtures_path.write_text(json.dumps(data))
    _no_head_reads(monkeypatch)
    notes_dir = tmp_path / "notes"
    assert aat.notes("o/r", roster, notes_dir, vehicle_cache=cache) == 0

    # Then  the verdicts are the audit's, read from the cache, never re-fetched
    assert aat.cached_vehicle_reds(json.loads(roster.read_text()), cache) == audit_verdicts
    note = (notes_dir / "12.md").read_text()
    assert "Closing vehicle (#5911)" in note
    assert f"- PR #903 head {HEAD_B[:10]}: linux / lint (failure)" in note


def test_post_decides_from_the_cache_and_skips_a_vehicle_it_reports_green(tmp_path, monkeypatch):
    """The post leg takes head verdicts from the cache rather than GitHub (#5919)."""

    # Given two vehicle-red issues, one with a stale tick and one without
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [
            {"number": 10, "body": f"## Acceptance criteria\n{RED_CRIT}\n"},
            {"number": 12, "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 900, "body": "Fix the gate.\n\ncloses #10",
                             "headRefOid": HEAD_A},
                            {"number": 903, "body": "Ship the sweep.\n\ncloses #12",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_A: CHECKS_RED, HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    cache = CACHE_PATH(tmp_path)
    assert aat.audit("o/r", roster, quiet=True, vehicle_cache=cache) == 1

    # When  the cache is re-measured to green for #12 while GitHub can no longer answer
    # for either head, the legs still have to decide
    data = json.loads(cache.read_text())
    data["heads"][HEAD_B]["judged_reds"] = []
    cache.write_text(json.dumps(data))
    fixtures_path = Path(os.environ["GH_FIXTURES"])
    fixture = json.loads(fixtures_path.read_text())
    fixture["check_runs"] = {}
    fixtures_path.write_text(json.dumps(fixture))
    _no_head_reads(monkeypatch)
    notes_dir = tmp_path / "notes"
    assert aat.notes("o/r", roster, notes_dir, vehicle_cache=cache) == 0

    # Then  the note for the green vehicle says nothing about it, and the post leg
    # posts only the issue whose cached verdict is still red
    assert "Closing vehicle" not in (notes_dir / "12.md").read_text()
    assert "Closing vehicle" in (notes_dir / "10.md").read_text()
    assert aat.post("o/r", roster, notes_dir, vehicle_cache=cache) == 0
    posts = [json.loads(line) for line in Path(os.environ["GH_POSTS"]).read_text().splitlines()]
    assert [p["post"] for p in posts] == [10]


def test_a_head_the_cache_cannot_answer_keeps_the_roster_verdict(tmp_path, monkeypatch):
    """A head absent from the cache yields no verdict: the roster rows stand."""

    # Given a vehicle-red issue and a cache with no record for its head
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 12, "body": f"## Acceptance criteria\n{GREEN_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 903, "body": "Ship the sweep.\n\ncloses #12",
                             "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    roster = tmp_path / "roster.json"
    assert aat.audit("o/r", roster, quiet=True) == 1

    # When  the notes and post legs are given a cache that holds no record for that head
    notes_dir = tmp_path / "notes"
    empty_cache = tmp_path / "empty-cache.json"
    empty_cache.write_text(json.dumps({"schema": aat.CACHE_SCHEMA, "generated_at": "",
                                       "heads": {}}), encoding="utf-8")
    assert aat.cached_vehicle_reds(json.loads(roster.read_text()), empty_cache) == {}
    assert aat.notes("o/r", roster, notes_dir, vehicle_cache=empty_cache) == 0

    # Then  they fall back to the roster's own rows and still post the note
    assert "Closing vehicle (#5911)" in (notes_dir / "12.md").read_text()
    assert aat.post("o/r", roster, notes_dir, vehicle_cache=empty_cache) == 0
    posts = [json.loads(line) for line in Path(os.environ["GH_POSTS"]).read_text().splitlines()]
    assert [p["post"] for p in posts] == [12]


# -------------------------------------- the durable cache across lanes (#5918)

def test_a_cold_lane_reads_the_cache_an_earlier_lane_wrote(tmp_path, monkeypatch):
    # Given a cache written by one lane into the durable repo-keyed root,
    # When a second lane runs `audit` from a different working directory with no
    # --vehicle-cache flag,
    # Then its heads come from that file and GitHub is not crawled again.
    import contextlib
    import io

    root = tmp_path / "durable"
    monkeypatch.setenv("LLGENIE_AUDIT_CACHE", str(root))
    _fake_gh(tmp_path, _fixtures(
        pages=[{"nodes": [{"number": 13, "body": f"## Acceptance criteria\n{RED_CRIT}\n"}]}],
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    cache = aat.default_cache_path("o/r")
    assert str(root) in str(cache) and "o_r" in str(cache)

    lane1 = tmp_path / "lane1"
    lane1.mkdir()
    aat.main(["audit", "--repo", "o/r", "--roster", str(lane1 / "roster.json"), "--quiet"])
    assert cache.is_file(), "the first lane must write the durable cache"

    fixtures_path = Path(os.environ["GH_FIXTURES"])
    data = json.loads(fixtures_path.read_text())
    data["check_runs"] = {}  # a cold lane has nothing left to crawl
    fixtures_path.write_text(json.dumps(data))

    lane2 = tmp_path / "lane2"
    lane2.mkdir()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        aat.main(["audit", "--repo", "o/r", "--roster", str(lane2 / "roster.json")])
    report = out.getvalue()
    assert "1 reused from cache" in report, report
    assert "written" in report and "oldest reused record" in report, report
    # the cold lane answered every head from the cache: nothing was unreadable
    assert "could not be read: 0 issue(s)" in report, report


def test_the_default_cache_path_is_never_a_file_in_the_repo_tree():
    # Given the default path the legs resolve,
    # When it is resolved for any repo,
    # Then it sits outside the repository and outside the lane's audit-out directory.
    path = aat.default_cache_path("asimov-agent/llgenie")
    assert not str(path).startswith(str(REPO)), path
    assert "audit-out" not in str(path), path
    assert path.name == "vehicle-cache.json"
    assert (REPO / ".gitignore").read_text().count("audit-out/") == 1


def test_a_record_younger_than_the_default_ttl_is_reused(tmp_path):
    # Given a head measured 71 hours ago by an earlier lane,
    # When the audit runs on the default TTL,
    # Then the head is answered from the cache.
    assert aat.DEFAULT_CACHE_TTL_HOURS == 72.0
    cache = CACHE_PATH(tmp_path)
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    data = json.loads(cache.read_text())
    data["heads"][HEAD_B]["measured_unix"] = aat._now() - 71 * 3600.0
    cache.write_text(json.dumps(data))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    assert census["cache"]["reused"] == 1 and census["cache"]["read"] == 0
    assert census["cache"]["oldest_reused_hours"] >= 71.0


def test_a_record_older_than_the_ttl_is_measured_again(tmp_path):
    # Given a head measured 73 hours ago,
    # When the audit runs on the default TTL,
    # Then the head is read from GitHub again and the age is not trusted.
    cache = CACHE_PATH(tmp_path)
    _fake_gh(tmp_path, _fixtures(
        pr_pages=[{"nodes": [{"number": 905, "body": "closes #13", "headRefOid": HEAD_B}]}],
        check_runs={HEAD_B: CHECKS_RED}))
    aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    data = json.loads(cache.read_text())
    data["heads"][HEAD_B]["measured_unix"] = aat._now() - 73 * 3600.0
    cache.write_text(json.dumps(data))
    census = aat.vehicle_census("o/r", CACHE_ISSUE, CACHE_PRS, cache_path=cache)
    assert census["cache"]["reused"] == 0 and census["cache"]["read"] == 1


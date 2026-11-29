"""#3315: issues auto-closed by a PR that denied closing them are reopened with provenance.

The negative control is PR #3312's exact merge-body sentence: GitHub ignored the denial and closed
#3295 / #3268 but left #3175 OPEN. The reconcile read must undo only the two unjustified closes.
"""
from __future__ import annotations

from scripts import negated_close_reconcile as ncr

BAD_SHA = "a708c909c6fb4546dd028b6fc319fcb6a1a71d6e"
FIX_SHA = "5770011e5fc702743b0ea3c0178af43249e8dda3"
DENIAL = ("It does not close #3295, #3268 or #3175; those stay OPEN with the implement "
          "queue owning their fixes.")


def _api_map() -> dict[str, object]:
    return {
        "repos/o/r/issues?state=closed&labels=security&per_page=100": [
            {"number": 3295, "body": "a security finding"},
            {"number": 3268, "body": "a second security finding"},
            {"number": 7000, "body": "a scan finding: "
             "the next scan closes this issue with the run that cleared it"},
        ],
        "repos/o/r/issues/3295/events": [
            {"event": "referenced", "commit_id": BAD_SHA,
             "created_at": "2026-11-29T12:51:54Z"},
            {"event": "closed", "created_at": "2026-11-29T12:51:54Z"},
            {"event": "referenced", "commit_id": FIX_SHA,
             "created_at": "2026-11-29T13:35:00Z"},
        ],
        "repos/o/r/issues/3268/events": [
            {"event": "referenced", "commit_id": BAD_SHA,
             "created_at": "2026-11-29T12:51:54Z"},
            {"event": "closed", "created_at": "2026-11-29T12:51:56Z"},
        ],
        "repos/o/r/issues/3295/comments": [],
        "repos/o/r/issues/3268/comments": [],
        f"repos/o/r/commits/{BAD_SHA}/pulls": [
            {"number": 3312, "title": "docs(security): re-audit four surfaces",
             "body": "docs(security): re-audit\n\n" + DENIAL,
             "merged_at": "2026-11-29T12:51:51Z"},
        ],
        f"repos/o/r/commits/{FIX_SHA}/pulls": [
            {"number": 3306, "title": "fix(rule-freshness): re-pin docs-complete",
             "body": "closes #3295",
             "merged_at": "2026-11-29T13:35:34Z"},
        ],
    }


def _stub() -> tuple[object, list[str]]:
    mapping = _api_map()
    calls: list[str] = []

    def api(path: str) -> object:
        calls.append(path)
        return mapping.get(path, [])

    return api, calls


def test_a_pr_that_denied_closing_reopens_the_issue_with_provenance(capsys):
    api, calls = _stub()
    result = ncr.reconcile("gh", "o/r", api=api, run_url="https://ci/run/1",
                           sha="5770011e")
    assert result["reopened"] == [{
        "issue": 3268, "pr": 3312, "sha": BAD_SHA,
        "closed_at": "2026-11-29T12:51:56Z",
    }], result
    assert "issue reopen 3268" in calls
    comment = next(c for c in calls if c.startswith("issue comment 3268"))
    assert "#3312" in comment and BAD_SHA in comment and "2026-11-29T12:51:56Z" in comment
    assert "https://ci/run/1" in comment and "5770011e" in comment
    out = capsys.readouterr().out
    assert "#3268: REOPENED" in out


def test_an_independent_landed_fix_keeps_the_issue_closed(capsys):
    api, calls = _stub()
    result = ncr.reconcile("gh", "o/r", api=api)
    assert result["proven"] == [{"issue": 3295, "pr": 3312, "proof": "fix"}], result
    assert "issue reopen 3295" not in calls
    comment = next(c for c in calls if c.startswith("issue comment 3295"))
    assert "PR #3306" in comment and "Left closed" in comment
    assert "#3312" in comment and BAD_SHA in comment
    assert "2026-11-29T12:51:54Z" in comment  # the close time the denial caused
    assert "#3268" not in comment  # provenance names only the issue it is about
    assert "#3175" not in comment  # never auto-closed: it stays OPEN
    assert "https://ci/run/1" not in comment  # no run url was supplied
    assert "#3295: independently closed" in capsys.readouterr().out


def test_scan_evidence_issues_stay_owned_by_the_1693_class():
    api, calls = _stub()
    ncr.reconcile("gh", "o/r", api=api)
    assert all("7000" not in c for c in calls), calls


def test_dry_changes_nothing_but_reports_both_branches():
    api, calls = _stub()
    result = ncr.reconcile("gh", "o/r", api=api, dry=True)
    assert not [c for c in calls if c.startswith("issue ")]
    assert len(result["reopened"]) == 1 and len(result["proven"]) == 1
    assert result["scanned"] == 2  # the scan-evidence issue is skipped


def test_the_shared_parse_and_reconcile_agree_on_the_exact_3312_sentence():
    # Guard against the two parsers drifting: the PR-time RED and the reconcile read must name the
    # same two numbers from the same sentence (issue #3315).
    from scripts import check_pr_closing as cpc
    assert set(cpc.closing_references(DENIAL)) == {"3295", "3268"}
    assert ncr.negated_close_references(DENIAL) == {"3295", "3268"}

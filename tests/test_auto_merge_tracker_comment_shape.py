"""Issue #6509's sibling: the auto-merge lane reads a tracker's comment count from the shape
`gh` actually returns.

Given/When/Then for every scenario in
`openspec/changes/auto-merge-tracker-comment-shape/specs/auto-merge-landing/spec.md`:

1. gh returns the comment objects -> the count is the length of the list.
2. gh returns a bare count -> that integer is used.
3. a tracker at the cap -> the record rotates to a tracker with headroom.

Measured 2026-12-08 with gh 2.106.0: `gh issue view 2652 --json number,comments,state` answers
`{"comments": [...]}`. `int()` of that list raised TypeError and `make auto-merge-recheck` exited
2, which reddened main runs 47952723772, 47951232576 and 47948708202 before the lane looked at a
single pull request.
"""

import json
import pathlib
import sys

import scripts.auto_merge as am  # noqa: E402  (the ONE import root is conftest's, issue #796)


def _fake_gh(tmp_path: pathlib.Path, view: dict, listing: list) -> pathlib.Path:
    """A gh stub that answers `issue view` with `view` and `issue list` with `listing`."""
    gh = tmp_path / "gh"
    gh.write_text(
        f"#!{sys.executable}\n"
        "import json, sys\n"
        f"VIEW = json.loads({json.dumps(view)!r})\n"
        f"LIST = json.loads({json.dumps(listing)!r})\n"
        "a = sys.argv[1:]\n"
        "if a[:2] == ['issue', 'view']:\n"
        "    print(json.dumps(VIEW)); sys.exit(0)\n"
        "if a[:2] == ['issue', 'list']:\n"
        "    print(json.dumps(LIST)); sys.exit(0)\n"
        "print('[]'); sys.exit(0)\n"
    )
    gh.chmod(0o755)
    return gh


def test_a_list_of_comment_objects_is_counted_as_its_length():
    # Given  gh answers the tracker read with the comment objects themselves
    # When  the lane asks how full that tracker is
    # Then  it counts them instead of raising
    assert am.comment_count([{"body": "a"}, {"body": "b"}]) == 2


def test_a_bare_count_is_still_a_count():
    # Given  a read whose comments field is an integer
    # When  the lane counts it
    # Then  the integer is returned unchanged
    assert am.comment_count(4) == 4
    assert am.comment_count(None) == 0


def test_the_tracker_read_accepts_the_object_shape_gh_returns(tmp_path):
    # Given  an open tracker answered in the shape gh 2.106.0 emits
    gh = _fake_gh(tmp_path, {"number": 2652, "state": "OPEN",
                             "comments": [{"body": "x"}] * am.COMMENT_CAP}, [])
    # When  the sweep measures its headroom
    # Then  it reports the cap, not a TypeError
    assert am.tracker_comment_count(str(gh), "asimov-agent/llgenie", 2652) == am.COMMENT_CAP


def test_the_tracker_read_counts_objects_below_the_cap(tmp_path):
    # Given  an open tracker with three comments reported as objects
    gh = _fake_gh(tmp_path, {"number": 2652, "state": "OPEN",
                             "comments": [{"body": "x"}] * 3}, [])
    # When  the sweep measures its headroom
    # Then  three is the answer, so the record may be written there
    assert am.tracker_comment_count(str(gh), "asimov-agent/llgenie", 2652) == 3


def test_a_closed_tracker_still_reports_the_cap(tmp_path):
    # Given  a tracker that is closed
    gh = _fake_gh(tmp_path, {"number": 2652, "state": "CLOSED", "comments": []}, [])
    # When  the sweep measures its headroom
    # Then  it is treated as full, whatever the object list says
    assert am.tracker_comment_count(str(gh), "asimov-agent/llgenie", 2652) == am.COMMENT_CAP

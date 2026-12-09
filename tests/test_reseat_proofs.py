"""Proof tokens re-seat themselves at the live head instead of decaying with the branch (issue #6575).

Given a body full of `(proven: <cmd> rc=<n> <sha>)` tokens, then a token whose command still
reproduces is rewritten to the live head, one whose command no longer reproduces is a RED finding,
and the offline `--body-file` form writes nothing.
"""
from __future__ import annotations

from pathlib import Path

from scripts import reseat_proofs

HEAD = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
STALE = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def test_a_stale_proof_is_rewritten_to_the_live_head():
    # Given a proof whose command still holds, pinned to a sha that is not the head
    body = f"- [x] the gate is green (proven: `true` rc=0 {STALE})\n"
    # When it is re-measured at the head
    out, records = reseat_proofs.rewritten(body, HEAD, only=None, tree=Path.cwd())
    # Then the token carries the head and the measured rc, and nothing is flagged
    assert HEAD in out
    assert records[0]["command"] == "true"
    assert records[0]["measured_rc"] == 0
    assert records[0]["changed"]


def test_a_proof_that_no_longer_holds_is_a_finding():
    # Given a proof that claims success for a command that fails
    body = f"- [x] the gate is green (proven: `false` rc=0 {STALE})\n"
    out, records = reseat_proofs.rewritten(body, HEAD, only=None, tree=Path.cwd())
    # Then the body is NOT rewritten and the record reports the real rc
    assert STALE in out
    assert records[0]["measured_rc"] == 1
    assert not records[0]["changed"]


def test_only_the_selected_tokens_are_re_measured():
    # Given two proofs and a filter
    body = f"(proven: `true` rc=0 {STALE}) and (proven: `false` rc=0 {STALE})"
    out, records = reseat_proofs.rewritten(body, HEAD, only="true", tree=Path.cwd())
    # Then the unselected token is untouched and marked skipped
    assert HEAD in out
    assert STALE in out
    assert any(r["skipped"] for r in records)


def test_the_offline_form_writes_and_reports_cleanly(tmp_path, capsys):
    # Given a body file with a stale proof
    f = tmp_path / "body.md"
    f.write_text(f"(proven: `true` rc=0 {STALE})\n")
    # When the reseat runs against a given head
    rc = reseat_proofs.main(["run", "--body-file", str(f), "--head", HEAD])
    out = capsys.readouterr().out
    # Then it succeeds and prints the seated body
    assert rc == 0
    assert HEAD in out
    assert "1 proof token(s)" in out


def test_a_broken_proof_exits_red(tmp_path):
    # Given a body whose proof claims rc=0 for a failing command
    f = tmp_path / "body.md"
    f.write_text(f"(proven: `false` rc=0 {STALE})\n")
    # Then the target refuses
    assert reseat_proofs.main(["run", "--body-file", str(f), "--head", HEAD]) == 1


def test_the_head_sha_survives_the_gh_event_hint():
    # Given gh output where the event-listen hint precedes the JSON
    out = ("hint: if you need to wait for this pull request\n    gh event listen --resource ...\n"
          '{"headRefOid":"be28807539ec4aed556bf432cc2e115d821e92b0"}\n')
    # Then the sha is still extracted and nothing else is
    assert reseat_proofs.extract_head(out) == "be28807539ec4aed556bf432cc2e115d821e92b0"
    assert reseat_proofs.extract_head("no sha here") == ""


def test_the_head_tree_is_the_checkout_whose_head_it_is():
    # Given a checkout whose HEAD is the live head
    tree = reseat_proofs.head_tree(0, "deadbeefdeadbeefdeadbeefdeadbeefdeadbeef", None)
    # When the head is not resolvable to that checkout, the caller's own tree is used rather than a
    # false BROKEN from a tree that lacks the lane's files
    assert tree == reseat_proofs.REPO


def test_linked_issues_are_found_from_the_closing_keyword():
    # Given a PR body that closes one issue and names another
    body = "closes #6575\nIssue: #6576\nNot covered: see #6577\n"
    # Then the issues the proofs must be re-seated in are the closing and the Issue line
    assert reseat_proofs.linked_issues(body) == [6575, 6576]


def test_the_target_is_wired_as_a_make_target():
    # Given the Makefile help text
    text = Path(__import__("pathlib").Path(__file__).resolve().parents[1] / "mk" / "gates.mk").read_text()
    # Then `make reseat-proofs` exists and names the issue
    assert "reseat-proofs: ##" in text
    assert "scripts/reseat_proofs.py" in text

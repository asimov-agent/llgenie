"""A rebase makes every proven clause stale; the re-seater re-measures before it re-cites (issue #6552).

Each case builds a body in a temp directory and a command that a shell can actually run there, so the
re-seater's claim that it measured the proof is testable without a network or a GitHub token.
"""
from __future__ import annotations

from pathlib import Path

from scripts.reseat_proofs import check, find_clauses, reseat, stale


def clause(cmd: str, rc: int, sha: str) -> str:
    return f"- [x] it works (proven: `{cmd}` rc={rc} {sha})\n"


def test_clauses_are_found_and_only_stale_ones_are_flagged(tmp_path: Path) -> None:
    body = clause("true", 0, "aaaaaaa") + clause("true", 0, "bbbbbbb")
    # Given: two proofs, one already citing the current head
    # When: the census runs against that head
    # Then: only the clause naming another sha is reported as stale
    assert len(find_clauses(body)) == 2
    assert len(stale(body, "bbbbbbb")) == 1


def test_reseat_rewrites_only_a_clause_that_reproduces_its_rc(tmp_path: Path) -> None:
    (tmp_path / "ok.sh").write_text("exit 0\n", encoding="utf-8")
    (tmp_path / "bad.sh").write_text("exit 3\n", encoding="utf-8")
    body = clause(f"sh {tmp_path}/ok.sh", 0, "aaaaaaa") + clause(f"sh {tmp_path}/bad.sh", 0, "ccccccc")
    # Given: one proof that still reproduces and one that no longer does
    # When: the re-seater runs each command in the lane's worktree
    # Then: the reproducible clause is re-cited to the head, the broken one is reported, exit-worthy
    new, done, failed = reseat(body, "deadbeef1234", tmp_path)
    assert len(done) == 1 and len(failed) == 1
    assert f"rc=0 {('deadbeef1234')}" in new
    assert "ccccccc" in new  # the unmeasurable claim is never rewritten to a sha nobody measured


def test_reseat_is_idempotent(tmp_path: Path) -> None:
    (tmp_path / "ok.sh").write_text("exit 0\n", encoding="utf-8")
    body = clause(f"sh {tmp_path}/ok.sh", 0, "deadbeef1234")
    # Given: a body already re-seated to the live head
    # When: the re-seater runs again
    # Then: nothing changes and nothing is reported
    new, done, failed = reseat(body, "deadbeef1234", tmp_path)
    assert new == body and not done and not failed


def test_a_failing_rc_is_kept_as_claimed_when_it_still_fails(tmp_path: Path) -> None:
    (tmp_path / "gate.sh").write_text("exit 2\n", encoding="utf-8")
    body = clause(f"sh {tmp_path}/gate.sh", 2, "aaaaaaa")
    # Given: a proof that recorded rc=2 (a gate that was meant to fail)
    # When: it is re-measured and still returns 2
    # Then: the clause is re-seated, not flagged
    new, done, failed = reseat(body, "ffffffff", tmp_path)
    assert len(done) == 1 and not failed and "rc=2 ffffffff" in new


def test_check_reports_a_clause_whose_sha_is_no_longer_in_the_history(tmp_path: Path) -> None:
    # Given: a body whose proof cites a sha this branch does not carry
    # When: the guard runs the check
    # Then: it names the clause and the repair, and returns a non-zero exit
    findings = check(clause("make lint", 0, "ffffffff"), "eeeeeeee")
    assert len(findings) == 1 and "no longer in this branch" in findings[0]


def test_check_is_quiet_when_the_clause_cites_the_live_head(tmp_path: Path) -> None:
    # Given: a body whose proofs cite the head the PR carries
    # When: the guard runs the check
    # Then: there is nothing to report
    assert check(clause("make lint", 0, "eeeeeeee"), "eeeeeeee") == []

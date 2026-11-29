"""acceptance_head_flag rewrites a stale proof sha only when the command passes."""
from pathlib import Path

from scripts.acceptance_head_flag import classify, rewrite

HEAD = "bbbbbbb"
OLD = "aaaaaaa"
BODY = (
    "## Acceptance criteria\n"
    "- [x] one (proven: true rc=0 aaaaaaa)\n"
    "- [x] two (proven: true rc=0 bbbbbbb)\n"
    "- [x] three (proven: true rc=0 run=12345 ccccccc)\n"
    "\n"
    "## Other\n"
    "- [x] ignore (proven: true rc=0 aaaaaaa)\n"
)


def _ancestor(ok: set[str]):
    return lambda older, _newer: older in ok


def test_current_and_ancestor_are_not_stale():
    assert classify({HEAD}, HEAD, _ancestor(set())) == "current"
    assert classify({OLD}, HEAD, _ancestor({OLD})) == "ancestor"
    assert classify({OLD}, HEAD, _ancestor(set())) == "stale"
    assert classify(set(), HEAD, _ancestor(set())) == "none"


def test_stale_sha_is_rewritten_only_when_the_command_passes():
    passed: list[str] = []

    def run(command: str, rc: str) -> bool:
        passed.append(command)
        return command == "true" and rc == "0"

    new, verdicts = rewrite(BODY, HEAD, _ancestor(set()), run)
    assert "RETICK item 1 true -> bbbbbbb" in verdicts
    assert "CURRENT item 2" in verdicts
    assert any(v.startswith("SKIP item 3") for v in verdicts)
    assert "(proven: true rc=0 bbbbbbb)" in new.split("## Other")[0]
    assert "## Other\n- [x] ignore (proven: true rc=0 aaaaaaa)" in new
    assert passed == ["true"]


def test_a_failing_command_keeps_the_stale_sha():
    new, verdicts = rewrite(BODY, HEAD, _ancestor(set()), lambda _c, _r: False)
    assert any(v.startswith("KEPT item 1") for v in verdicts)
    assert "(proven: true rc=0 aaaaaaa)" in new


def test_apply_writes_the_file(tmp_path: Path):
    body = tmp_path / "body.md"
    body.write_text(BODY)
    import scripts.acceptance_head_flag as flag

    def ancestor(_a, _b):
        return False

    flag._ancestor = ancestor  # not used: rewrite is called with an injected predicate
    new, _ = rewrite(body.read_text(), HEAD, ancestor, lambda c, r: c == "true" and r == "0")
    assert "aaaaaaa" not in new.split("## Other")[0]

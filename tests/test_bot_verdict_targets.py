"""#5032: the verdict claim cycle is fully wired to make targets.

`scripts/bot_verdict.py` has `claim`, `done` and `claim-check` subcommands; only `post` and `show`
had make targets, so the claim/release half of the protocol ran as a bare `python3 scripts/…` line
in prose and the wiring guard could not see it. These tests measure the real tree: the targets
exist, their recipes call the right subcommand, and a missing required argument fails with the
usage line instead of spending gates on a half-invoked command.

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
BOTS = REPO / "mk" / "bots.mk"
DOCS = REPO / "docs" / "BOTS.md"

TARGETS = {
    "bot-verdict-claim": "claim",
    "bot-verdict-done": "done",
    "bot-verdict-claim-check": "claim-check",
}


def _recipe(target: str) -> str:
    """The lines of one target, from its declaration to the next blank line."""
    lines = BOTS.read_text(encoding="utf-8").splitlines()
    out: list[str] = []
    for line in lines:
        if line.startswith(f"{target}:"):
            out.append(line)
            continue
        if out and line.startswith("\t"):
            out.append(line)
        elif out:
            break
    return "\n".join(out)


def test_the_three_claim_targets_exist_and_are_phony():
    text = BOTS.read_text(encoding="utf-8")
    for target in TARGETS:
        assert f"{target}: ##" in text, f"{target} has no documented help line in mk/bots.mk"
    phony = [line for line in text.splitlines() if line.startswith(".PHONY") and "bot-verdict-claim" in line]
    assert phony, "the claim targets are not .PHONY, so a directory named like one would shadow them"


def test_each_target_calls_its_own_subcommand():
    for target, subcommand in TARGETS.items():
        recipe = _recipe(target)
        assert f"scripts/bot_verdict.py {subcommand}" in recipe, (
            f"{target} does not call `bot_verdict.py {subcommand}`: {recipe}")
        assert "Usage: make " + target in recipe, f"{target} has no usage guard for its required args"


def test_a_missing_required_argument_fails_with_the_usage_line():
    for target in TARGETS:
        proc = subprocess.run(["make", "-s", target], cwd=str(REPO), capture_output=True, text=True)
        assert proc.returncode != 0, f"{target} ran with no arguments at all (rc={proc.returncode})"
        needle = f"Usage: make {target}"
        assert needle in proc.stdout + proc.stderr, f"{target} printed no usage line: {proc.stderr}"


def test_the_optional_arguments_are_passed_through_when_given():
    claim = _recipe("bot-verdict-claim")
    for flag in ("--bot", "--run", "--ttl", "--dry"):
        assert flag in claim, f"bot-verdict-claim cannot pass {flag}"
    done = _recipe("bot-verdict-done")
    for flag in ("--bot", "--what", "--dry"):
        assert flag in done, f"bot-verdict-done cannot pass {flag}"


def test_docs_describe_the_targets_instead_of_a_bare_python_call():
    docs = DOCS.read_text(encoding="utf-8")
    for target in TARGETS:
        assert f"make {target}" in docs, f"docs/BOTS.md never shows `make {target}`"
    assert "python3 scripts/bot_verdict.py claim" not in docs, (
        "docs/BOTS.md still instructs the bare python call the wiring guard cannot see (#5032)")
    assert "python3 scripts/bot_verdict.py done" not in docs, (
        "docs/BOTS.md still instructs the bare python release call (#5032)")

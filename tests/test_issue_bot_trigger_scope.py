"""Only an explicit ask may force the issue-bot to implement an issue (issue #3185).

`issue-bot.yml` fires on every `issues: labeled` event. Before the fix, `FORCE_ISSUE` was
`github.event.issue.number || inputs.issue_number || ''`, so adding *any* label to *any* issue
pinned that issue as a forced dispatch. At the 3/day cap #3116 makes a forced call fail loudly,
which reds `main` and makes the run-failure reactor file a tracker — filing it adds a label and
starts the loop again.

These cases read the real workflow expression and evaluate it with GitHub's short-circuit
`&&`/`||` semantics (both operators return the selected operand, like Python's `and`/`or`),
for the four event shapes that matter. The pre-fix expression fails the incidental-label case;
the fixed one leaves `FORCE_ISSUE` empty there while preserving both explicit paths.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
WORKFLOW = REPO / ".github" / "workflows" / "issue-bot.yml"
PRE_FIX = "github.event.issue.number || inputs.issue_number || ''"


def _force_expression() -> str:
    """The `FORCE_ISSUE` value from the real dispatch step, without its `${{ ... }}` wrapper."""
    match = re.search(r"^\s*FORCE_ISSUE:\s*\$\{\{(.+)\}\}\s*$", WORKFLOW.read_text(), re.M)
    assert match is not None, "the issue-bot dispatch step must derive FORCE_ISSUE"
    return match.group(1).strip()


def _eval_github_expression(expression: str, *, event: str, label: str | None,
                            issue: str | None, dispatch: str | None):
    """Evaluate the workflow's expression with GitHub's operand-returning `&&`/`||`."""
    context = {
        "github.event_name": event,
        "github.event.label.name": label,
        "github.event.issue.number": issue,
        "inputs.issue_number": dispatch,
    }
    code = expression
    for name in sorted(context, key=len, reverse=True):
        code = re.sub(re.escape(name), repr(context[name]), code)
    code = code.replace("&&", " and ").replace("||", " or ")
    return eval(code, {"__builtins__": {}}, {})  # noqa: S307 - literal from the repo's own workflow


def _force_value(*, event: str, label: str | None, issue: str | None, dispatch: str | None):
    return _eval_github_expression(_force_expression(), event=event, label=label,
                                   issue=issue, dispatch=dispatch)


def _dispatch_recipe(force_issue: str) -> str:
    """What `make issue-bot-dispatch` would run (`make -n` runs nothing)."""
    return subprocess.run(
        ["make", "-n", "issue-bot-dispatch", f"FORCE_ISSUE={force_issue}", "REPO=asimov-agent/llgenie"],
        cwd=REPO, capture_output=True, text=True, check=False,
    ).stdout


def test_an_incidental_label_does_not_force_dispatch():
    """A label edit that is not `agent:implement` must leave FORCE_ISSUE empty."""
    # Given every incidental label shape that fired the bot in the measured runs
    # When  the real expression is evaluated for an issues/labeled event
    values = [_force_value(event="issues", label=label, issue="3179", dispatch=None)
              for label in ("agent:refined", "blocked", "agent:ci-pipelines-maintainer", "duplicate")]

    # Then  none of them forces an issue, and the empty value reaches the pick path
    assert values == [""] * 4, values
    assert "--force-issue" not in _dispatch_recipe("")


def test_the_explicit_label_and_owner_dispatch_still_force():
    """The two documented explicit triggers still pin the issue; a blank dispatch still picks."""
    # Given an agent:implement label, an owner-supplied number, and a blank dispatch
    # When  the real expression and the real make recipe are evaluated
    labeled = _force_value(event="issues", label="agent:implement", issue="3185", dispatch=None)
    dispatched = _force_value(event="workflow_dispatch", label=None, issue=None, dispatch="1234")
    blank = _force_value(event="workflow_dispatch", label=None, issue=None, dispatch="")

    # Then  both explicit shapes pass a number, the blank one does not, and the flag is forwarded
    assert labeled == "3185"
    assert dispatched == "1234"
    assert blank == ""
    assert "--force-issue 1234" in _dispatch_recipe("1234")


def test_the_pre_fix_expression_fails_the_negative_control():
    """The regression test proves the fix: the old expression forced on an incidental label."""
    # Given the expression that shipped on main
    # When  the incidental-label and blank-dispatch event shapes are evaluated against it
    incidental = _eval_github_expression(
        PRE_FIX, event="issues", label="agent:refined", issue="3179", dispatch=None)
    blank = _eval_github_expression(
        PRE_FIX, event="workflow_dispatch", label=None, issue=None, dispatch="")

    # Then  the label event wrongly pins an issue (the bug); the blank dispatch was already fine
    assert incidental == "3179"
    assert blank == ""
    assert _force_value(event="issues", label="agent:refined", issue="3179", dispatch=None) != incidental


def test_the_loud_cap_failure_and_blocked_guard_are_untouched():
    """Scoping the trigger must not weaken the #3116 cap contract or the #3121 guard."""
    # Given the dispatch step's run script
    workflow = WORKFLOW.read_text()

    # When  its loud-failure clauses are read
    # Then  both the forced-at-cap refusal and the crashed-decision refusal remain
    assert "forced issue #$FORCE_ISSUE was dropped by the daily cap" in workflow
    assert "refusing to treat a crashed decision as 'nothing to pick'" in workflow

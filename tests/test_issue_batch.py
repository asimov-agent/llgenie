"""The shared umbrella pattern (issue #6549): one issue for a stream of same-kind events.

The fake stands in for `gh`: it answers the marker search and the create/PATCH calls from an in-memory
issue store, so the dedupe contract - per-event markers inside one umbrella body - is exercised without
touching GitHub. Nothing here mocks business logic; the leg's own decision path runs unchanged.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


from scripts import issue_batch  # noqa: E402 - the scripts tree is the producer package

# the fake stands in at the seam the leg calls through (#797): issue_batch.proc is the module object
# issue_batch itself resolves, so patching it is patching the real call site
ORIGINAL_RUN_CHECKED = issue_batch.proc.run_checked


def teardown_module(module) -> None:
    """The fake replaces the module's `subprocess.run`; a leaked fake would break every later test
    sharing the process, so the real one is restored when this module finishes."""
    issue_batch.proc.run_checked = ORIGINAL_RUN_CHECKED


class FakeGh:
    def __init__(self, issues: dict[int, str]):
        self.issues = issues
        self.next_number = max(issues) + 1 if issues else 100

    def run_checked(self, cmd, input=None, **kw):  # noqa: ANN001 - fake gh
        if cmd[0] != "gh":
            raise AssertionError(f"unexpected command: {cmd}")
        if cmd[1] == "issue" and cmd[2] == "list":
            raw = cmd[cmd.index("--search") + 1]
            marker = raw.split('"')[1] if '"' in raw else raw
            return json.dumps([{"number": n, "body": b}
                              for n, b in self.issues.items() if marker in b])
        if cmd[1] == "api" and cmd[2].endswith("/issues"):
            body = json.loads(input or "{}")["body"]
            self.issues[self.next_number] = body
            return str(self.next_number) + "\n"
        if cmd[1] == "api" and "--method" in cmd:
            n = int(next(c for c in cmd if "/issues/" in c).rsplit("/", 1)[1])
            self.issues[n] = json.loads(input)["body"]
            return str(n) + "\n"
        if cmd[1] == "api":
            n = int(cmd[2].rsplit("/", 1)[1])
            return self.issues.get(n, "") + "\n"
        raise AssertionError(f"unexpected command: {cmd}")


def install(fake: FakeGh):
    issue_batch.proc.run_checked = fake.run_checked


PROBLEM, WHY, HOW, BENEFIT = ("one scan wrote one issue per event", "the board fills with noise",
                              ["record every event in one umbrella"], "one linkable record")
ACCEPTANCE, TECHNICAL, MARKER = ["the umbrella carries one row per event"], ["scripts/issue_batch.py"], "<!-- batch-marker -->"


def call(repo: str, rows: list[dict]) -> tuple[str, list[str]]:
    return issue_batch.file_batch(repo, marker=MARKER, title="ci: the batch", problem=PROBLEM,
                                  why=WHY, how=HOW, benefit=BENEFIT, acceptance=ACCEPTANCE,
                                  technical=TECHNICAL, rows=rows)


def test_a_first_scan_creates_one_umbrella_carrying_every_event():
    fake = FakeGh({})
    install(fake)
    rows = [{"marker": "<!-- event-1 -->", "line": "- event 1 (run 1)"},
            {"marker": "<!-- event-2 -->", "line": "- event 2 (run 2)"}]
    reason, on_record = call("o/r", rows)
    assert reason == ""
    assert len(fake.issues) == 1
    body = list(fake.issues.values())[0]
    assert body.count("<!-- event-") == 2
    assert on_record == ["<!-- event-1 -->", "<!-- event-2 -->"]


def test_a_second_scan_adds_only_the_events_it_has_not_seen():
    fake = FakeGh({})
    install(fake)
    call("o/r", [{"marker": "<!-- event-1 -->", "line": "- event 1"}])
    reason, on_record = call("o/r", [{"marker": "<!-- event-1 -->", "line": "- event 1"},
                                     {"marker": "<!-- event-2 -->", "line": "- event-2"}])
    assert reason == ""
    assert len(fake.issues) == 1
    assert "event-2" in list(fake.issues.values())[0]
    assert "event 1" in list(fake.issues.values())[0]


def test_a_closed_umbrella_still_remembers_its_events():
    fake = FakeGh({7: "<!-- batch-marker -->\nold body\n- event 1 <!-- event-1 -->\n"})
    install(fake)
    reason, on_record = call("o/r", [{"marker": "<!-- event-1 -->", "line": "- event 1"}])
    assert reason == ""
    assert on_record == ["<!-- event-1 -->"]
    assert len(fake.issues) == 1  # nothing re-filed


def test_a_write_failure_is_a_reason_not_a_silent_skip():
    fake = FakeGh({})
    fake.next_number = 100

    def failing(cmd, input=None, **kw):  # noqa: ANN001
        if cmd[1] == "api" and cmd[2].endswith("/issues"):
            raise issue_batch.proc.ProcError(cmd, 1, "", "token lacks issues write")
        return fake.run_checked(cmd, input=input, **kw)

    issue_batch.proc.run_checked = failing
    reason, on_record = call("o/r", [{"marker": "<!-- e -->", "line": "- e"}])
    assert "could not create the umbrella issue" in reason
    assert on_record == []

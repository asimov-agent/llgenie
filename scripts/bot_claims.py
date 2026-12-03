"""Which bot, if any, is already working a subject (issues #261, #263, #279, #285, #291, #292).

A bot that is about to REFINE, IMPLEMENT, repair or REBASE says so ON THE SUBJECT, before it starts,
with a machine-readable marker that now carries its own terms:

    <!-- bot-claim: refiner 2026-10-14T22:10:03Z refine ttl=180m run=123456 -->

Any other bot reads the subject's comments and stands down while a claim from a DIFFERENT bot still
holds. That is the whole concurrency rule: no bot has to know another's schedule, and the schedules
stop being the race protection (which is why the refiner can run hourly while the implementer runs
daily).

Two properties the marker itself carries, because a reader applying its OWN numbers made both
decorative (#292) and a claim from a run that died held for the whole TTL (#291):

* **`ttl=<minutes>m`** — how long the writer says this work may take. The reader honours THAT, and
  falls back to its own default only for a legacy marker (written before this field existed). Before,
  a rebase's 30-minute claim blocked a 4-hour reader, and the sentence a maintainer read ("leave it
  alone for 4 hours") disagreed with what the bots actually did.
* **`run=<id>`** — the run holding it, as an opaque token: a workflow run id (`123456`) or a
  kanban task id (`t_8d737592`, #3358). A reader that can ask releases the subject the moment that
  run is finished/cancelled, so a cancelled run does not freeze a PR for the whole TTL: a decimal
  id is asked of GitHub, a task id of the kanban board that owns it (#5027). `released()` then
  says so out loud; the skip is never silent.

An unparseable marker is ignored, never fatal, and an unreadable run state is `None` — "we could not
check" must never release a claim.

A reviewer writing a verdict back to a PR publishes the same marker with `work=verdict` and its own
identity (`REVIEWER`). A rebase reader then sees the verdict as a live claim and stands down until
the reviewer's `bot-done:`, the announced TTL, or the verdict run ends — an in-flight verdict can no
longer be mistaken for a free subject when a rebase lands (issue #3270).

The claim path's only transport (`run_is_live`/`_LIVE`) lives HERE, not in the bot per-leg: the four
legs (issue_refiner, issue_implementer, fix_bot_sweep, rebase_bot_sweep) call into it and cannot grow
their own copy (issue #799). The general `_gh` seam is issue #797's.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import sqlite3
import subprocess
from proc import bounded_env  # the ONE subprocess seam (#797); bounds inherited env (#3166)

#: How long a claim holds when the marker does not say. Longer than the longest bot run (the agent
#: jobs are budgeted for an hour), short enough that a crashed run does not block the backlog a day.
CLAIM_TTL = dt.timedelta(hours=3)

#: The `run=` token is an opaque id, not necessarily a decimal workflow run: the reviewer posts
#: verdict claims under a KANBAN task id (`run=t_8d737592`, issue #3358). The SAME grammar is used
#: by the reader and by both writers, so a published token is always readable back. It excludes
#: whitespace and comment punctuation, so a writer cannot inject a second marker through `run=`.
RUN_TOKEN = r"[A-Za-z0-9_.-]+"
_RUN_RE = re.compile(rf"\A{RUN_TOKEN}\Z")

#: A release may name the run it closes (`run=t_8d737592`), which is how a writer publishes a run's
#: END state on the subject itself (#5030). A reader that has no kanban board - every CI lane - can
#: age a task-id claim from that marker alone; `run=` is optional so a release written before this
#: change still parses and behaves exactly as it did.
DONE_RE = re.compile(
    r"<!--\s*bot-done:\s*(?P<bot>[A-Za-z0-9_.-]+)\s+(?P<at>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"
    r"\s*(?P<what>[A-Za-z-]*)?"
    r"(?:\s+run=(?P<run>" + RUN_TOKEN + r"))?")


def _run_token(run_id: int | str) -> str:
    """A run id as the marker spells it, or ValueError when it cannot be one token."""
    token = str(run_id)
    if not _RUN_RE.fullmatch(token):
        raise ValueError(f"invalid run token: {token!r}")
    return token


#: A claim marker. `ttl=` and `run=` are optional so a marker written before #292 still parses; the
#: reader then falls back to its own default TTL and cannot check liveness.
CLAIM_RE = re.compile(
    r"<!--\s*bot-claim:\s*(?P<bot>[A-Za-z0-9_.-]+)\s+(?P<at>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"
    r"\s+(?P<work>refine|implement|fix|rebase|clean|verdict)"
    r"(?:\s+ttl=(?P<ttl>\d+)m)?"
    r"(?:\s+run=(?P<run>" + RUN_TOKEN + r"))?\s*-->")

#: The bots, as they name themselves in a claim. The first two work on issues, the last two on PRs;
#: the name is the workflow's bot name (`fix-bot.yml` -> `fix-bot`) so a claim reads as the thing a
#: maintainer sees in the Actions tab.
REFINER = "refiner"
IMPLEMENTER = "implementer"
FIXER = "fix-bot"
REBASER = "rebase-bot"
CLEANER = "issue-cleaner"
#: The identity a reviewer writes a verdict claim under. Spelled exactly as the live profile
#: `llgenie-pr-reviever` minus its prefix — lane names are kept verbatim, never "corrected".
REVIEWER = "pr-reviever"

#: How long a PR claim holds when the marker does not say. The fix-bot's own budget is 180 minutes
#: (three rounds of check + agent repair), so a reader must age a claim by at least that or the
#: rebase-bot walks in mid-repair.
PR_CLAIM_TTL = dt.timedelta(hours=4)


#: A `done` marker means one of these. Kept as words, because the difference decides whether the
#: next bot may take the subject: `refined` and `closed`/`merged` release it, while a PR that is
#: implemented but NOT YET APPROVED still occupies it (`pr-open`) - nobody should start a second
#: implementation of an issue whose PR is sitting in review. `cancelled`/`gave-up`/`repaired` are
#: the outcomes a run posts when it stops without finishing, so an abandoned subject is released by
#: an explicit statement instead of only by the TTL (#291).
DONE_RELEASES = ("refined", "closed", "merged", "done", "rejected", "cancelled", "gave-up",
                 "repaired")
DONE_OCCUPIES = ("pr-open", "implemented")


def _stamp(when: dt.datetime) -> str:
    return when.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _say(ttl: dt.timedelta) -> str:
    """A duration as a human reads it, in the unit that is true (minutes under two hours)."""
    minutes = int(round(ttl.total_seconds() // 60))
    if minutes < 120:
        return f"{minutes} minute{'s' if minutes != 1 else ''}"
    hours = int(round(minutes / 60))
    return f"{hours} hour{'s' if hours != 1 else ''}"


def own_run() -> str | None:
    """The run this leg is itself running under, when it names one.

    `GITHUB_RUN_ID` is set by every Actions job, so a release written inside a lane can name its own
    run without each call site carrying the token by hand (#5030). A leg with no run - a host profile
    working from a kanban task - returns None, and its marker keeps the pre-#5030 shape.
    """
    return (os.environ.get("GITHUB_RUN_ID") or "").strip() or None


def done_comment(bot: str, when: dt.datetime, what: str = "done",
                 run_id: int | str | None = None) -> str:
    """The release: posted when the work the claim announced is FINISHED (or abandoned).

    Without it the subject stays occupied until the claim expires, so every bot that claims has to
    close its own claim - the maintainer's rule is "a recent comment that has NOT been set done
    with a comment means someone is on it". The marker names the run it closes (the leg's own
    `run_id`, else `GITHUB_RUN_ID`), because that published END state is the only way a task-id
    claim can be aged by a reader that has no kanban board (#5030).
    """
    marker = f"<!-- bot-done: {bot} {_stamp(when)} {what}"
    token = _run_token(run_id) if run_id else own_run()
    if token:
        marker += f" run={token}"
    return marker + " -->"


def claim_comment(bot: str, work: str, when: dt.datetime, ttl: dt.timedelta | None = None,
                  run_id: int | str | None = None) -> str:
    """The claim to post BEFORE starting, so another bot can see the subject is taken.

    The marker carries the terms a READER applies: `ttl=` (how long this work may take) and `run=`
    (which run holds it, so a reader can see it end). The sentence a human reads is built from the
    same `ttl`, so the two can no longer disagree (#292). A run id is written verbatim: decimal
    workflow runs and kanban task ids are both legal (#3358).
    """
    assert work in ("refine", "implement", "fix", "rebase", "clean", "verdict"), work
    window = ttl or CLAIM_TTL
    marker = f"<!-- bot-claim: {bot} {_stamp(when)} {work} ttl={int(window.total_seconds() // 60)}m"
    if run_id:
        marker += f" run={_run_token(run_id)}"
    # A verdict is a state, not a gerund: the published sentence must name it as one so a reader
    # sees an in-flight verdict rather than a bot "verdicting" the branch.
    doing = "writing a verdict on" if work == "verdict" else f"{work}ing"
    return (marker + " -->\n"
            f"`{bot}` is {doing} this now. Other bots: leave it alone for the next "
            f"{_say(window)}.")


#: A DEFERRED subject is not a claim: the runner is NOT pushing, so another bot must not be
#: locked out by the marker. It is a durable "next attempt" record on the subject itself
#: (issue #3257), distinct from `bot-claim` so no `occupied()` reader mistakes it for work in
#: progress. `run=` lets the writer dedupe its own per-run markers.
DEFER_RE = re.compile(
    r"<!-- bot-defer: (?P<bot>[a-z][a-z0-9-]*) (?P<at>\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ) "
    r"(?P<work>[a-z][a-z0-9-]*)(?: run=(?P<run>" + RUN_TOKEN + r"))? -->")


def defer_comment(bot: str, when: dt.datetime, work: str, reason: str,
                  run_id: int | str | None = None) -> str:
    """Post a durable deferral record on the subject, NOT a claim.

    The reason and the retry promise are in the prose a reader sees; the marker is deliberately a
    different shape from `bot-claim`, because a postponed rebase holds nothing (issue #3257).
    """
    marker = f"<!-- bot-defer: {bot} {_stamp(when)} {work}"
    if run_id:
        marker += f" run={_run_token(run_id)}"
    marker += " -->"
    return (marker + "\n"
            f"`{bot}` deferred {work}: {reason}.\n"
            "No push through a live check run; the next sweep re-measures the live head before "
            "it retries.")


def claims(comments: list[dict] | None) -> list[dict]:
    """Every claim in the thread, oldest first. An unparseable marker is ignored, never fatal."""
    out: list[dict] = []
    for c in comments or []:
        m = CLAIM_RE.search((c.get("body") or ""))
        if not m:
            continue
        try:
            at = dt.datetime.strptime(m.group("at"), "%Y-%m-%dT%H:%M:%SZ").replace(
                tzinfo=dt.timezone.utc)
        except ValueError:
            continue
        out.append({"bot": m.group("bot").lower(), "at": at, "work": m.group("work"),
                    "ttl": dt.timedelta(minutes=int(m.group("ttl"))) if m.group("ttl") else None,
                    "run": m.group("run") if m.group("run") else None})
    return sorted(out, key=lambda c: c["at"])


def closed_runs(comments: list[dict] | None) -> dict[str, dt.datetime]:
    """Which runs a `bot-done` marker declares FINISHED, and when it said so (#5030).

    This published END state is the only way a task-id claim can be aged by a reader that has no
    kanban board: a decimal run can be asked of GitHub, a kanban task id only of the host that owns
    the board, and a CI lane has neither. A `bot-done` without `run=` publishes no end state - it
    still decides the newest-marker rule, but it names no run. The newest stamp per token wins, so a
    claim re-opened after an earlier release is not released by that release.
    """
    out: dict[str, dt.datetime] = {}
    for c in comments or []:
        m = DONE_RE.search(c.get("body") or "")
        if not m or not m.group("run"):
            continue
        at = _at(c)
        if at is None:
            continue
        token = m.group("run")
        if token not in out or at > out[token]:
            out[token] = at
    return out


#: The run-liveness probe's default transport: one `gh` call, its stdout. Promoted here from the
#: byte-identical copies the legs once kept (issue #799), so the claim path has ONE definition.
def _gh(args: list[str]) -> str:
    """One `gh` call, its stdout. Raises with the real stderr when gh fails."""
    r = subprocess.run(["gh", *args], capture_output=True, text=True, env=bounded_env())  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode != 0:
        raise RuntimeError(f"gh {' '.join(args)} failed: {r.stderr.strip()}")
    return r.stdout


#: How many open issues one `gh api` page requests. Pages repeat until a SHORT page (< per_page),
#: so the scan covers the whole board however large it grows (issue #2847).
ISSUE_PAGE = 100


def paginate_open_issues(gh_call, repo: str, per_page: int = ISSUE_PAGE) -> list[dict]:
    """Every open issue (never a pull request), newest-first, paged to exhaustion.

    `gh_call(args: list[str])` runs one `gh` command and returns its stdout, so each caller plugs in
    its own transport seam (the bots carry different ones; the claim liveness probe has a third).

    The `issues` endpoint returns pull requests alongside issues, so they are filtered out here,
    where only one caller could forget them. `gh issue list --limit 200` used to be the scan, but it
    is a single newest-first page of 200: once the open board exceeds that, the older half is
    invisible to every pairwise scan (issue #2847, measured with `registry_change_issue` behind
    open-list position 100). Walking the API `?per_page=&page=` and stopping on a short page covers
    the whole board. Keys are normalised to those `gh issue list --json` produced (`createdAt`), so
    consumers read the same shape they did before.
    """
    out: list[dict] = []
    page = 1
    while True:
        raw = gh_call(["api", f"repos/{repo}/issues?state=open&per_page={per_page}&page={page}"])
        arr = json.loads(raw or "[]")
        arr = [i for i in arr if not i.get("pull_request")]
        for i in arr:
            i["createdAt"] = i.pop("created_at", "") or i.get("createdAt", "")
        out.extend(arr)
        if len(arr) < per_page:
            return out
        page += 1


#: One per-process cache of the liveness probe (issue #291, #799): a leg cannot grow its own, so
#: two readers in the same process agree about whether the run that posted a claim is still going.
#: Keys are the marker's token, a decimal workflow run or a kanban task id (#3358).
_LIVE: dict[int | str, "bool | None"] = {}

#: A kanban task id (#3358, #5027) names no GitHub run, so GitHub can never age it. The board is
#: the only place that knows the task's state, and these are the states a task has FINISHED in;
#: every other status is still open. The reader only reads the board - it never writes to it.
TERMINAL_TASK_STATUS = {"done", "archived", "released", "crashed", "timed_out", "failed"}


def kanban_db(board: str | None = None) -> str:
    """The board the claim reader may ask about a task id: `HERMES_KANBAN_DB`, else the default."""
    return str(board or os.environ.get("HERMES_KANBAN_DB")
               or os.path.expanduser("~/.hermes/kanban.db"))


def task_is_live(task_id: str, board: str | None = None) -> "bool | None":
    """Whether a kanban task is still open, from the board's own sqlite file.

    None whenever the board cannot answer — no file, no table, no such task, an unreadable db. That
    is the same "we could not check" rule the GitHub probe applies, and it never releases a claim.
    """
    db = kanban_db(board)
    if not os.path.exists(db):
        return None
    try:
        conn = sqlite3.connect(f"file:{db}?mode=ro", timeout=5.0)
        try:
            row = conn.execute("SELECT status FROM tasks WHERE id = ?", (task_id,)).fetchone()
        finally:
            conn.close()
    except sqlite3.Error:
        return None
    if row is None:
        return None
    status = str(row[0] or "").strip().lower()
    return status not in TERMINAL_TASK_STATUS if status else None


def run_is_live(run_id: int | str, gh_call=None, board: str | None = None,
                comments: list[dict] | None = None) -> "bool | None":
    """Whether the run that posted a claim is still going: True, False, or None when unknowable.

    A decimal token is a workflow run and is asked of GitHub; a task id is asked of the kanban
    board (#5027). `gh_call(args)` is the CALLER's own gh runner, defaulting to this module's `_gh`;
    `board` is the board path, defaulting to `HERMES_KANBAN_DB`; `comments` is the subject's thread,
    and a task token whose END state a `bot-done` marker in that thread published answers False from
    the marker alone - no sqlite file opened, which is the only way a CI lane (which has no board)
    can age a task-id claim (#5030). The injectable forms stay for tests (a fake `gh` on PATH, a
    throwaway board); production uses the one transport here, so a leg cannot carry a drifted copy.
    None means the state could not be read (unknown id, a CLI failure, a shape we do not recognise,
    a runner with no board) and must NEVER release a claim: "we could not check" is not "it is
    gone". The answer is cached per token for the life of the process; a published end state is
    consulted before the cache, so a release never loses to an earlier, less-informed read.
    """
    token = str(run_id)
    if not token.isdigit() and comments and token in closed_runs(comments):
        _LIVE[run_id] = False                    # the writer said so on the subject
        return False
    if run_id not in _LIVE:
        if token.isdigit():
            _LIVE[run_id] = _read_run_is_live(gh_call or _gh, token)
        else:
            _LIVE[run_id] = task_is_live(token, board)
    return _LIVE[run_id]


def _read_run_is_live(gh_call, run_id: int | str) -> "bool | None":
    """One uncached probe: parse the run's `status`/`conclusion` without ever releasing on doubt."""
    try:
        data = json.loads(gh_call(["run", "view", str(run_id), "--json", "status,conclusion"]) or "{}")
    except Exception:  # noqa: BLE001 - any failure means unknown, never dead
        return None
    if not isinstance(data, dict):
        return None
    status = str(data.get("status") or "").strip().lower()
    if status == "completed":
        return False
    if status in ("queued", "in_progress", "pending", "requested", "waiting"):
        return True
    return None


def occupant(comments: list[dict] | None, bot: str, now: dt.datetime | None = None,
             ttl: dt.timedelta = CLAIM_TTL, is_live=None) -> dict | None:
    """The freshest claim by ANOTHER bot that still HOLDS, or None."""
    dec = _decide(comments, bot, now, ttl, is_live)
    return dec if dec and dec["hold"] and dec["work"] else None


def _at(comment: dict) -> dt.datetime | None:
    """When the comment was posted: its createdAt, else the stamp inside a marker."""
    raw = comment.get("createdAt")
    for cand in (raw, *(m.group("at") for m in (CLAIM_RE.search(comment.get("body") or ""),
                                                DONE_RE.search(comment.get("body") or ""))
                       if m)):
        if not cand:
            continue
        try:
            return dt.datetime.strptime(str(cand)[:19], "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=dt.timezone.utc)
        except ValueError:
            continue
    return None


def _decide(comments: list[dict] | None, bot: str, now: dt.datetime | None = None,
            ttl: dt.timedelta = CLAIM_TTL, is_live=None) -> dict | None:
    """The newest non-self comment and what it means: does it HOLD the subject, and why not.

    A claim holds while it is fresher than the TTL ITS OWN MARKER announced (the caller's `ttl` is
    the fallback for a legacy marker) and, when the marker names a run and the caller can ask,
    while that run is still going. A `done` comment decides by its outcome word instead.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    mine = bot.lower()
    newest = None
    for c in comments or []:
        at = _at(c)
        if at is None or at > now + dt.timedelta(minutes=5):
            continue
        marker = CLAIM_RE.search(c.get("body") or "")
        if marker and marker.group("bot").lower() == mine:
            continue                      # my own claim: my subject
        dm = DONE_RE.search(c.get("body") or "")
        if not marker and not dm:
            continue                      # a plain comment holds nothing: only a claim marker does
        if newest is None or at >= newest["at"]:
            newest = {"at": at, "done": bool(dm),
                      "kind": (dm.group("what") or "").strip().lower() if dm else "",
                      "who": (marker.group("bot") if marker else None)
                             or ((c.get("author") or {}).get("login") or "someone"),
                      "work": marker.group("work") if marker else None,
                      "run": marker.group("run") if marker and marker.group("run") else None,
                      "announced": (dt.timedelta(minutes=int(marker.group("ttl")))
                                    if marker and marker.group("ttl") else None),
                      "hold": True, "why": ""}
    if not newest:
        return None

    age = now - newest["at"]
    if newest["done"]:
        kind = newest["kind"]
        if kind in DONE_OCCUPIES:
            newest["why"] = (f"{newest['who']} finished this as `{kind}` - a PR is open and not "
                             f"merged, so leave it to review")
        else:
            newest["hold"] = False          # concluded: refined, closed, merged, cancelled...
        return newest

    window = newest["announced"] or ttl
    if age > window:
        # #292: the writer's number is the one that binds, and the reader says which one it used.
        newest["hold"] = False
        newest["why"] = (f"the claim announced {_say(window)} and that has passed"
                        if newest["announced"] else f"it is older than {_say(window)}")
        return newest
    if newest["run"]:
        closed = closed_runs(comments)
        if newest["run"] in closed and closed[newest["run"]] >= newest["at"]:
            # #5030: the writer published that run's END state on the subject itself, so a reader
            # with no kanban board - every CI lane - releases it without asking anything. A claim
            # written AFTER the release is not released by it: the run reopened the subject.
            newest["hold"] = False
            newest["why"] = f"its run {newest['run']} published a done marker"
            return newest
    if newest["run"] and is_live is not None:
        live = is_live(newest["run"])
        if live is False:
            # #291: the run that held it is over (cancelled, killed, out of budget) - the subject
            # is free NOW, and the reader says so instead of waiting out the TTL in silence.
            newest["hold"] = False
            newest["why"] = f"its run {newest['run']} is no longer running"
            return newest
    return newest


def occupied(comments: list[dict] | None, bot: str, now: dt.datetime | None = None,
             ttl: dt.timedelta = CLAIM_TTL, is_live=None) -> str | None:
    """A reason to SKIP THIS SUBJECT AND TAKE THE NEXT ONE, or None.

    The rule: a recent comment that has not been concluded by a `done` comment means another actor
    is on the subject. The newest non-self comment decides - a claim (or any bot comment) holds it
    for the TTL its marker announced (the caller's `ttl` for a legacy marker) and, when the caller
    can ask, only while the run it names is still going. A claim from THIS bot does not lock this
    bot out.
    """
    now = now or dt.datetime.now(dt.timezone.utc)
    dec = _decide(comments, bot, now, ttl, is_live)
    if not dec or not dec["hold"]:
        return None
    minutes = int((now - dec["at"]).total_seconds() // 60)
    if dec["why"]:
        return dec["why"]
    if dec["work"]:
        return f"claimed by {dec['who']} to {dec['work']} it {minutes} min ago"
    return f"commented on by {dec['who']} {minutes} min ago without a done comment"


def released(comments: list[dict] | None, bot: str, now: dt.datetime | None = None,
             ttl: dt.timedelta = CLAIM_TTL, is_live=None) -> str | None:
    """Why the newest non-self comment does NOT hold any more, or None when there is nothing to say.

    This is the loud half of #291: a subject whose holder is gone is not silently skipped-and-ignored
    by the next bot, the next bot states that it is taking over and what happened to the holder.
    """
    dec = _decide(comments, bot, now, ttl, is_live)
    if not dec or dec["hold"] or dec["done"]:
        return None                          # nothing, still held, or concluded normally
    return (f"{dec['who']} is no longer on this: {dec['why']} - taking it over")

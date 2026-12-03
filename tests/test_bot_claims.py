"""One claim protocol for every bot (issues #261, #263, #279, #285).

A claim is a comment on the SUBJECT a bot is about to mutate - an issue, or a PR - and every other
bot reads it before it picks anything. This file pins the protocol itself: the vocabulary (the two
issue verbs, the two PR verbs), the TTL a reader applies, and the release.
"""

from __future__ import annotations

import datetime as dt
import os
import sqlite3
from pathlib import Path


from scripts import bot_claims

# occupied() ages a claim against the wall clock and ignores a comment stamped in the future
# (clock-skew tolerance), so the fixtures start half an hour ago.
NOW = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=30)


def _c(body: str, at: dt.datetime) -> dict:
    return {"body": body, "createdAt": at.isoformat().replace("+00:00", "Z")}


#: The thread a CI lane reads: a verdict claim the reviewer has already published done (#5030).
#: Its board is absent in the container, so only the published marker can age it.
_THREAD = [_c(bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", NOW,
                                       ttl=dt.timedelta(minutes=240), run_id="t_5030_ci"), NOW),
           _c(bot_claims.done_comment(bot_claims.REVIEWER, NOW + dt.timedelta(minutes=20),
                                      "done", run_id="t_5030_ci"), NOW + dt.timedelta(minutes=20))]


def test_every_bot_that_marks_a_subject_has_a_name_here():
    assert (bot_claims.REFINER, bot_claims.IMPLEMENTER, bot_claims.FIXER, bot_claims.REBASER) == (
        "refiner", "implementer", "fix-bot", "rebase-bot")


def test_the_four_verbs_are_legal_and_anything_else_is_refused():
    """The marker is read by other bots, so an invented verb must not enter it."""
    for bot, work in ((bot_claims.REFINER, "refine"), (bot_claims.IMPLEMENTER, "implement"),
                      (bot_claims.FIXER, "fix"), (bot_claims.REBASER, "rebase")):
        assert bot_claims.claim_comment(bot, work, NOW).startswith(f"<!-- bot-claim: {bot} ")
    try:
        bot_claims.claim_comment(bot_claims.FIXER, "polish", NOW)
    except AssertionError:
        pass
    else:
        raise AssertionError("a made-up work word must be refused, not written into a marker")


def test_a_pr_claim_outlives_a_repair_that_is_still_running():
    """The fix-bot's budget is 180 minutes; a claim that expires under the work it announces would
    hand the branch to the rebase-bot mid-repair."""
    assert bot_claims.PR_CLAIM_TTL > dt.timedelta(minutes=180)
    assert "4 hours" in bot_claims.claim_comment(bot_claims.FIXER, "fix", NOW, ttl=bot_claims.PR_CLAIM_TTL)


def test_a_fresh_repair_holds_the_pr_and_a_done_marker_releases_it():
    """The round trip the rebase-bot relies on."""
    claim = bot_claims.claim_comment(bot_claims.FIXER, "fix", NOW, ttl=bot_claims.PR_CLAIM_TTL)
    comments = [_c(claim, NOW)]
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL) is not None

    done = bot_claims.done_comment(bot_claims.FIXER, NOW + dt.timedelta(minutes=20), "fixed")
    assert bot_claims.occupied(comments + [_c(done, NOW + dt.timedelta(minutes=20))],
                               bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL) is None


def test_a_claim_past_its_ttl_locks_nothing():
    """A crashed run must not freeze a subject forever."""
    old = NOW - dt.timedelta(hours=5)
    comments = [_c(bot_claims.claim_comment(bot_claims.FIXER, "fix", old, ttl=bot_claims.PR_CLAIM_TTL), old)]
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL) is None


def test_an_implementer_that_opened_a_pr_still_holds_its_issue():
    """`pr-open`/`implemented` mark work that is NOT finished, so they hold the subject."""
    body = bot_claims.done_comment(bot_claims.IMPLEMENTER, NOW, "pr-open")
    assert bot_claims.occupied([_c(body, NOW)], bot_claims.REFINER) is not None


def test_the_marker_carries_the_ttl_the_reader_must_apply():
    """#292: the writer's own number binds. Before, the reader applied its OWN ttl and the sentence
    a maintainer read could disagree with what the bots actually did."""
    body = bot_claims.claim_comment(bot_claims.FIXER, "fix", NOW, ttl=dt.timedelta(minutes=30))
    assert "ttl=30m" in body and "30 minutes" in body, body
    assert bot_claims.claims([_c(body, NOW)])[0]["ttl"] == dt.timedelta(minutes=30)


def test_a_short_claim_does_not_block_a_reader_that_would_age_it_for_hours():
    """The #292 regression: a 30-minute claim must NOT hold for the 4 hours a PR reader passes."""
    old = NOW - dt.timedelta(minutes=90)
    body = bot_claims.claim_comment(bot_claims.REBASER, "rebase", old, ttl=dt.timedelta(minutes=30))
    comments = [_c(body, old)]
    assert bot_claims.occupied(comments, bot_claims.FIXER, ttl=bot_claims.PR_CLAIM_TTL) is None
    assert "30 minutes" in (bot_claims.released(comments, bot_claims.FIXER,
                                                ttl=bot_claims.PR_CLAIM_TTL) or "")


def test_a_legacy_marker_falls_back_to_the_readers_ttl():
    """A claim written before #292 carries no ttl: the reader's own value is the only fact there."""
    at = dt.datetime(2026, 10, 14, 11, 30, tzinfo=dt.timezone.utc)
    legacy = "<!-- bot-claim: fix-bot 2026-10-14T11:30:00Z fix -->\nleave it"
    now = at + dt.timedelta(hours=1)
    comments = [_c(legacy, at)]
    assert bot_claims.claims(comments)[0]["ttl"] is None
    assert bot_claims.claims(comments)[0]["run"] is None
    assert bot_claims.occupied(comments, bot_claims.REBASER, now,
                               ttl=bot_claims.PR_CLAIM_TTL) is not None
    assert bot_claims.occupied(comments, bot_claims.REBASER, now,
                               ttl=dt.timedelta(minutes=30)) is None


def test_a_cancelled_run_releases_its_claim_and_says_so():
    """#291: the claim names its run, and a reader that can ask releases it the moment it is over."""
    run_id = 424242
    body = bot_claims.claim_comment(bot_claims.FIXER, "fix", NOW, ttl=bot_claims.PR_CLAIM_TTL,
                                    run_id=run_id)
    assert f"run={run_id}" in body, body
    comments = [_c(body, NOW)]

    # Given the holding run is over -> the subject is free NOW, and the reason names the run
    dead = lambda rid: False                                            # noqa: E731
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=dead) is None
    said = bot_claims.released(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=dead)
    assert said and f"run {run_id} is no longer running" in said, said

    # ...and a run still going holds it, with nothing to announce
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=lambda rid: True) is not None
    assert bot_claims.released(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=lambda rid: True) is None


def test_an_unknown_run_state_never_releases_a_claim():
    """'We could not check' is not 'it is gone': a failed probe must not hand the subject over."""
    body = bot_claims.claim_comment(bot_claims.FIXER, "fix", NOW, run_id=1)
    comments = [_c(body, NOW)]
    assert bot_claims.occupied(comments, bot_claims.REBASER, is_live=lambda rid: None) is not None
    assert bot_claims.occupied(comments, bot_claims.REBASER) is not None, "no probe: ttl decides"


def test_a_concluded_subject_announces_nothing():
    """A `done` release is normal, not news: released() is only for a holder that DISAPPEARED."""
    body = bot_claims.done_comment(bot_claims.FIXER, NOW, "repaired")
    assert bot_claims.released([_c(body, NOW)], bot_claims.REBASER) is None


def test_run_is_live_reads_the_run_status():
    """Each distinct run id gets its own probe; the cache is per run id, never a shared stub."""
    seen = []

    def call(args):
        seen.append(args)
        return '{"status": "in_progress"}'

    assert bot_claims.run_is_live(5, gh_call=call) is True
    assert seen[0][:2] == ["run", "view"] and "--json" in seen[0]
    assert bot_claims.run_is_live(6, gh_call=lambda a: '{"status": "completed"}') is False
    assert bot_claims.run_is_live(7, gh_call=lambda a: '{"status": "weird"}') is None
    assert bot_claims.run_is_live(8, gh_call=lambda a: "not json") is None
    assert bot_claims.run_is_live(9, gh_call=lambda a: "") is None

    def boom(args):
        raise RuntimeError("gh failed")

    assert bot_claims.run_is_live(10, gh_call=boom) is None


def test_the_liveness_probe_is_cached_once_per_run_id_per_process():
    """#799: two readers for the same run id share one cache, so they agree AND pay one gh call."""
    calls = []

    def call(args):
        calls.append(args)
        return '{"status": "in_progress"}'

    assert bot_claims.run_is_live(4242, gh_call=call) is True
    assert bot_claims.run_is_live(4242, gh_call=call) is True   # second reader: no second probe
    assert len(calls) == 1, f"one gh call for one run id, got {len(calls)}"


def test_cancelled_is_a_release_word():
    """A run that stops without finishing can say so, instead of only the TTL releasing it."""
    assert "cancelled" in bot_claims.DONE_RELEASES
    body = bot_claims.done_comment(bot_claims.FIXER, NOW, "cancelled")
    assert bot_claims.occupied([_c(body, NOW)], bot_claims.REBASER) is None


def test_a_live_verdict_claim_is_not_released_while_a_rebase_lands():
    """Negative control (#3270, #3358): an in-flight reviewer verdict holds the PR for every
    reader but the reviewer, so a rebase that lands cannot make the subject look like a free claim.

    The verdict markers actually published by the reviewer carry a KANBAN run id
    (`run=t_8d737592`), not a decimal workflow run. Both spellings must round-trip through
    publish -> CLAIM_RE -> claims() -> occupied(): a marker the reader cannot see is no claim at
    all. Only the reviewer's done, the announced TTL, or the run ending may release it.
    """
    # The kanban case comes first: at the old shape it is the live form that must RED, before
    # the decimal case (which used to parse, as an int) can mask it.
    for run_id, token in (("t_8d737592", "t_8d737592"), (327001, "327001")):
        verdict_at = NOW
        stamp = verdict_at.strftime("%Y-%m-%dT%H:%M:%SZ")
        # The published comment carries the reviewer identity and the verdict state, with its own
        # terms. The token is preserved verbatim, never coerced into an int.
        assert bot_claims.REVIEWER == "pr-reviever"
        published = bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", verdict_at,
                                             ttl=dt.timedelta(minutes=240), run_id=run_id)
        assert f"bot-claim: pr-reviever {stamp} verdict ttl=240m run={token}" in published
        assert "writing a verdict" in published
        verdict = (f"<!-- bot-claim: pr-reviever {stamp} verdict ttl=240m run={token} -->\n"
                   "`pr-reviever` is writing a verdict on this now. Other bots: leave it alone "
                   "for the next 4 hours.")
        comments = [_c(verdict, verdict_at)]

        parsed = bot_claims.claims(comments)
        assert len(parsed) == 1 and parsed[0]["work"] == "verdict", parsed
        assert parsed[0]["ttl"] == dt.timedelta(minutes=240)
        assert parsed[0]["run"] == token, parsed

        # A fake gh says the verdict's run is still going; the reader is the rebase-bot.
        def fake_gh(args):
            assert args[:2] == ["run", "view"] and "status,conclusion" in args, args
            return '{"status": "in_progress"}'

        live = lambda rid: bot_claims.run_is_live(rid, gh_call=fake_gh)   # noqa: E731
        reason = bot_claims.occupied(comments, bot_claims.REBASER,
                                     ttl=bot_claims.PR_CLAIM_TTL, is_live=live)
        assert reason is not None and "pr-reviever" in reason, reason
        assert bot_claims.released(comments, bot_claims.REBASER,
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None
        # The reviewer is not locked out of her own subject.
        assert bot_claims.occupied(comments, "pr-reviever",
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None

        # The reviewer's own done releases it; a rebase landing never does.
        done_at = verdict_at + dt.timedelta(minutes=20)
        done = f"<!-- bot-done: pr-reviever {done_at.strftime('%Y-%m-%dT%H:%M:%SZ')} done -->"
        after = comments + [_c(done, done_at)]
        assert bot_claims.occupied(after, bot_claims.REBASER,
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None

        # A run that ends releases it too, whatever shape its id had.
        dead = lambda rid: False                                        # noqa: E731
        assert bot_claims.occupied(comments, bot_claims.REBASER,
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=dead) is None
        said = bot_claims.released(comments, bot_claims.REBASER,
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=dead)
        assert said and f"run {token} is no longer running" in said, said


def test_a_run_token_cannot_break_out_of_the_marker():
    """#3358: widening run= must not let a writer inject a second marker or a done line."""
    for bad in ("123 run=456", "t_1 --> <!-- bot-done: x 2026-11-29T00:00:00Z", "a/b"):
        for label in ("claim", "defer"):
            try:
                if label == "claim":
                    bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", NOW, run_id=bad)
                else:
                    bot_claims.defer_comment(bot_claims.REVIEWER, NOW, "verdict", "probe",
                                             run_id=bad)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{label}_comment accepted an unsafe run token: {bad!r}")


def _board(tmp_path: Path, task_id: str, status: str) -> Path:
    """A throwaway kanban board with the board's own table, holding one task in `status`."""
    db = tmp_path / f"{task_id}.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE tasks (id TEXT PRIMARY KEY, title TEXT, status TEXT, created_at INTEGER)")
    conn.execute("INSERT INTO tasks (id, title, status, created_at) VALUES (?, ?, ?, ?)",
                 (task_id, "review verdict", status, 1))
    conn.commit()
    conn.close()
    return db


def _verdict_claim(run_id: int | str) -> list[dict]:
    """A reviewer verdict claim, posted inside its announced 4-hour TTL."""
    return [_c(bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", NOW,
                                        ttl=dt.timedelta(minutes=240), run_id=run_id), NOW)]


def test_a_task_id_claim_releases_when_the_board_says_the_task_is_done(tmp_path):
    """#5027: a verdict claim carries a kanban task id, which GitHub cannot age. The board does, and
    a finished task frees the subject long before the TTL the marker announced."""
    db = _board(tmp_path, "t_5027_done", "done")
    comments = _verdict_claim("t_5027_done")

    def gh_must_not_be_called(args):
        raise AssertionError(f"a kanban task id must not be probed as a workflow run: {args}")

    live = lambda rid: bot_claims.run_is_live(rid, gh_call=gh_must_not_be_called,  # noqa: E731
                                             board=str(db))
    assert bot_claims.occupied(comments, bot_claims.REBASER,
                               ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None
    said = bot_claims.released(comments, bot_claims.REBASER,
                               ttl=bot_claims.PR_CLAIM_TTL, is_live=live)
    assert said and "t_5027_done is no longer running" in said, said

    # The release needs no done marker of its own; with one present the subject is free the same way.
    done_at = NOW + dt.timedelta(minutes=20)
    both = comments + [_c(bot_claims.done_comment(bot_claims.REVIEWER, done_at, "done"), done_at)]
    assert bot_claims.occupied(both, bot_claims.REBASER,
                               ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None


def test_an_open_task_id_keeps_the_claim_holding(tmp_path):
    """A task the board still lists as open is work in flight: the subject is not free."""
    for status in ("running", "ready", "review", "blocked"):
        db = _board(tmp_path, f"t_open_{status}", status)
        comments = _verdict_claim(f"t_open_{status}")
        live = lambda rid: bot_claims.run_is_live(rid, board=str(db))   # noqa: E731
        reason = bot_claims.occupied(comments, bot_claims.REBASER,
                                     ttl=bot_claims.PR_CLAIM_TTL, is_live=live)
        assert reason is not None and "pr-reviever" in reason, (status, reason)
        assert bot_claims.released(comments, bot_claims.REBASER,
                                   ttl=bot_claims.PR_CLAIM_TTL, is_live=live) is None


def test_a_board_that_cannot_answer_never_releases_a_claim(tmp_path):
    """No db, no table, no such task, a status the board does not name: all of them are "we could
    not check", and none of them may hand the subject over (the rule #291 set for a dead run)."""
    missing = tmp_path / "no-board-here.db"
    assert bot_claims.run_is_live("t_missing_db", board=str(missing)) is None

    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    assert bot_claims.run_is_live("t_no_table", board=str(empty)) is None

    db = _board(tmp_path, "t_other", "done")
    assert bot_claims.run_is_live("t_not_on_the_board", board=str(db)) is None

    blank = _board(tmp_path, "t_blank", "")
    assert bot_claims.run_is_live("t_blank", board=str(blank)) is None

    comments = _verdict_claim("t_missing_db")
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=lambda rid: bot_claims.run_is_live(rid, board=str(missing))) \
        is not None, "an unreadable board must keep the claim, never release it"


def test_a_decimal_run_id_still_asks_github_and_never_the_board(tmp_path):
    """The branch is by token shape only: a workflow run id keeps its probe, untouched (#799)."""
    db = _board(tmp_path, "t_should_not_be_read", "done")
    seen = []

    def call(args):
        seen.append(args)
        return '{"status": "in_progress"}'

    assert bot_claims.run_is_live(327001, gh_call=call, board=str(db)) is True
    assert seen[0][:2] == ["run", "view"] and "status,conclusion" in seen[0], seen


def test_every_finished_status_releases_and_the_cache_holds(tmp_path):
    """The terminal words are the board's own (#5027), and one token is read once per process."""
    for status in sorted(bot_claims.TERMINAL_TASK_STATUS):
        db = _board(tmp_path, f"t_dead_{status}", status)
        assert bot_claims.run_is_live(f"t_dead_{status}", board=str(db)) is False, status

    db = _board(tmp_path, "t_cached", "running")
    assert bot_claims.run_is_live("t_cached", board=str(db)) is True
    db.unlink()
    assert bot_claims.run_is_live("t_cached", board=str(db)) is True, "one board read per token"


def test_a_done_marker_can_name_the_run_it_closes():
    """#5030: a release is only usable by a board-less reader if it names the run it closes."""
    body = bot_claims.done_comment(bot_claims.REVIEWER, NOW, "done", run_id="t_5030_named")
    m = bot_claims.DONE_RE.search(body)
    assert m and m.group("what") == "done" and m.group("run") == "t_5030_named", body
    assert bot_claims.closed_runs([_c(body, NOW)]) == {
        "t_5030_named": NOW.replace(microsecond=0)}  # a marker stamp is read to the second

    # A leg that IS a workflow run names its own run without every call site carrying the token.
    saved = os.environ.get("GITHUB_RUN_ID")
    os.environ["GITHUB_RUN_ID"] = "47028450943"
    try:
        assert "run=47028450943" in bot_claims.done_comment(bot_claims.REBASER, NOW, "rebased")
    finally:
        if saved is None:
            del os.environ["GITHUB_RUN_ID"]
        else:
            os.environ["GITHUB_RUN_ID"] = saved

    # The widened grammar must not let a writer inject a second marker through the release line.
    for bad in ("t_1 --> <!-- bot-claim: x 2026-11-29T00:00:00Z rebase", "a b"):
        try:
            bot_claims.done_comment(bot_claims.REVIEWER, NOW, "done", run_id=bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"done_comment accepted an unsafe run token: {bad!r}")


def test_a_done_marker_without_a_run_token_publishes_no_end_state():
    """Every release written before #5030 still parses, and still decides the subject the old way."""
    legacy = "<!-- bot-done: refiner 2026-10-14T22:41:55Z refined -->"
    assert bot_claims.DONE_RE.search(legacy).group("run") is None
    assert bot_claims.closed_runs([_c(legacy, NOW)]) == {}
    comments = _verdict_claim("t_5030_legacy") + [_c(legacy, NOW + dt.timedelta(minutes=10))]
    assert bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL) is None


def test_a_task_id_claim_is_released_by_its_published_end_state_without_a_board(tmp_path):
    """#5030 AC 1: the CI-side read answers False from the published marker ALONE.

    The control is the board: it exists here and says the task is still `ready`, so any read that
    consulted it would answer True. A GitHub probe is forbidden outright. Both release paths are
    exercised - the tie where the claim is the marker the newest-marker scan picks, and the ordinary
    order where the done lands after the claim.
    """
    db = _board(tmp_path, "t_5030_ci", "ready")

    def gh_must_not_be_called(args):
        raise AssertionError(f"a kanban task id must not be probed as a workflow run: {args}")

    live = lambda rid: bot_claims.run_is_live(rid, gh_call=gh_must_not_be_called,  # noqa: E731
                                             board=str(db), comments=_THREAD)
    assert bot_claims.run_is_live("t_5030_ci", comments=_THREAD, board=str(db)) is False
    assert bot_claims.occupied(_THREAD, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                              is_live=live) is None

    # The measured tie: claim and release stamped in the SAME second, claim LAST in the thread. The
    # newest-marker scan picks the claim, and the published end state is what frees the subject.
    tie = "t_5030_tie"
    same_second = [
        _c(bot_claims.done_comment(bot_claims.REVIEWER, NOW, "done", run_id=tie), NOW),
        _c(bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", NOW,
                                    ttl=dt.timedelta(minutes=240), run_id=tie), NOW),
    ]
    assert bot_claims.occupied(same_second, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL) is None
    said = bot_claims.released(same_second, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL)
    assert said and f"run {tie} published a done marker" in said, said


def test_an_unpublished_end_state_still_holds_the_task_id_claim(tmp_path):
    """#5030 AC 2: nothing published and no board is UNKNOWN, and UNKNOWN never releases."""
    missing = tmp_path / "no-board-here.db"
    comments = _verdict_claim("t_5030_unpublished")
    assert bot_claims.closed_runs(comments) == {}
    assert bot_claims.run_is_live("t_5030_unpublished", board=str(missing), comments=comments) is None
    live = lambda rid: bot_claims.run_is_live(rid, board=str(missing), comments=comments)  # noqa: E731
    reason = bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                                 is_live=live)
    assert reason is not None and "pr-reviever" in reason, reason
    assert bot_claims.released(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                               is_live=live) is None


def test_a_published_end_state_never_releases_a_claim_written_after_it():
    """A run that reopened the subject is work in flight; the earlier release is not its end state."""
    reopened = "t_5030_reopen"
    earlier = NOW - dt.timedelta(minutes=40)
    closed_at = NOW - dt.timedelta(minutes=30)
    comments = [
        _c(bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", earlier,
                                    ttl=dt.timedelta(minutes=240), run_id=reopened), earlier),
        _c(bot_claims.done_comment(bot_claims.REVIEWER, closed_at, "done", run_id=reopened), closed_at),
        _c(bot_claims.claim_comment(bot_claims.REVIEWER, "verdict", NOW,
                                    ttl=dt.timedelta(minutes=240), run_id=reopened), NOW),
    ]
    assert bot_claims.closed_runs(comments) == {reopened: closed_at.replace(microsecond=0)}
    reason = bot_claims.occupied(comments, bot_claims.REBASER, ttl=bot_claims.PR_CLAIM_TTL,
                                 is_live=lambda rid: None)
    assert reason is not None and "pr-reviever" in reason, reason

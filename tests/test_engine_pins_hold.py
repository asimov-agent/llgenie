"""A pin holds at the newest release that answers the engine's flags (issue #5944).

The daily bump moves an engine to the newest upstream tag. Where that release cannot answer the
flags the skill documents, bumping it publishes an image whose image test can never pass, so the
skill carries the newest *usable* pin and states the reason. Hermetic: it reads the committed
skill and params, never the registry.
"""
from __future__ import annotations

from scripts import engine_image, engine_pin_holds, engine_skills as es

#: Upstream Strata releases from v0.2.24 print their usage with a malformed format string and
#: SIGSEGV on `--help`/`-h` (issue #5944, measured in runs 47518022959 and 47518057860).
STRATA_HELP_CRASH_FROM = engine_pin_holds.hold_for("strata")["below"]


def _release(ref: str) -> tuple[int, ...]:
    return tuple(int(part) for part in ref.lstrip("v").split(".")[:3])


def test_strata_is_held_below_the_release_whose_help_crashes():
    # Given the strata skill, whose newest upstream release segfaults on --help
    skill = es.get_skill("strata")
    # When its pin and the committed params are read
    params = engine_image.load_params("strata")
    # Then the pin predates the broken release, the params carry the same pin,
    # and the skill states the reason for the hold
    assert _release(skill["ref"]) < _release(STRATA_HELP_CRASH_FROM)
    assert params["pinned"] == skill["pinned"]
    assert "Pin hold" in skill["_body"]
    assert "#5944" in skill["_body"]


def test_the_bump_producer_never_picks_a_tag_the_hold_forbids(monkeypatch):
    """Issue #6546: the producer consults the hold before it writes a pin."""

    # Given upstream tags both below and above strata's hold
    from scripts import engine_bump as eb

    out = "\n".join(f"{i:040x}\trefs/tags/{t}" for i, t in enumerate(["v0.2.22", "v0.2.23", "v0.2.24", "v0.2.28"]))

    class P:
        returncode = 0
        stdout = out

    monkeypatch.setattr(eb, "_run", lambda *a, **k: P())

    # When the newest release is resolved for the held engine and for an unheld one
    held = eb._resolve_tag("https://example.invalid/x.git", "v0.2.20", "strata")
    free = eb._resolve_tag("https://example.invalid/x.git", "v0.2.20", "")

    # Then the held engine stops below the hold, the unheld one takes the newest tag
    assert held[0] == "v0.2.23"
    assert free[0] == "v0.2.28"


def test_the_bump_pr_body_states_the_hold():
    """Issue #6546: a held engine's bump PR body names the hold and what it blocks."""

    # Given a bump body rendered for the held engine and one for an unheld engine
    from scripts import engine_bump_pr_body as bb

    kw = dict(ref="v0.2.23", old_sha="a" * 40, new_sha="b" * 40, run_id="1", author="A <a@b.c>",
              repo_slug="o/r")

    # When both are rendered
    held = bb.render_body(engine="strata", **kw)
    free = bb.render_body(engine="llama.cpp", **kw)

    # Then only the held engine's body carries the hold line
    assert "Pin hold" in held and "v0.2.24" in held and "#5944" in held
    assert "Pin hold" not in free

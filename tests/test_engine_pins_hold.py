"""A pin holds at the newest release that answers the engine's flags (issue #5944).

The daily bump moves an engine to the newest upstream tag. Where that release cannot answer the
flags the skill documents, bumping it publishes an image whose image test can never pass, so the
skill carries the newest *usable* pin and states the reason. Hermetic: it reads the committed
skill and params, never the registry.
"""
from __future__ import annotations

from scripts import engine_image, engine_skills as es

#: Upstream Strata releases from v0.2.24 print their usage with a malformed format string and
#: SIGSEGV on `--help`/`-h` (issue #5944, measured in runs 47518022959 and 47518057860).
STRATA_HELP_CRASH_FROM = "v0.2.24"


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

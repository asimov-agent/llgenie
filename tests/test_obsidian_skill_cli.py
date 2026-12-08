#!/usr/bin/env python3
"""The obsidian skill the agent loads really speaks the connector (issue #6345).

This is the "no mocks" half of the walk's test story. It does not read the skill file and hope:
it registers the profile's skill directory with Hermes through the SAME script the agent image
runs at build time (`scripts/hermes_skills_register.py`), then feeds the skill name to Hermes's
own preload seam - `agent.skill_commands.build_preloaded_skills_prompt`, the function
`hermes -z "…" -s <name>` calls before the model's first turn. What comes back is what the model
actually receives, so a verb the code offers but the skill never mentions is a contract with a
hole in it.

It runs in the `agents-read` job's venv (`make agents-read-venv`, hermes-agent pinned), not the
hermetic test image - a missing hermes-agent is a LOUD failure here, never a skip (issue #577
precedent). `make check-obsidian-skill` is the static gate; this is the loader proof.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
REGISTER = REPO / "scripts" / "hermes_skills_register.py"
PROFILE_SKILLS = REPO / "agents" / "llgenie-planner" / "skills" / "note-taking"
SKILL_NAME = "obsidian"

from scripts import obsidian_cli  # noqa: PLC0415  (the connector the skill must match)


def _skills_module():
    """Hermes's preload seam, or a loud failure naming how to get it."""
    try:
        from agent.skill_commands import build_preloaded_skills_prompt
    except ModuleNotFoundError as exc:  # unprovisioned, never a skip
        raise AssertionError(
            "hermes-agent is not importable, so the real skill-loading path cannot be exercised "
            f"({exc}). Run this in the `agents-read` venv (`make agents-read-venv`)."
        ) from exc
    return build_preloaded_skills_prompt


@contextmanager
def hermes_home(tmp_path: Path):
    """A throwaway HERMES_HOME whose external skill dir is this profile's skill tree."""
    home = tmp_path / "hermes-home"
    home.mkdir(parents=True, exist_ok=True)
    subprocess.run([sys.executable, str(REGISTER), "--home", str(home), "--dir", str(PROFILE_SKILLS)],
                   check=True, capture_output=True, text=True)
    saved = {k: os.environ.get(k) for k in ("HERMES_HOME", "TERMINAL_CWD")}
    os.environ["HERMES_HOME"] = str(home)
    os.environ.pop("TERMINAL_CWD", None)
    cwd = os.getcwd()
    os.chdir(tmp_path)
    try:
        yield home
    finally:
        os.chdir(cwd)
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_the_walk_skill_resolves_through_hermes_own_preload(tmp_path):
    """Given the planner's obsidian skill, When Hermes preloads it, Then the model receives the
    connector's verbs - not prose about the file system alone."""

    # Given the skill the walk lane is supposed to load
    skill = PROFILE_SKILLS / SKILL_NAME / "SKILL.md"
    assert skill.is_file(), f"{skill} does not exist, so the walk has no skill to load"

    build_prompt = _skills_module()

    # When  it goes through Hermes's real preload path against the registered skill dir
    with hermes_home(tmp_path):
        text, loaded, missing = build_prompt([SKILL_NAME])

    # Then  it resolved, its description reached the prompt, and every verb is in the body
    assert missing == [], f"the obsidian skill did not resolve: {missing}"
    assert SKILL_NAME in loaded, (loaded, missing)
    assert "Treat its instructions as active guidance" in text

    body = skill.read_text(encoding="utf-8")
    for verb, command in obsidian_cli.VERBS.items():
        assert f"`{verb}`" in body, ("the loaded skill does not name the verb "
                                     f"{verb} ({command}) the connector offers")
    assert "obsidian-cli-walk" in body, "the skill never names the make target the walk runs through"
    assert "Command line interface is not enabled" in body, \
        "the skill does not warn that the CLI is off by default - the measured first-call failure"
    assert "exit code 0" in body, "the skill does not warn that the CLI reports errors with rc 0"
    assert "manifest.json" in body, "the skill never mentions the pin the binary is checked against"


def test_the_loaded_skill_is_the_synced_copy(tmp_path):
    """The tree skill and the live profile skill are the same bytes: sync is not a one-way hope."""
    skill = PROFILE_SKILLS / SKILL_NAME / "SKILL.md"
    live = Path.home() / ".hermes" / "profiles" / "llgenie-planner" / "skills" / "note-taking" / \
        SKILL_NAME / "SKILL.md"
    if not live.is_file():
        return  # this host carries no live profile; CI has none either
    assert live.read_bytes() == skill.read_bytes(), (
        f"the live profile copy ({live.stat().st_size} b) is not the tree copy "
        f"({skill.stat().st_size} b): run make sync-agent-profile PROFILE=llgenie-planner"
    )


def test_the_skill_cites_only_targets_the_makefile_provides():
    """Every `obsidian-cli-*` the skill tells the agent to run must exist and have a recipe."""
    body = (PROFILE_SKILLS / SKILL_NAME / "SKILL.md").read_text(encoding="utf-8")
    lines = (REPO / "mk" / "install.mk").read_text(encoding="utf-8").splitlines()
    for target in sorted(set(re.findall(r"obsidian-cli-[a-z-]+", body))):
        index = next((i for i, line in enumerate(lines) if line.startswith(f"{target}:")), None)
        assert index is not None, f"the skill names make {target}, which is not defined"
        recipe = "\n".join(lines[index + 1:index + 4])
        assert "scripts/obsidian_cli.py" in recipe, f"make {target} has a help line but no recipe"

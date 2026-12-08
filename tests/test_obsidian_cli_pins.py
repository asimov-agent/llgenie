#!/usr/bin/env python3
"""The walk runs a binary the repository can name (issue #6345).

There is no separate `obsidian-cli` package: the CLI IS the Obsidian app, so "the tool this lane
uses" is an Electron bundle. Nothing here is stubbed - these tests read the bytes the repo ships
and the command catalogue captured from the real pinned binary, with no GUI and no Electron
process. They prove four things:

1. `data/vendor/obsidian/manifest.json` is a pin (ref, url, sha256, byte count per artefact);
2. every artefact the pin marks as committed is present and hashes to the pin;
3. the verb table the connector dispatches is a list the real CLI actually offers, read from the
   catalogue `make obsidian-cli-report` captured off the pinned binary - not a wish list;
4. a tampered artefact is caught, not silently run.

`make check-obsidian-pin` is the gate; `make obsidian-cli-vendor` fetches and checks the core.
"""
from __future__ import annotations

import gzip
import re
import shutil
import tempfile
from pathlib import Path

from scripts import obsidian_cli

VENDOR = Path(obsidian_cli.__file__).resolve().parent.parent / "data" / "vendor" / "obsidian"
CATALOGUE = VENDOR / "cli-commands.txt"
LAUNCHER = obsidian_cli.ARTIFACT_LAUNCHER
CORE_GZ = obsidian_cli.ARTIFACT_GZ


def test_the_manifest_is_a_pin_not_a_note():
    """A pin needs the release it came from and a hash plus a byte count per artefact."""
    pin = obsidian_cli.manifest()
    assert pin, f"{VENDOR / 'manifest.json'} is missing"
    assert pin.get("ref") and pin.get("url"), "the pin must name the upstream release"
    artifacts = pin.get("artifacts") or {}
    assert artifacts, "the pin names no artefact"
    for name, record in artifacts.items():
        assert re.fullmatch(r"[0-9a-f]{64}", record.get("sha256", "")), f"{name}: no sha256 pin"
        assert isinstance(record.get("bytes"), int) and record["bytes"] > 0, f"{name}: no byte count"
    assert "obsidian-cli-vendor" in pin.get("_generated_by", ""), \
        "the pin must say which target refreshes it"
    assert pin.get("issue"), "the pin must trace to the issue that created it"
    assert "why" in pin, "the pin must state why it exists"


def test_every_committed_artefact_matches_its_pin():
    """The bytes in the tree are the bytes upstream published - the whole point of the pin."""
    problems = obsidian_cli.verify_pins()
    assert not problems, "supply-chain finding(s): " + "; ".join(problems)
    committed = [n for n, r in (obsidian_cli.manifest().get("artifacts") or {}).items()
                 if r.get("committed")]
    assert committed, "the pin commits nothing, so nothing is actually verified in CI"
    for name in committed:
        path = VENDOR / name
        record = obsidian_cli.manifest()["artifacts"][name]
        assert path.is_file(), f"{name} is pinned as committed but is not in the tree"
        assert path.stat().st_size == record["bytes"], \
            f"{name}: {path.stat().st_size} b on disk, pin says {record['bytes']} b"
        assert obsidian_cli.sha256_file(path) == record["sha256"], f"{name}: hash does not match"


def test_the_vendored_launcher_is_the_loader_that_reaches_the_cli():
    """The 73 KB app.asar is the bootstrap: it must resolve to the pinned core asar."""
    blob = (VENDOR / LAUNCHER).read_bytes()
    for marker in (b"obsidian.asar", b"main.js", b"asarPath", b"app.asar"):
        assert marker in blob, f"the pinned launcher carries no trace of {marker!r}"


def test_the_catalogue_is_the_cli_it_was_captured_from():
    """The committed catalogue is the pinned release's own `help` output, not a hand list (issue #6345).

    It names the release it came from and every verb the connector dispatches appears in it, so the
    verb table is provably a subset of what the binary offers.
    """
    text = CATALOGUE.read_text(encoding="utf-8")
    assert obsidian_cli.manifest()["ref"].lstrip("v") in text, "the catalogue does not name the pinned release"
    commands = {line.strip().split()[0] for line in text.splitlines() if re.match(r"^  [a-z]", line)}
    # `graph` is the one verb the CLI has no command for: the connector builds it from `eval`,
    # so it is not in the catalogue by design (issue #6345).
    missing = sorted(verb for verb in obsidian_cli.VERBS if verb != "graph" and verb not in commands)
    assert not missing, f"the connector offers verbs the pinned CLI never listed: {missing}"
    assert len(commands) >= 30, f"the catalogue captured only {len(commands)} commands"


def test_every_connector_verb_is_a_command_the_pinned_cli_offers():
    """The verb table is checked against the captured catalogue, verb by verb (issue #6345)."""
    catalogue = CATALOGUE.read_text()
    assert catalogue, f"{CATALOGUE} is empty - capture it with make obsidian-cli-report"
    for verb, call in obsidian_cli.VERBS.items():
        command = call.split()[0]
        if command == "eval":
            assert re.search(r"^  eval ", catalogue, re.M), \
                f"{verb} dispatches through eval, which the captured CLI does not offer"
            continue
        assert re.search(rf"^  {re.escape(command)} ", catalogue, re.M), \
            f"the connector offers {verb} ({call}) but the pinned CLI has no {command} command"


def test_the_pinned_core_is_the_release_the_manifest_names():
    """If the core has been fetched (make obsidian-cli-vendor), it must reproduce the pinned hash."""
    gz = obsidian_cli.artifact_path(CORE_GZ)
    if gz is None:
        return  # not fetched on this host; the gate verifies whatever is present
    record = obsidian_cli.manifest()["artifacts"][CORE_GZ]
    assert obsidian_cli.sha256_file(gz) == record["sha256"], "the fetched core is not the pinned core"
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "obsidian.asar"
        with gzip.open(gz, "rb") as source, out.open("wb") as handle:
            handle.write(source.read())
        expected = obsidian_cli.manifest()["extracted"]["obsidian.asar"]["sha256"]
        assert obsidian_cli.sha256_file(out) == expected, "the extracted core does not match the pin"
        assert b"getMarkdownFiles" in out.read_bytes(), \
            "the core has no vault API, so the `graph` verb has no basis"


def test_a_tampered_artefact_is_caught_before_it_runs():
    """The pin is only a control if a mismatch stops the lane."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(VENDOR / LAUNCHER, root / LAUNCHER)
        with (root / LAUNCHER).open("ab") as handle:
            handle.write(b" ")
        problems = obsidian_cli.verify_pins(root)
        assert problems, "a modified binary passed the pin check - the gate is decorative"
        assert any("does not match" in p for p in problems), f"hash drift unnoticed: {problems}"
        assert any("byte" in p for p in problems), f"byte-count drift unnoticed: {problems}"


def test_a_missing_committed_artefact_is_a_finding():
    """Deleting the launcher cannot quietly turn the walk into an unverified one."""
    with tempfile.TemporaryDirectory() as tmp:
        problems = obsidian_cli.verify_pins(Path(tmp))
        joined = " ".join(problems)
        assert LAUNCHER in joined and "not in" in joined, f"absence unnoticed: {problems}"


def test_check_obsidian_pin_is_green_when_the_core_was_never_fetched():
    """The gate is hash-vs-pin, not a fetch check (issue #6345).

    CI runs `make check-obsidian-pin` in a checkout that never fetched the 8.5 MB core
    (the manifest marks it `committed: false`, issue #2484). Reddening that tree was the
    measured defect of run 47513389725, step 28/71: the hermetic gate demanded a file CI
    cannot have. With no build/obsidian/ and intact committed artefacts the gate must pass.
    """
    real_build = obsidian_cli.BUILD
    with tempfile.TemporaryDirectory() as tmp:
        obsidian_cli.BUILD = Path(tmp) / "never-fetched"
        try:
            rc = obsidian_cli.verify_gate()
        finally:
            obsidian_cli.BUILD = real_build
    assert rc == 0, "check-obsidian-pin reddened a clean CI tree for a core it cannot fetch"


def test_check_obsidian_pin_reddens_on_a_mismatch_without_the_core_present():
    """Passing when the core is absent must not make the gate blind to a tampered launcher."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        shutil.copy(VENDOR / "manifest.json", root / "manifest.json")
        shutil.copy(VENDOR / LAUNCHER, root / LAUNCHER)
        with (root / LAUNCHER).open("ab") as handle:
            handle.write(b" ")
        old_vendor, old_manifest, old_build = (obsidian_cli.VENDOR, obsidian_cli.MANIFEST,
                                             obsidian_cli.BUILD)
        obsidian_cli.VENDOR = root
        obsidian_cli.MANIFEST = root / "manifest.json"
        obsidian_cli.BUILD = root / "build"
        try:
            rc = obsidian_cli.verify_gate()
        finally:
            obsidian_cli.VENDOR, obsidian_cli.MANIFEST, obsidian_cli.BUILD = (
                old_vendor, old_manifest, old_build)
    assert rc == 1, "a tampered artefact reached the walk through the gate"

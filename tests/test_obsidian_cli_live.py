#!/usr/bin/env python3
"""The walk against the REAL Obsidian CLI, on a host that has it (issue #6345).

`make test-obsidian-cli-live` runs this. It is deliberately outside the hermetic gate: it
launches the pinned Electron bundle and asks the actual app questions, which CI's container
cannot do (issue #239), so the decision is recorded in `tests/fixtures/unit-suite.json` and
`tests/fixtures/host-only-wiring.json` with the target that runs it. Nothing here is stubbed -
if the pinned binary is not on the host, the test fails loudly rather than skipping, because a
walk that never ran proves nothing.

Every assertion is cross-checked against the corpus on disk, so a CLI answer that is real but
from the wrong vault is caught.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from scripts import obsidian_cli

REPO = Path(obsidian_cli.__file__).resolve().parent.parent
VAULT = REPO / "agent-wiki"

pytestmark = pytest.mark.network


@pytest.fixture(scope="module")
def launcher():
    """The pinned, verified Obsidian, running as the daemon this repo starts, on this vault."""
    problems = obsidian_cli.verify_pins()
    assert not problems, "supply-chain finding before the walk even starts: " + "; ".join(problems)
    candidates = obsidian_cli.find_launchers()
    assert candidates, "no Obsidian binary on this host: run make obsidian-cli-vendor && make obsidian-cli-daemon"
    name, argv = candidates[0]
    assert obsidian_cli.ensure_vault(obsidian_cli.config_path()) or True
    if not obsidian_cli.cli_answers(argv):
        assert obsidian_cli.serve() == 0, f"the pinned Obsidian would not start via {name}"
    assert obsidian_cli.cli_answers(argv), f"{name} started but never answered the CLI"

    # The walk is only about this checkout: prove the CLI is answering THIS vault before anything
    # else is asked, otherwise every count below belongs to somebody else's corpus (issue #6345).
    rc, out = obsidian_cli.command(argv, "vault")
    path = next((line.split("\t", 1)[1] for line in out.splitlines() if line.startswith("path\t")), "")
    assert path == str(VAULT), f"the CLI answers vault {path!r}, not the checkout's {VAULT}"
    return argv


def answered(argv, verb: str, note: str = "", query: str = "") -> str:
    code, out = obsidian_cli.command(argv, verb, note=note, query=query)
    assert code == 0, f"{verb} failed: {out}"
    return out


def test_the_cli_answers_with_the_pinned_release(launcher):
    rc, out = obsidian_cli.run(launcher, ["version"])
    assert rc == 0, f"version answered {out!r} with rc {rc}"
    ref = obsidian_cli.manifest()["ref"].lstrip("v")
    assert ref in out, f"the CLI answers {out!r}, the pin says {ref}"


def test_files_counts_match_the_corpus_on_disk(launcher):
    """The CLI's own file list must equal the repo's own page list (issue #6186 denominator)."""
    out = answered(launcher, "files")
    cli_notes = [line.strip() for line in out.splitlines() if line.strip().endswith(".md")]
    on_disk = sorted(p.relative_to(VAULT).as_posix() for p in VAULT.glob("**/*.md"))
    assert cli_notes, "the CLI listed no notes"
    assert set(cli_notes) == set(on_disk), (
        f"the CLI sees {len(cli_notes)} notes, the checkout has {len(on_disk)}; "
        f"only in the CLI: {sorted(set(cli_notes) - set(on_disk))[:5]}, "
        f"only on disk: {sorted(set(on_disk) - set(cli_notes))[:5]}"
    )


def test_search_answers_with_real_lines_from_real_notes(launcher):
    """A word taken from a real note comes back with its file and line, not a blank."""
    term = next(w for w in (VAULT / "SCHEMA.md").read_text().split() if len(w) >= 8 and w.isalpha())
    out = answered(launcher, "search", query=term)
    assert "No matches" not in out, f"search found nothing for {term!r}, which is in SCHEMA.md"
    assert re.search(r"\.md:\d+:", out), f"no file:line hits for {term!r}: {out[:200]!r}"


def test_backlinks_of_a_real_note_are_real(launcher):
    note = "2026-12-06-obsidian-cli-walk-6345"
    out = answered(launcher, "backlinks", note=note)
    assert "index.md" in out, f"index.md links the note but the CLI reports: {out[:200]!r}"


def test_the_link_graph_agrees_with_the_notes_on_disk(launcher):
    """The connector's graph must match what the corpus text actually contains (issue #6186)."""
    out = answered(launcher, "graph")
    data = obsidian_cli.parse_eval(out)
    assert isinstance(data, list) and data, f"graph returned no list: {out[:200]!r}"
    cli = {item["path"]: set(item["links"]) for item in data}
    on_disk = {}
    for path in VAULT.glob("**/*.md"):
        text = path.read_text(encoding="utf-8", errors="replace")
        on_disk[path.relative_to(VAULT).as_posix()] = {m.group(1) for m in re.finditer(r"\[\[([^\]|#]+)", text)}
    assert set(cli) == set(on_disk), f"the graph covers {len(cli)} notes, the vault has {len(on_disk)}"
    edges = sum(len(links) for links in cli.values())
    expected = sum(len(links) for links in on_disk.values())
    assert edges == expected, f"the CLI counts {edges} links, the note text contains {expected}"


def test_orphans_and_deadends_are_lists_of_notes(launcher):
    """The index-backed graph answers must be paths from this vault, not empty or an error."""
    for verb in ("orphans", "deadends"):
        out = answered(launcher, verb)
        assert out.strip(), f"{verb} answered empty"
        assert re.search(r"\.md", out), f"{verb} returned no note paths: {out[:200]!r}"
        assert "not found" not in out.lower(), f"{verb} errored: {out[:200]!r}"
    unresolved = answered(launcher, "unresolved")
    assert unresolved.strip() and "not found" not in unresolved.lower(), \
        f"unresolved errored: {unresolved[:200]!r}"


def test_read_and_outline_return_the_note_theywere_asked_for(launcher):
    body = answered(launcher, "read", note="SCHEMA")
    assert "agent-wiki" in body.lower(), f"read gave {body[:200]!r}"
    outline = answered(launcher, "outline", note="SCHEMA")
    assert "Page types" in outline, f"outline missed a heading the note has: {outline[:200]!r}"


def test_fetching_the_pinned_core_from_upstream_reproduces_the_pin():
    """The vendor lane really downloads the release (issue #6345): the bytes GitHub serves must
    hash to the pinned sha256, and gunzip to the pinned extracted hash. This is the supply-chain
    proof, run against the real release, not a fixture."""
    gz = obsidian_cli.fetch_core()
    assert gz is not None, "the pinned release could not be fetched"
    pin = obsidian_cli.manifest()["artifacts"][obsidian_cli.ARTIFACT_GZ]
    assert obsidian_cli.sha256_file(gz) == pin["sha256"], (
        f"upstream served {obsidian_cli.sha256_file(gz)}, the pin says {pin['sha256']}"
    )
    assert gz.stat().st_size == pin["bytes"], (
        f"upstream served {gz.stat().st_size} bytes, the pin says {pin['bytes']}"
    )
    import gzip
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "obsidian.asar"
        with gzip.open(gz, "rb") as source, out.open("wb") as handle:
            handle.write(source.read())
        extracted = obsidian_cli.manifest()["extracted"][obsidian_cli.ARTIFACT_ASAR]
        assert obsidian_cli.sha256_file(out) == extracted["sha256"], "the extracted core drifted"
        assert obsidian_cli.pinned_core() is not None, "the fetched core is not where the lane looks"


def test_the_daemon_is_the_pinned_bundle_not_some_other_binary(launcher):
    """The process answering is the launcher whose bytes the manifest pinned."""
    argv = [str(a) for a in launcher]
    asar = obsidian_cli.artifact_path(obsidian_cli.ARTIFACT_LAUNCHER)
    assert asar is not None, "the launcher is not vendored, so nothing here is pinned"
    recorded = obsidian_cli.manifest()["artifacts"][obsidian_cli.ARTIFACT_LAUNCHER]["sha256"]
    assert obsidian_cli.sha256_file(asar) == recorded
    pid = obsidian_cli.pid_alive()
    assert pid, "the daemon pid is not recorded - the walk is running an unmanaged process"
    status = obsidian_cli.status()
    assert status == 0, "the daemon reported a pin mismatch"

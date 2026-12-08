"""The agent-wiki walk lane: the Obsidian CLI install contract (issue #6345).

Offline by design: every test runs against a stub binary written into a temp directory and a
temp Obsidian config, so no GUI and no vault are needed - the real CLI needs the app running,
which is why the targets are host-only (issue #239). The answers the stub replays are the exact
strings the host's Obsidian 1.15.1 produces, quoted in scripts/obsidian_cli.py.
"""
from __future__ import annotations

import json
import sys
import textwrap
from pathlib import Path

import pytest

from scripts import obsidian_cli

STUB = textwrap.dedent(
    """
    import os, sys
    mode = os.environ.get("OBSIDIAN_STUB_MODE", "ok")
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "disabled":
        print("Command line interface is not enabled. Please turn it on in Settings > General > Advanced.")
    elif mode == "wrapper":
        print('Error: Command "-disable-gpu" not found. It may require a plugin to be enabled.')
    elif mode == "novault":
        print("Vault not found.")
    elif mode == "closed":
        print("Unable to connect to the Obsidian main process. Is Obsidian running?")
    elif mode == "gpu":
        print("[FATAL:content/browser/gpu/gpu_data_manager_impl_private.cc:416] "
            "GPU process isn't usable. Goodbye.")
    elif mode == "ok":
        if cmd == "version":
            print("1.15.1 (installer 1.15.1)")
        elif cmd == "files":
            print("\\n".join(["2026-12-05-a.md", "2026-12-06-b.md", "2026-12-06-c.md"]))
        elif cmd == "orphans":
            print("2026-12-05-a.md\\n2026-12-06-b.md")
        elif cmd == "deadends":
            print("2026-12-05-a.md")
        elif cmd == "unresolved":
            print(".github/workflows/registry-sync.yml")
        elif cmd == "search:context":
            print("2026-12-06-c.md:3: orphan count is 2")
        else:
            print("(no matches)")
    """
)


def stub_path(tmp_path: Path) -> Path:
    stub = tmp_path / "obsidian-stub.py"
    stub.write_text(STUB)
    return stub


@pytest.fixture()
def stub_launcher(tmp_path: Path) -> list[str]:
    return [sys.executable, str(stub_path(tmp_path))]


@pytest.fixture()
def config(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setenv("OBSIDIAN_CONFIG_DIR", str(tmp_path / "obsidian-config"))
    return obsidian_cli.config_path()


def test_the_reasons_the_cli_cannot_answer_are_named():
    """Each measured failure mode gets its own reason, not a raw error dump."""
    assert obsidian_cli.classify(
        "Command line interface is not enabled. Please turn it on in Settings > General > Advanced."
    ) == "cli-disabled"
    assert obsidian_cli.classify("Vault not found.") == "vault-not-registered"
    assert obsidian_cli.classify('Error: Command "-disable-gpu" not found.') == "unknown-command"
    assert obsidian_cli.classify("the CLI did not answer within 20s") == "app-not-running"
    assert obsidian_cli.classify(
        "[FATAL:content/browser/gpu/gpu_data_manager_impl_private.cc:416] "
        "GPU process isn't usable. Goodbye."
    ) == "gpu-unusable"
    assert obsidian_cli.classify("1.15.1 (installer 1.15.1)") is None


def test_every_reason_carries_the_fix_to_try():
    for reason in ("cli-disabled", "vault-not-registered", "unknown-command", "app-not-running",
                   "gpu-unusable"):
        assert obsidian_cli.hint(reason), reason


def test_report_states_the_binary_the_version_and_the_vault(config: Path, stub_launcher, capsys):
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text(
        json.dumps({"cli": True, "vaults": {"abc": {"path": str(obsidian_cli.vault_path())}}})
    )
    lines = obsidian_cli.describe_state("stub", stub_launcher, config)
    text = "\n".join(lines)
    assert "1.15.1" in text
    assert "cli: on" in text
    assert "vault: " in text and "registered" in text


def test_report_names_the_paths_it_searched_when_there_is_no_binary(monkeypatch, tmp_path):
    monkeypatch.setattr(obsidian_cli, "find_launchers", lambda: [])
    name, launcher = obsidian_cli.working_launcher()
    assert name == "" and launcher == []
    lines = obsidian_cli.describe_state(name, launcher, tmp_path / "obsidian.json")
    assert "no binary found" in lines[0]
    assert "obsidian-cli" in lines[0]


def test_install_enables_the_cli_and_registers_the_vault(config: Path, stub_launcher, monkeypatch):
    monkeypatch.setenv("OBSIDIAN_CLI", " ".join(stub_launcher))
    assert obsidian_cli.install(config) == 0
    cfg = json.loads(config.read_text())
    assert cfg["cli"] is True
    vault = str(obsidian_cli.vault_path())
    assert any(v.get("path") == vault for v in cfg["vaults"].values())


def test_install_is_idempotent(config: Path, stub_launcher, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_CLI", " ".join(stub_launcher))
    assert obsidian_cli.install(config) == 0
    first = config.read_text()
    assert obsidian_cli.install(config) == 0
    assert config.read_text() == first
    _out, _err = capsys.readouterr()
    assert "already configured" in _out


def test_install_reports_a_reason_when_the_cli_is_still_off(config: Path, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "disabled")
    monkeypatch.setenv("OBSIDIAN_CLI", " ".join([sys.executable, str(stub_path(tmp_path))]))
    assert obsidian_cli.install(config) == 1
    _out, err = capsys.readouterr()
    assert "cli-disabled" in err


def test_a_disabled_cli_is_reported_as_a_reason_not_as_data(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "disabled")
    rc = obsidian_cli.walk([sys.executable, str(stub_path(tmp_path))], "orphan", "")
    _out, err = capsys.readouterr()
    assert rc == 1
    assert "cli-disabled" in err
    assert "make obsidian-cli-install" in err


def test_walk_searches_and_names_the_note_it_outlines(stub_launcher, capsys):
    assert obsidian_cli.walk(stub_launcher, "orphan", "2026-12-06-c") == 0
    out, _err = capsys.readouterr()
    assert "search 'orphan'" in out
    assert "orphan count is 2" in out
    assert "agent-wiki/2026-12-06-c.md" in out


def test_walk_needs_a_query_or_a_note(stub_launcher):
    assert obsidian_cli.walk(stub_launcher, "", "") == 2


def test_census_counts_notes_orphans_dead_ends_and_unresolved_links(stub_launcher, capsys):
    assert obsidian_cli.census(stub_launcher) == 0
    out, _err = capsys.readouterr()
    assert "3 notes, 2 orphan(s), 1 dead end(s), 1 unresolved link(s)" in out


def test_census_reports_the_wrapper_flags_as_a_reason(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "wrapper")
    assert obsidian_cli.census([sys.executable, str(stub_path(tmp_path))]) == 1
    _out, err = capsys.readouterr()
    assert "unknown-command" in err


def test_start_reports_an_open_app_and_launches_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_CLI", f"{sys.executable} {stub_path(tmp_path)}")
    assert obsidian_cli.start() == 0
    out, _err = capsys.readouterr()
    assert "already open" in out


def test_start_names_the_reason_when_the_cli_cannot_answer(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_CLI", f"{sys.executable} {stub_path(tmp_path)}")
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "disabled")
    assert obsidian_cli.start() == 1
    _out, err = capsys.readouterr()
    assert "cli-disabled" in err


def test_install_succeeds_with_the_app_closed(config: Path, tmp_path, monkeypatch, capsys):
    """The deliverable of install is a verified launcher and a registered vault; a closed app
    is a state `make obsidian-cli-start` fixes, not an install failure (issue #6345)."""
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "closed")
    monkeypatch.setenv("OBSIDIAN_CLI", f"{sys.executable} {stub_path(tmp_path)}")
    assert obsidian_cli.install(config) == 0
    out, _err = capsys.readouterr()
    assert "app closed" in out
    assert "make obsidian-cli-start" in out
    cfg = json.loads(config.read_text())
    assert cfg["cli"] is True
    vault = str(obsidian_cli.vault_path())
    assert any(v.get("path") == vault for v in cfg["vaults"].values())


def test_only_a_closed_app_is_a_state_install_can_leave(config):
    for reason in ("cli-disabled", "vault-not-registered", "unknown-command", "no-binary",
                   "gpu-unusable"):
        rc, note = obsidian_cli.install_verdict(reason, 1)
        assert rc == 1, f"install must fail on {reason}"
        assert obsidian_cli.hint(reason) in note, f"{reason} must carry its fix"
    assert obsidian_cli.install_verdict("app-not-running", 124)[0] == 0
    assert obsidian_cli.install_verdict(None, 0) == (0, "walk ready")
    assert obsidian_cli.install_verdict(None, 1)[0] == 1


def test_a_walk_on_a_gpu_blocked_host_names_the_blocker(tmp_path, monkeypatch, capsys):
    """Measured on this host: every Electron CLI invocation dies in the GPU process before it
    can talk to the socket, so the walk must say that rather than time out silently."""
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "gpu")
    rc = obsidian_cli.walk([sys.executable, str(stub_path(tmp_path))], "orphan", "")
    _out, err = capsys.readouterr()
    assert rc == 1
    assert "gpu-unusable" in err


def test_a_walk_against_a_closed_app_still_fails_with_the_reason(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OBSIDIAN_STUB_MODE", "closed")
    rc = obsidian_cli.walk([sys.executable, str(stub_path(tmp_path))], "orphan", "")
    _out, err = capsys.readouterr()
    assert rc == 1
    assert "app-not-running" in err
    assert "make obsidian-cli-start" in err

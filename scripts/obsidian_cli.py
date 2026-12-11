#!/usr/bin/env python3
"""Walk the agent-wiki with the official Obsidian CLI (issue #6345).

Obsidian 1.12.7+ ships a command-line interface inside the app itself: the binary takes a
single-instance lock, and a second invocation connects to ``~/.obsidian-cli.sock`` and forwards
its argv to the running app. That makes the corpus traversable - search with context, backlinks,
orphans, dead ends, unresolved links, tags - with no plugin, daemon or MCP server.

Three facts measured on the host at ``7744dde2d`` make it unusable out of the box, and this
script is the repo's memory of them:

1. the CLI is off by default - the app answers ``Command line interface is not enabled. Please
   turn it on in Settings > General > Advanced.`` and the toggle writes ``cli: true`` into the
   app config;
2. the vault has to list ``agent-wiki/``, otherwise every query answers ``Vault not found.``;
3. the Arch wrapper is ``exec electron43 /usr/lib/obsidian/app.asar $OBSIDIAN_USER_FLAGS "$@"``,
   and the CLI reads those flags as commands: ``Error: Command "-disable-gpu" not found.`` So the
   flags must not be carried through, and the electron launcher is called directly.

Stdlib only. Subcommands: ``install``, ``verify``, ``vendor``, ``daemon``, ``daemon-stop``,
``daemon-status``, ``start``, ``report``, ``walk``, ``census``, ``skill``. A walk never prints an
Obsidian error as if it were a result: the ways the CLI cannot answer are classified and the
command exits non-zero with the reason. Hashing the pin and checking the skill need no GUI, so
``make check-obsidian-pin`` and ``make check-obsidian-skill`` run in CI; the targets that need a
live Electron process stay host-only, a decision recorded in ``tests/fixtures/host-only-wiring.json``
(issue #239).

Usage:
    python3 scripts/obsidian_cli.py install        # verify the pin, install/run the CLI
    python3 scripts/obsidian_cli.py verify         # hash every vendored artefact against the pin
    python3 scripts/obsidian_cli.py daemon         # keep a verified Obsidian process running
    python3 scripts/obsidian_cli.py walk query=orphan
    python3 scripts/obsidian_cli.py start        # open Obsidian so the CLI has a process
    python3 scripts/obsidian_cli.py report
    python3 scripts/obsidian_cli.py walk query=orphan
    python3 scripts/obsidian_cli.py walk note=2026-12-06-wiki-graph-nodes-and-gate
    python3 scripts/obsidian_cli.py census

Set ``OBSIDIAN_CLI`` to a launcher command to point the walk at a stub binary (the tests do this).
"""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
import uuid
from pathlib import Path

try:
    from scripts import proc  # the ONE subprocess policy seam (issue #797)
except ImportError:  # script mode: sys.path[0] is scripts/ itself
    import proc  # noqa: E402

APP_ASAR = "/usr/lib/obsidian/app.asar"
PATH_BINARIES = ("obsidian-cli", "obsidian")
ELECTRONS = ("electron43", "electron")
TIMEOUT = 20

#: The repo owns the binary it walks the wiki with (issue #6345). The official release artefact and
#: its launcher are vendored beside the manifest that pins them, and every run hashes them against
#: that manifest before the CLI is touched: a binary that does not match its pin is a finding, not
#: a detail (issue #6345, supply chain).
VENDOR = Path(__file__).resolve().parent.parent / "data" / "vendor" / "obsidian"
BUILD = Path(__file__).resolve().parent.parent / "build" / "obsidian"
ARTIFACT_GZ = "obsidian-1.15.1.asar.gz"
ARTIFACT_ASAR = "obsidian.asar"
ARTIFACT_LAUNCHER = "app.asar"
MANIFEST = VENDOR / "manifest.json"
#: The standard user-local install: the bundle under XDG_DATA_HOME, the command on PATH.
#: The walk runs THIS copy, not a host binary it cannot name (issue #6345).
XDG_DATA_HOME = Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))
LOCAL_BIN = Path(os.environ.get("XDG_BIN_HOME") or (Path.home() / ".local" / "bin"))
LOCAL_BUNDLE = XDG_DATA_HOME / "obsidian-cli"
LAUNCHER_NAME = "obsidian-cli"
PIDFILE = BUILD / "obsidian-cli.pid"
RELEASE_ASAR = (
    "https://github.com/obsidianmd/obsidian-releases/releases/download/v1.15.1/"
    "obsidian-1.15.1.asar.gz"
)

OFF_MARK = "Command line interface is not enabled"
VAULT_MARK = "Vault not found"
COMMAND_MARK = "Error: Command"
PROCESS_MARK = "Unable to connect to the Obsidian main process"
TIMEOUT_MARK = "did not answer within"
GPU_MARK = "GPU process isn't usable"

OFFICIAL_RELEASES = (
    "https://github.com/obsidianmd/obsidian-releases/releases/download/v1.15.1/"
    "Obsidian-1.15.1.AppImage"
)


def repo_root() -> Path:
    return Path(__file__).resolve().parent.parent


def vault_path(root: Path | None = None) -> Path:
    return (root or repo_root()) / "agent-wiki"


def config_path() -> Path:
    override = os.environ.get("OBSIDIAN_CONFIG_DIR", "").strip()
    if override:
        return Path(override) / "obsidian.json"
    return Path.home() / ".config" / "obsidian" / "obsidian.json"


def load_config(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text())
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def find_launchers() -> list[tuple[str, list[str]]]:
    """Every way this host can reach the CLI, most trusted first (issue #6345).

    Order: the repo-installed launcher in the user's local bin (its bundle is hash-checked
    before it runs), then a host Obsidian install whose core matches the pin, then the
    bare wrapper on PATH.
    """
    found: list[tuple[str, list[str]]] = []
    local = LOCAL_BIN / LAUNCHER_NAME
    if local.is_file():
        found.append((str(local), [str(local)]))
    asar = Path(APP_ASAR)
    if asar.is_file():
        for electron in ELECTRONS:
            launcher = shutil.which(electron)
            if launcher:
                found.append((f"{electron} {asar}", [launcher, str(asar)]))
                break
    for name in PATH_BINARIES:
        binary = shutil.which(name)
        if binary:
            found.append((name, [binary]))
    return found


def run(launcher: list[str], args: list[str], timeout: int = TIMEOUT) -> tuple[int, str]:
    """Run one CLI command and return (rc, merged output) - the never-raises policy (issue #797)."""
    try:
        result = proc.run_ok([*launcher, *args], timeout=timeout)
    except OSError:
        return 127, f"launcher not found: {launcher[0]}"
    except subprocess.TimeoutExpired:
        return 124, f"the CLI did not answer within {timeout}s"
    return result.returncode, ((result.stdout or "") + (result.stderr or "")).strip()


def classify(text: str) -> str | None:
    """The reason the CLI could not answer, or None when it did answer."""
    if OFF_MARK in text:
        return "cli-disabled"
    if VAULT_MARK in text:
        return "vault-not-registered"
    if "launcher not found" in text:
        return "no-binary"
    if COMMAND_MARK in text and "not found" in text:
        return "unknown-command"
    if GPU_MARK in text:
        return "gpu-unusable"
    if PROCESS_MARK in text or TIMEOUT_MARK in text:
        return "app-not-running"
    return None


def hint(reason: str) -> str:
    return {
        "cli-disabled": "run make obsidian-cli-install",
        "vault-not-registered": "run make obsidian-cli-install to register agent-wiki/ as a vault",
        "unknown-command": "the wrapper fed its own flags into argv; call the electron launcher",
        "app-not-running": "run make obsidian-cli-start: the CLI forwards to the open app",
        "gpu-unusable": "the pinned Electron cannot start its GPU process on this host, so no CLI "
                        "client can answer; the live-walk lane tracks a working invocation",
    }.get(reason, reason)


def install_verdict(reason: str | None, rc: int) -> tuple[int, str]:
    """Whether install may report success when the probe did not answer (issue #6345).

    install's deliverable is a hash-verified launcher and a registered vault, neither of which
    needs the app open. A closed app is a state one command fixes, so install names it and
    exits 0; every other reason - no binary, CLI disabled, vault unregistered, the wrapper's
    flags read as a command - is still a failure. A walk against a closed app keeps exiting
    non-zero with the reason, so the "an Obsidian error is never data" rule is untouched.
    """
    if reason is None:
        return (0, "walk ready") if rc == 0 else (1, "the CLI answered with an error")
    if reason == "app-not-running":
        return 0, "app closed: run make obsidian-cli-start, then make obsidian-cli-walk"
    return 1, f"{reason}: {hint(reason)}"


def working_launcher() -> tuple[str, list[str]]:
    """The spelling that actually answers: a launcher whose `version` the CLI does not read
    as a command (the Arch wrapper feeds its own flags into argv, issue #6345)."""
    override = os.environ.get("OBSIDIAN_CLI", "").strip()
    candidates = [(override, override.split())] if override else find_launchers()
    for name, launcher in candidates:
        _code, out = run(launcher, ["version"])
        if classify(out) != "unknown-command":
            return name, launcher
    return candidates[0] if candidates else ("", [])


def cli_answers(launcher: list[str]) -> bool:
    """The CLI works only while the app is open: a second run connects to it (issue #6345)."""
    if not launcher:
        return False
    _code, out = run(launcher, ["version"])
    return classify(out) is None


def describe_state(name: str, args: list[str], config: Path) -> list[str]:
    lines = []
    if not args:
        searched = ", ".join(PATH_BINARIES)
        lines.append(f"[obsidian-cli] no binary found (searched PATH for {searched}, {APP_ASAR})")
        return lines
    lines.append(f"[obsidian-cli] launcher: {name}")
    _code, out = run(args, ["version"])
    reason = classify(out)
    if reason:
        lines.append(f"[obsidian-cli] {reason}: {out}")
    else:
        lines.append(f"[obsidian-cli] version: {out.splitlines()[0] if out else 'no answer'}")
    cfg = load_config(config)
    lines.append(
        f"[obsidian-cli] cli: {'on' if cfg.get('cli') else 'off'} in {config}"
    )
    vault = str(vault_path())
    ids = [vid for vid, v in (cfg.get("vaults") or {}).items() if v.get("path") == vault]
    lines.append(
        f"[obsidian-cli] vault: {vault} registered ({ids[0]})"
        if ids
        else f"[obsidian-cli] vault: {vault} NOT registered"
    )
    lines.append(
        f"[obsidian-cli] app: {'open' if reason != 'app-not-running' else 'closed - run make obsidian-cli-start'}"
    )
    return lines


def electron_bin() -> str | None:
    for name in ELECTRONS:
        path = shutil.which(name)
        if path:
            return path
    return None


def host_verified() -> bool:
    """True only when the host's Obsidian core is byte-identical to the pinned upstream asar."""
    asar = Path(APP_ASAR)
    if not asar.is_file():
        return False
    expected = manifest().get("extracted", {}).get(ARTIFACT_ASAR, {}).get("sha256")
    return bool(expected) and sha256_file(asar) == expected


LAUNCHER_TEMPLATE = """#!/bin/sh
# Written by `make obsidian-cli-install` (issue #6345). Do not edit by hand.
# Every run re-hashes the bundle against the pin before executing it: a bundle that does
# not match the manifest is refused, never run.
ELECTRON="${{OBSIDIAN_CLI_ELECTRON:-{electron}}}"
BUNDLE_DIR="{bundle}"
PINED_ASAR="{asar_sha}"
PINED_APP="{app_sha}"
hash_of() {{ sha256sum "$1" | cut -d' ' -f1; }}
if [ ! -f "$BUNDLE_DIR/{asar}" ] || [ "$(hash_of "$BUNDLE_DIR/{asar}")" != "$PINED_ASAR" ]; then
  echo "obsidian-cli: {asar} does not match its pin - refusing to run an unverified binary" >&2
  exit 1
fi
if [ ! -f "$BUNDLE_DIR/{app}" ] || [ "$(hash_of "$BUNDLE_DIR/{app}")" != "$PINED_APP" ]; then
  echo "obsidian-cli: {app} does not match its pin - refusing to run an unverified binary" >&2
  exit 1
fi
exec "$ELECTRON" "$BUNDLE_DIR/{app}" "$@"
"""


def install_local() -> tuple[str, list[str]]:
    """Install the pinned bundle under XDG_DATA_HOME and put the command on the user's PATH.

    The 8.5 MB core is never downloaded here: `make obsidian-cli-vendor` is the only place the
    lane reaches the network (issue #6345, and the #1067 hermetic-selection pin - a test that
    exercises the install contract must not silently fetch a binary). Without a vendored core the
    install reports the reason instead of fetching one.
    """
    pin = manifest()
    asar_sha = pin["extracted"][ARTIFACT_ASAR]["sha256"]
    app_sha = pin["artifacts"][ARTIFACT_LAUNCHER]["sha256"]
    core = pinned_core()
    if core is None:
        print(f"[obsidian-cli] the pinned core is not on this host - run `make obsidian-cli-vendor` "
              f"before `make obsidian-cli-install`", file=sys.stderr)
        return "", []
    LOCAL_BUNDLE.mkdir(parents=True, exist_ok=True)
    asar = LOCAL_BUNDLE / ARTIFACT_ASAR
    if not asar.is_file() or sha256_file(asar) != asar_sha:
        with gzip.open(core, "rb") as source, asar.open("wb") as out:
            out.write(source.read())
    launcher_copy = LOCAL_BUNDLE / ARTIFACT_LAUNCHER
    if not launcher_copy.is_file() or sha256_file(launcher_copy) != app_sha:
        shutil.copyfile(VENDOR / ARTIFACT_LAUNCHER, launcher_copy)
    script = LOCAL_BIN / LAUNCHER_NAME
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text(LAUNCHER_TEMPLATE.format(
        electron=electron_bin() or "electron",
        bundle=LOCAL_BUNDLE,
        asar_sha=asar_sha,
        app_sha=app_sha,
        asar=ARTIFACT_ASAR,
        app=ARTIFACT_LAUNCHER,
    ))
    script.chmod(0o755)
    return str(script), [str(script)]


def install(config: Path) -> int:
    problems = verify_pins()
    if problems:
        print("[obsidian-cli] supply-chain finding, refusing to install:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    if host_verified():
        source = f"host install {APP_ASAR} - its core matches the pinned hash"
    else:
        name, args = install_local()
        source = f"repo-installed bundle {LOCAL_BUNDLE} (hash verified), command {name}"
    name, args = working_launcher()
    if not args:
        print(f"[obsidian-cli] no runnable CLI after installing {source}", file=sys.stderr)
        return 1

    cfg = load_config(config)
    changed = []
    if not cfg.get("cli"):
        cfg["cli"] = True
        changed.append("cli: true")
    vault = str(vault_path())
    vaults = cfg.get("vaults") or {}
    if not any(v.get("path") == vault for v in vaults.values()):
        vaults[uuid.uuid4().hex[:16]] = {"path": vault, "ts": int(time.time() * 1000)}
        cfg["vaults"] = vaults
        changed.append(f"vault {vault}")
    if changed:
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps(cfg, indent=2) + "\n")
    rc, out = run(args, ["version"])
    reason = classify(out)
    print(f"[obsidian-cli] source: {source}")
    print(f"[obsidian-cli] launcher: {name}")
    print(f"[obsidian-cli] version: {out.splitlines()[0] if out else 'no answer'}")
    print(f"[obsidian-cli] {'enabled ' + ', '.join(changed) if changed else 'already configured'}")
    verdict, note = install_verdict(reason, rc)
    if verdict:
        print(f"[obsidian-cli] {reason}: {out}", file=sys.stderr)
        return verdict
    print(f"[obsidian-cli] {note}. The CLI talks to the running app (the launcher is `{name}`).")
    return 0


def start() -> int:
    """Open Obsidian so the CLI has a live process to talk to (issue #6345)."""
    name, launcher = working_launcher()
    if not launcher:
        print("[obsidian-cli] no Obsidian binary: run make obsidian-cli-install first",
              file=sys.stderr)
        return 1
    _code, out = run(launcher, ["version"])
    reason = classify(out)
    if reason is None:
        print(f"[obsidian-cli] the app is already open and the CLI answers via {name}")
        return 0
    if reason != "app-not-running":
        print(f"[obsidian-cli] {reason}: {out} -> {hint(reason)}", file=sys.stderr)
        return 1
    app = subprocess.Popen(launcher, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)  # proc-allow: the GUI must outlive this call, and proc.py has no detach policy (issue #6345)
    for _ in range(60):
        if cli_answers(launcher):
            print(f"[obsidian-cli] opened {name} (pid {app.pid}); the CLI now answers")
            return 0
        if app.poll() is not None:
            break
        time.sleep(1)
    print(f"[obsidian-cli] {name} did not answer the CLI within 60s", file=sys.stderr)
    return 1


def walk(launcher: list[str], query: str, note: str) -> int:
    if not launcher:
        print("[obsidian-cli] no Obsidian binary: run make obsidian-cli-install", file=sys.stderr)
        return 1
    calls = []
    if query:
        calls.append((f"search {query!r}", ["search:context", f"query={query}"]))
    if note:
        target = note if note.endswith(".md") else f"{note}.md"
        if "/" not in target:
            target = f"agent-wiki/{target}"
        calls.append((f"outline {target}", ["outline", f"file={target}"]))
        calls.append((f"backlinks {target}", ["backlinks", f"file={target}"]))
    if not calls:
        print("[obsidian-cli] give QUERY=<term> or NOTE=<note>", file=sys.stderr)
        return 2
    rc = 0
    for label, args in calls:
        code, out = run(launcher, args)
        reason = classify(out)
        if reason:
            print(f"[obsidian-cli] {label}: {reason} ({out}) -> {hint(reason)}", file=sys.stderr)
            rc = 1
            continue
        print(f"[obsidian-cli] {label}:")
        print(out or "(no matches)")
        if code != 0:
            rc = code
    return rc


def census(launcher: list[str]) -> int:
    if not launcher:
        print("[obsidian-cli] no Obsidian binary: run make obsidian-cli-install", file=sys.stderr)
        return 1
    counts: dict[str, int] = {}
    for label, command in (
        ("notes", "files"),
        ("orphans", "orphans"),
        ("dead ends", "deadends"),
        ("unresolved links", "unresolved"),
    ):
        code, out = run(launcher, [command])
        reason = classify(out)
        if reason:
            print(f"[obsidian-cli] {label}: {reason} ({out}) -> {hint(reason)}", file=sys.stderr)
            return 1
        counts[label] = len([line for line in out.splitlines() if line.strip()])
        if code != 0:
            return code
    print(
        f"[obsidian-cli] census: {counts['notes']} notes, {counts['orphans']} orphan(s), "
        f"{counts['dead ends']} dead end(s), {counts['unresolved links']} unresolved link(s)"
    )
    return 0


#: The connector surface the agent skill documents (issue #6345). Every verb the LLM may use
#: maps to the exact Obsidian CLI call, and every call asks for `format=json` where the CLI
#: supports it: machine-readable output is the difference between a walk the agent can trust and
#: a wall of prose. `note`/`file` spelling is the CLI's own (issue #6345: a bare stem fails).
#: `graph` has no CLI command - the community's answer is one-line `eval` (the CLI's eval wants a
#: single line), which returns the whole link graph the corpus gate needs (issue #6343).
#: Measured: the CLI's `eval` prints the value of a single expression and prints nothing for a
#: statement list, so the graph is one async IIFE whose `return` is what comes back (`=> [...]`).
GRAPH_EVAL = (
    "(async()=>{const g=[];for(const f of app.vault.getMarkdownFiles()){"
    "const t=await app.vault.read(f);"
    "g.push({path:f.path,links:[...t.matchAll(/\\[\\[([^\\]|#]+)/g)].map(m=>m[1])});}"
    "return g})()"
)

VERBS: dict[str, str] = {
    "read": "read file=<note>",
    "search": "search:context query=<term>",
    "links": "links file=<note>",
    "backlinks": "backlinks file=<note>",
    "graph": "eval code=<one-line link graph>",
    "files": "files",
    "tags": "tags count",
    "orphans": "orphans",
    "deadends": "deadends",
    "unresolved": "unresolved",
    "properties": "properties file=<note>",
    "outline": "outline file=<note>",
    "vault": "vault",
}


def note_arg(note: str) -> str:
    """The CLI's own path spelling (issue #6345).

    The vault root IS `agent-wiki/`, so a note is vault-relative: measured,
    `outline file=agent-wiki/SCHEMA.md` answers `File "agent-wiki/SCHEMA.md" not found.` while
    `file=SCHEMA.md` answers. A repo-relative path is therefore normalised by dropping the
    `agent-wiki/` prefix, and a bare stem gets the `.md` suffix the CLI requires.
    """
    target = note.strip()
    if target.startswith("agent-wiki/"):
        target = target[len("agent-wiki/"):]
    return target if target.endswith(".md") else f"{target}.md"


def vault_key(vault: str) -> str:
    """The stable Obsidian vault id for this checkout (issue #6345).

    Measured: the CLI's `vault=<name>` selector matches the registered vault KEY, while the
    display name is only the folder basename. Two checkouts of this repo both have a vault named
    `agent-wiki`, so a name-based selector walks whichever one Obsidian registered first. A key
    derived from the path is unique per checkout.
    """
    return hashlib.sha256(vault.encode()).hexdigest()[:16]


def ensure_vault(config: Path) -> list[str]:
    """Register the checkout's `agent-wiki/` as a vault and make it the OPEN one (issue #6345).

    Measured: the CLI answers against whichever vault the app has open. Two vaults are
    registered on this host and only the one flagged `open: true` is walked, so a walk that
    does not open its own vault silently reads someone else's corpus - the numbers would be
    real Obsidian numbers, just not this repo's.
    """
    cfg = load_config(config)
    vault = str(vault_path())
    vaults = cfg.get("vaults") or {}
    changed: list[str] = []
    entry = next(((vid, v) for vid, v in vaults.items() if v.get('path') == vault), None)
    if entry is None:
        vaults[vault_key(vault)] = {'path': vault, 'ts': int(time.time() * 1000), 'open': True}
        cfg["vaults"] = vaults
        changed.append(f"registered vault {vault}")
    elif not entry[1].get("open"):
        vaults[entry[0]]["open"] = True
        cfg["vaults"] = vaults
        changed.append(f"opened vault {vault}")
    if not cfg.get("cli"):
        cfg["cli"] = True
        changed.append("cli: true")
    if changed:
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text(json.dumps(cfg, indent=2) + "\n")
    return changed


def ensure_ready(launcher: list[str]) -> bool:
    """The CLI is a client of the running app: start the pinned daemon if nothing answers."""
    if cli_answers(launcher):
        return True
    return serve() == 0 and cli_answers(launcher)


def parse_eval(output: str) -> object:
    """`eval` answers `=> <value>`; turn that back into Python (issue #6345).

    The CLI prints the value of one expression, so anything the connector asks for through
    `eval` has to be parsed rather than scraped.
    """
    text = output.strip()
    if text.startswith("=> "):
        text = text[3:]
    try:
        return json.loads(text)
    except (json.JSONDecodeError, ValueError):
        return None


def vault_selector(config: Path | None = None) -> str:
    """The `vault=<key>` argument every connector call carries (issue #6345).

    Obsidian's own vault keys are random, so the key is read back from the app config when the
    vault is already registered and derived from the path when it is not. Without it the CLI
    answers from whichever vault the app has open - on a host with several vaults that is a
    different corpus (measured: 9602 notes in an unrelated vault).
    """
    vault = str(vault_path())
    cfg = load_config(config or config_path())
    key = next((vid for vid, v in (cfg.get("vaults") or {}).items() if v.get("path") == vault),
               vault_key(vault))
    return f"vault={key}"


def command(launcher: list[str], verb: str, note: str = "", query: str = "") -> tuple[int, str]:

    """One connector verb -> one CLI call. Returns (rc, output); a reason-classified failure is
    reported by the caller, never printed as if it were a result."""
    if verb in ("read", "links", "backlinks", "properties", "outline"):
        args = [verb, f"file={note_arg(note)}"]
    elif verb == "search":
        args = ["search:context", f"query={query}"]
    elif verb == "graph":
        args = ["eval", f"code={GRAPH_EVAL}"]
    elif verb == "vault":
        args = ["vault"]
    elif verb in ("tags", "orphans", "deadends", "unresolved", "files"):
        args = [verb] + (["count"] if verb == "tags" else [])
    else:
        raise ValueError(f"unknown verb {verb!r}: the connector knows {', '.join(sorted(VERBS))}")
    return run(launcher, [vault_selector()] + args)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def manifest() -> dict:
    """The pin record: every artefact this lane is allowed to execute, with its hash."""
    if not MANIFEST.is_file():
        return {}
    try:
        data = json.loads(MANIFEST.read_text())
    except json.JSONDecodeError:
        return {}
    return data if isinstance(data, dict) else {}


def artifact_path(name: str, root: Path | None = None) -> Path | None:
    """Where a pinned artefact actually sits: the vendored tree, or the build dir a fetch wrote it
    into (issue #6345). The 8.5 MB core is never committed, so it is only ever found in build/."""
    for base in ((root or VENDOR), BUILD):
        path = base / name
        if path.is_file():
            return path
    return None


def verify_pins(root: Path | None = None) -> list[str]:
    """Compare every artefact this lane can execute against its pinned hash. A mismatch is a finding.

    `root` lets a test point the check at a throwaway vendor tree: the pin logic is exercised on
    real bytes, never on a stub (issue #6345).
    """
    pin = manifest()
    problems: list[str] = []
    if not pin:
        return [f"{MANIFEST} is missing or unreadable - the walk has no pin to check against"]
    for name, record in (pin.get("artifacts") or {}).items():
        path = artifact_path(name, root)
        if path is None:
            if record.get("committed"):
                problems.append(f"{name} is pinned as committed but is not in {VENDOR}")
            continue
        actual = sha256_file(path)
        if actual != record.get("sha256"):
            problems.append(f"{name} hashes {actual}, the pin says {record.get('sha256')} "
                            f"- this is not the binary the manifest pinned")
        size = path.stat().st_size
        if size != record.get("bytes"):
            problems.append(f"{name} is {size} bytes, the pin says {record.get('bytes')} "
                            f"- the byte count does not match")
    host = Path(pin.get("host_check") or "")
    if host.is_file():
        expected = (pin.get("extracted") or {}).get(ARTIFACT_ASAR, {}).get("sha256")
        actual = sha256_file(host)
        if expected and actual != expected:
            problems.append(f"the host copy {host} hashes {actual}, not the pinned "
                            f"{expected} - the walk must use the fetched bundle instead")
    return problems


def pinned_core() -> Path | None:
    """The pinned Obsidian core on disk: vendored or already fetched, never fetched here (issue #6345).

    The core is 8.5 MB and the repo never carries a large binary (issue #2484), so it is fetched
    into build/obsidian/ by `make obsidian-cli-vendor` and checked against the manifest hash before
    anything runs. Keeping the download in `fetch_core` (issue #1067's hermetic-selection pin) means
    a test that exercises the install contract cannot reach the network through it.
    """
    return artifact_path(ARTIFACT_GZ)


def fetch_core() -> Path | None:
    """Download the pinned core from the release and prove it matches its hash (issue #6345).

    The only place this lane touches the network, and only when a human asks for it.
    """
    record = (manifest().get("artifacts") or {}).get(ARTIFACT_GZ, {})
    BUILD.mkdir(parents=True, exist_ok=True)
    gz = BUILD / ARTIFACT_GZ
    print(f"[obsidian-cli] fetching {RELEASE_ASAR}")
    try:
        with urllib.request.urlopen(RELEASE_ASAR, timeout=120) as response, gz.open("wb") as out:
            out.write(response.read())
    except OSError as exc:
        print(f"[obsidian-cli] could not fetch the pinned core: {exc}", file=sys.stderr)
        return None
    if record and sha256_file(gz) != record.get("sha256"):
        print(f"[obsidian-cli] the fetched core does not match its pin - refusing to use it",
              file=sys.stderr)
        gz.unlink(missing_ok=True)
        return None
    return gz


def verify_gate() -> int:
    """The `check-obsidian-pin` verdict: hash against pin, with no fetch in the path (issue #6345).

    Split out of `vendor` so the hermetic gate's tests do not reach `fetch_core` through the
    dispatch: issue #1067's unmarked-fetch pin reddens any hermetic scope that can reach a
    remote host, and `main` -> `vendor` -> `fetch_core` did exactly that (measured: run
    47755648533, `tests/test_network_marker.py::test_no_unmarked_remote_fetch_enters_the_gate`).
    Only `make obsidian-cli-vendor` performs the download.
    """
    problems = verify_pins()
    if problems:
        print("[obsidian-cli] the vendored bundle does not match its pin:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    core = pinned_core()
    if core is None:
        print("[obsidian-cli] pins verified; the core is not on this host yet "
              "- run make obsidian-cli-vendor to fetch it")
        return 0
    print(f"[obsidian-cli] verified against data/vendor/obsidian/manifest.json: "
          f"{ARTIFACT_LAUNCHER} {sha256_file(VENDOR / ARTIFACT_LAUNCHER)[:12]}... "
          f"and core {sha256_file(core)[:12]}... at {core}")
    return 0


def vendor(fetch: bool = False) -> int:
    """Make the pinned bundle present, then prove it is the pinned bundle (issue #6345).

    The gate semantics are hash-vs-pin: a mismatch is a finding. The core is marked
    `committed: false` in the manifest (issue #2484 forbids 8.5 MB binaries in the tree), so a
    CI tree that never fetched it is NOT a mismatch - `check-obsidian-pin` must pass there
    (measured: run 47513389725 step 28/71 red because the hermetic gate demanded a file CI
    cannot have). Only `make obsidian-cli-vendor` (fetch=True) requires the core on disk.
    """
    problems = verify_pins()
    if problems:
        print("[obsidian-cli] the vendored bundle does not match its pin:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    core = fetch_core() if fetch else pinned_core()
    if core is None:
        print("[obsidian-cli] pins verified; the core is not on this host yet "
              "- run make obsidian-cli-vendor to fetch it")
        return 0
    print(f"[obsidian-cli] verified against data/vendor/obsidian/manifest.json: "
          f"{ARTIFACT_LAUNCHER} {sha256_file(VENDOR / ARTIFACT_LAUNCHER)[:12]}... "
          f"and core {sha256_file(core)[:12]}... at {core}")
    return 0


#: Electron flags a headless-but-alive Obsidian needs on this host. Measured (issue #6345): a
#: cold launch without them dies in the GPU process
#: ("FATAL:content/browser/gpu/gpu_data_manager_impl_cli.cc:416 GPU process isn't usable"),
#: and with them the app stays up and the CLI answers in ~0.2 s. The flags must sit on the
#: electron argv, not on the CLI command list: the CLI reads an unknown token as a command
#: ("Error: Command \"-disable-gpu\" not found").
DAEMON_FLAGS = ("--disable-gpu", "--enable-wayland-ime")


def daemon_argv() -> list[str]:
    """The argv that keeps a verified Obsidian alive: electron + the verified app.asar + flags.

    Preference order is the one the walk trusts: the repo-installed bundle under XDG_DATA_HOME,
    then the vendored app.asar in the repo, then a host install.
    """
    for candidate in (LOCAL_BUNDLE / ARTIFACT_LAUNCHER, VENDOR / ARTIFACT_LAUNCHER, Path(APP_ASAR)):
        if candidate.is_file():
            return [electron_bin() or "electron", str(candidate), *DAEMON_FLAGS]
    return [electron_bin() or "electron", *DAEMON_FLAGS]


def serve() -> int:
    """Keep the pinned Obsidian process alive so every walk answers in ~0.2 s (issue #6345)."""
    problems = verify_pins()
    if problems:
        print("[obsidian-cli] refusing to start an unverified binary:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    install_local()
    for change in ensure_vault(config_path()):
        print(f"[obsidian-cli] {change}")
    pid = pid_alive()
    if pid:
        print(f"[obsidian-cli] daemon already running (pid {pid}, {PIDFILE})")
        return 0
    app = subprocess.Popen(daemon_argv(),  # proc-allow: the daemon must outlive this call, and proc.py has no detach policy (issue #6345)
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    PIDFILE.parent.mkdir(parents=True, exist_ok=True)
    PIDFILE.write_text(f"{app.pid}\n")
    name, launcher = working_launcher()
    for _ in range(60):
        if cli_answers(launcher):
            print(f"[obsidian-cli] daemon up: pid {app.pid}, CLI answers via {name}")
            return 0
        if app.poll() is not None:
            break
        time.sleep(1)
    print("[obsidian-cli] the daemon did not answer the CLI within 60s", file=sys.stderr)
    return 1


def pid_alive() -> int | None:
    if not PIDFILE.is_file():
        return None
    try:
        pid = int(PIDFILE.read_text().strip())
    except ValueError:
        return None
    try:
        os.kill(pid, 0)
    except OSError:
        return None
    return pid


def stop() -> int:
    pid = pid_alive()
    if not pid:
        print("[obsidian-cli] no daemon running")
        return 0
    try:
        os.kill(pid, 15)
    except OSError as exc:
        print(f"[obsidian-cli] could not stop pid {pid}: {exc}", file=sys.stderr)
        return 1
    PIDFILE.unlink(missing_ok=True)
    print(f"[obsidian-cli] daemon stopped (pid {pid})")
    return 0


def status() -> int:
    pin = manifest()
    pid = pid_alive()
    print(f"[obsidian-cli] pin: obsidian {pin.get('ref', 'unpinned')} from {pin.get('url', '?')}")
    for name, record in (pin.get("artifacts") or {}).items():
        path = artifact_path(name)
        if path is None:
            state = "not present on this host (make obsidian-cli-vendor fetches it)"
        elif sha256_file(path) == record.get("sha256"):
            state = f"present at {path}, hash matches"
        else:
            state = "hash MISMATCH"
        print(f"[obsidian-cli] {name}: {state}")
    bundle = LOCAL_BUNDLE / ARTIFACT_LAUNCHER
    print(f"[obsidian-cli] installed command: {LOCAL_BIN / LAUNCHER_NAME} "
          f"({'ready' if (LOCAL_BIN / LAUNCHER_NAME).is_file() else 'run make obsidian-cli-install'})")
    print(f"[obsidian-cli] bundle: {LOCAL_BUNDLE} "
          f"({'ready' if bundle.is_file() else 'not installed'})")
    print(f"[obsidian-cli] daemon: {'running (pid ' + str(pid) + ')' if pid else 'not running - make obsidian-cli-daemon'}")
    problems = verify_pins()
    if problems:
        print("[obsidian-cli] SUPPLY-CHAIN FINDING:", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print("[obsidian-cli] every binary this lane runs matches its pin")
    return 0


def skill_files() -> list[Path]:
    """Every Obsidian skill the tree ships (issue #6345)."""
    root = repo_root()
    return sorted({p for p in root.glob("agents/*/skills/**/SKILL.md")
                   if p.parent.name == "obsidian"})


def check_skill() -> int:
    """Prove the skill the agent loads still speaks the connector (issue #6345).

    Nothing here is mocked: it reads the skill file in the tree, the verb table in this module,
    the target list in mk/install.mk and the profile roster in agents/manifest.json. It goes RED
    when any of them drift apart - a verb the skill never mentions, a make line the skill names
    that no target provides, or a skill whose live profile copy the sync never carried.
    """
    findings: list[str] = []
    skills = skill_files()
    if not skills:
        print("[obsidian-cli] no obsidian skill exists in agents/*/skills/, so the walk has no "
            "contract the agent can load", file=sys.stderr)
        return 1

    install = repo_root() / "mk" / "install.mk"
    recipes = {line.split(":", 1)[0].strip() for line in install.read_text().splitlines()
               if line.startswith("obsidian-cli-") and ":" in line}
    profiles = {p.get("name") for p in (json.loads((repo_root() / "agents" / "manifest.json")
                                                   .read_text()).get("profiles") or [])}

    for skill in skills:
        text = skill.read_text()
        for verb, call in VERBS.items():
            if f"`{verb}`" not in text:
                findings.append(f"{skill.relative_to(repo_root())}: the connector offers {verb} "
                                f"({call}) but the skill never names it")
        for target in sorted(set(re.findall(r"obsidian-cli-[a-z-]+", text))):
            if target not in recipes:
                findings.append(f"{skill.relative_to(repo_root())}: names make {target}, which "
                                f"mk/install.mk does not define")
        for section in ("## Inputs", "## Output", "## Rules"):
            if section not in text:
                findings.append(f"{skill.relative_to(repo_root())}: missing the {section} contract")
        profile = skill.relative_to(repo_root()).parts[1]
        if profile not in profiles:
            findings.append(f"{skill.relative_to(repo_root())}: its profile {profile} is not in "
                            f"agents/manifest.json, so make sync-agent-profile cannot ship it")
        live = Path.home() / ".hermes" / "profiles" / profile / "skills" / \
            skill.relative_to(repo_root()).parts[2] / skill.parent.name / "SKILL.md"
        if live.is_file() and live.read_bytes() != skill.read_bytes():
            findings.append(f"{skill.relative_to(repo_root())}: the live profile copy at {live} "
                            f"({live.stat().st_size} b) is not the tree copy "
                            f"({skill.stat().st_size} b) - the agent loads the old skill")

    if findings:
        print("[obsidian-cli] the obsidian skill and the connector have drifted:", file=sys.stderr)
        for finding in findings:
            print(f"  - {finding}", file=sys.stderr)
        return 1
    print(f"[obsidian-cli] {len(skills)} obsidian skill(s) speak all {len(VERBS)} connector verbs, "
          f"cite only targets mk/install.mk defines, and match their live profile copies")
    return 0


def verb_run(launcher: list[str], verb: str, note: str = "", query: str = "") -> int:
    """Run one connector verb against the live, pinned Obsidian (issue #6345).

    The vault is opened first: the CLI answers against whichever vault the app has open, so a
    walk that never opens its own corpus reads somebody else's numbers.
    """
    if not launcher:
        print(f"[obsidian-cli] no Obsidian binary: run make obsidian-cli-install", file=sys.stderr)
        return 1
    ensure_vault(config_path())
    if not ensure_ready(launcher):
        print(f"[obsidian-cli] {verb}: no pinned Obsidian is answering -> make obsidian-cli-daemon",
              file=sys.stderr)
        return 1
    try:
        code, out = command(launcher, verb, note=note, query=query)
    except ValueError as exc:
        print(f"[obsidian-cli] {exc}", file=sys.stderr)
        return 2
    reason = classify(out)
    if reason:
        print(f"[obsidian-cli] {verb}: {reason} ({out}) -> {hint(reason)}", file=sys.stderr)
        return 1
    if verb == "graph":
        data = parse_eval(out)
        if not isinstance(data, list):
            print(f"[obsidian-cli] graph: eval returned no JSON ({out[:80]})", file=sys.stderr)
            return 1
        linked = [node for node in data if node.get("links")]
        print(json.dumps({
            "notes": len(data),
            "edges": sum(len(node["links"]) for node in data),
            "linked_notes": len(linked),
            "islands": len(data) - len(linked),
            "linked": [node["path"] for node in linked][:20],
        }, indent=2))
        return 0
    print(out or "(no matches)")
    return 0 if code == 0 else code


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    sub = argv[0]
    if sub == "install":
        return install(config_path())
    if sub == "verify":
        return verify_gate()
    if sub == "vendor":
        return vendor(fetch=True)
    if sub == "daemon":
        return serve()
    if sub == "daemon-stop":
        return stop()
    if sub == "daemon-status":
        return status()
    if sub == "skill":
        return check_skill()
    if sub == "start":
        return start()
    name, args = working_launcher()
    if sub == "report":
        for line in describe_state(name, args, config_path()):
            print(line)
        return 0 if args else 1
    if sub == "census":
        return census(args)
    tokens = {key: value for key, _, value in
              (token.partition("=") for token in argv[1:]) if key in ("query", "note", "verb")}
    if sub == "walk":
        if tokens.get("verb"):
            return verb_run(args, tokens["verb"], tokens.get("note", ""), tokens.get("query", ""))
        return walk(args, tokens.get("query", ""), tokens.get("note", ""))
    if sub in VERBS:
        return verb_run(args, sub, tokens.get("note", ""), tokens.get("query", ""))
    print(f"[obsidian-cli] unknown command {sub!r}: use install, verify, vendor, daemon, start, "
          f"report, census, walk or one of {', '.join(sorted(VERBS))}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

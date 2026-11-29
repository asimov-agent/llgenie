"""#3161: the agent image must not mutate PM's python entry across Docker layers.

Failure measured at run 46211673792 / job 141186591667 / head 11681f11: the
pip-upgrade RUN mutated ${HERMES_HOME}/tools/python-3.14.9+... *after* PM had
recorded its digest; `hermes plugins enable nerve` then republished python and
`entry.rename(.previous-entry)` returned [Errno 18] Invalid cross-device link
because the entry lived in a lower Docker layer. The fix upgrades pip in the
same RUN that installed Hermes and re-records PM's realized digest, so no
republish is needed and no rename crosses a layer.

Running this file on the pre-fix tree fails: there is no pip guard in the
install layer and neither helper script exists.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCKERFILE = REPO / "containers/agent/Dockerfile"
GUARD = REPO / "scripts/agent_pip_guard.sh"
DIGEST_SCRIPT = REPO / "scripts/refresh_hermes_pm_digest.py"


def _run_instructions() -> list[str]:
    """Dockerfile RUN instructions with line continuations joined."""
    text = DOCKERFILE.read_text(encoding="utf-8")
    joined: list[str] = []
    current: list[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#") or not stripped:
            continue  # Dockerfile comments are stripped before continuation handling
        if not current and not stripped.upper().startswith("RUN "):
            continue
        if stripped.endswith("\\"):
            current.append(stripped[:-1].rstrip())
            continue
        current.append(stripped)
        joined.append(" ".join(current))
        current = []
    return joined


def test_pip_upgrade_shares_the_hermes_install_layer() -> None:
    runs = _run_instructions()
    install = [run for run in runs if "install_hermes_ci.sh" in run]
    guard = [run for run in runs if "agent_pip_guard.sh" in run]
    assert len(install) == 1, "expected exactly one Hermes install RUN in the agent Dockerfile"
    assert len(guard) == 1, (
        "#3161 regression: there is no pip guard in the agent image. The old standalone "
        "pip-upgrade RUN changed PM's python entry after PM recorded its digest, so nerve "
        "enable republished it across a Docker layer boundary ([Errno 18]). Call "
        "agent_pip_guard.sh from the install_hermes_ci.sh RUN."
    )
    assert install[0] == guard[0], (
        "#3161 regression: pip upgrade must be in the SAME Docker RUN (layer) as "
        f"install_hermes_ci.sh. install={install[0][:160]!r} guard={guard[0][:160]!r}"
    )
    assert "refresh_hermes_pm_digest.py" in GUARD.read_text(encoding="utf-8"), (
        "the guard must re-record PM's digest after mutating the python entry"
    )


def _fake_python(bin_dir: Path, log: Path, *, fail: bool = False) -> None:
    bin_dir.mkdir(parents=True, exist_ok=True)
    script = bin_dir / "python3"
    script.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{log}"\n'
        + ("exit 1\n" if fail else "exit 0\n"),
        encoding="utf-8",
    )
    script.chmod(0o755)


def _guard_env(tmp_path: Path, log: Path) -> dict[str, str]:
    env = dict(os.environ)
    env.update(
        HOME=str(tmp_path),
        HERMES_HOME=str(tmp_path / ".hermes"),
        PATH=f"{tmp_path / 'bin'}:{env['PATH']}",
        PM_DIGEST_SCRIPT=str(tmp_path / "digest.py"),
    )
    return env


def test_guard_upgrades_pip_before_recording_digest(tmp_path: Path) -> None:
    log = tmp_path / "calls.log"
    _fake_python(tmp_path / ".hermes" / "tools" / "python-3.14.9+20261021-linux-x64" / "bin", log)
    (tmp_path / "digest.py").write_text(
        "#!/bin/sh\n" f'printf "digest %s\\n" "$*" >> "{log}"\n', encoding="utf-8"
    )
    (tmp_path / "digest.py").chmod(0o755)

    proc = subprocess.run(["/bin/sh", str(GUARD)], env=_guard_env(tmp_path, log),
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    calls = log.read_text(encoding="utf-8").splitlines()
    assert any(call.startswith("-m pip install") for call in calls), calls
    assert calls[-1] == "digest --package python", calls
    assert "PM python digest re-recorded" in proc.stdout


def test_guard_stops_before_recording_when_pip_upgrade_fails(tmp_path: Path) -> None:
    log = tmp_path / "calls.log"
    _fake_python(tmp_path / ".hermes" / "tools" / "python-3.14.9+20261021-linux-x64" / "bin",
                 log, fail=True)
    (tmp_path / "digest.py").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (tmp_path / "digest.py").chmod(0o755)

    proc = subprocess.run(["/bin/sh", str(GUARD)], env=_guard_env(tmp_path, log),
                          capture_output=True, text=True, check=False)
    assert proc.returncode != 0, "a failed pip upgrade must fail the image build"
    assert not any(call.startswith("digest") for call in log.read_text(encoding="utf-8").splitlines())


def test_digest_helper_uses_pms_own_api_and_current_bytes(tmp_path: Path) -> None:
    pm_root = tmp_path / "pmroot" / "pm"
    pm_root.mkdir(parents=True)
    (pm_root / "__init__.py").write_text("", encoding="utf-8")
    (pm_root / "install.py").write_text(
        "import json, os\n"
        "from pathlib import Path\n"
        "from pm.store import tree_digest\n"
        "class Facts:\n"
        "    def __init__(self, path): self.path = Path(path)\n"
        "    def get(self, name): return json.loads(self.path.read_text())[name]\n"
        "    def record(self, name, version, entry, env, store_root, **kw):\n"
        "        Path(os.environ['RECORDED']).write_text(json.dumps({'name': name, **kw}))\n"
        "class Store:\n"
        "    root = Path(os.environ['STORE_ROOT'])\n"
        "    def entry(self, name): return self.root / name\n"
        "def _facts(): return Facts(os.environ['FACTS_JSON'])\n"
        "def _store(): return Store()\n",
        encoding="utf-8",
    )
    (pm_root / "store.py").write_text(
        "import hashlib, os\n"
        "from pathlib import Path\n"
        "def tree_digest(root):\n"
        "    Path(os.environ['DIGEST_CALLED']).write_text('yes')\n"
        "    h = hashlib.sha256()\n"
        "    for p in sorted(Path(root).rglob('*')):\n"
        "        if p.is_file():\n"
        "            h.update(p.relative_to(root).as_posix().encode()); h.update(p.read_bytes())\n"
        "    return h.hexdigest()\n",
        encoding="utf-8",
    )
    store_root = tmp_path / "tools"
    entry = store_root / "python-3.14.9+20261021-linux-x64"
    (entry / "lib").mkdir(parents=True)
    (entry / "lib" / "pip.py").write_text("pip 26.3\n", encoding="utf-8")
    facts_json = tmp_path / "facts.json"
    facts_json.write_text(json.dumps({"python": {
        "entry": entry.name, "version": "3.14.9+20261021", "env": {},
        "target": "linux-x64", "artifacts": ["sha256:abc"], "digest": "stale",
    }}), encoding="utf-8")
    recorded = tmp_path / "recorded.json"
    digest_called = tmp_path / "digest_called"

    env = dict(os.environ)
    env.update(HERMES_PM_ROOT=str(pm_root.parent), HERMES_HOME=str(tmp_path),
               FACTS_JSON=str(facts_json), STORE_ROOT=str(store_root),
               RECORDED=str(recorded), DIGEST_CALLED=str(digest_called))
    proc = subprocess.run([str(DIGEST_SCRIPT), "--package", "python"], env=env,
                          capture_output=True, text=True, check=False)
    assert proc.returncode == 0, proc.stderr
    assert digest_called.read_text(encoding="utf-8") == "yes"
    got = json.loads(recorded.read_text(encoding="utf-8"))
    assert got["name"] == "python"
    assert got["target"] == "linux-x64" and got["artifacts"] == ["sha256:abc"]
    assert got["digest"] in proc.stdout and got["digest"] != "stale"

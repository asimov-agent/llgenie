"""Issue #2836: the published agent image froze 2025 snapshots of its upstreams.

Hermetic pins for the four chain corrections that keep the published image
current at build time: the docker CLI stage, the Python build-toolchain
upgrade, the apt upgrade of inherited debs, and the Hermes install args that
keep the unused browser/computer-use toolchains out of the published image.
"""

import hashlib
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TEST_DOCKERFILE = REPO / "containers" / "test" / "Dockerfile"
AGENT_DOCKERFILE = REPO / "containers" / "agent" / "Dockerfile"
INSTALL_SCRIPT = REPO / "scripts" / "install_hermes_ci.sh"
PIP_GUARD = REPO / "scripts" / "agent_pip_guard.sh"


def test_test_image_docker_cli_is_current():
    # Given the test image's Dockerfile
    text = TEST_DOCKERFILE.read_text(encoding="utf-8")

    # When the docker CLI COPY stages are read
    copies = re.findall(r"COPY --from=(docker:\S+) ", text)

    # Then every copy pins an explicit CLI version (issue #5871: a floating tag is
    # not re-scannable, and the Go stack grype reports is whatever that tag resolved
    # to at build time), all copies agree, and the superseded tags are gone.
    versions = [c.split(":", 1)[1].split("-")[0] for c in copies]
    assert versions, "the test image must COPY the docker CLI from a docker:<version>-cli stage"
    assert all(v.count(".") >= 2 for v in versions), f"floating CLI tag: {versions}"
    assert len(set(versions)) == 1, f"the CLI stages disagree: {versions}"
    assert tuple(int(p) for p in versions[0].split(".")) >= (29, 10, 1), versions[0]
    assert "docker:27-cli" not in text
    assert "docker:29-cli" not in text


def test_test_image_upgrades_build_toolchain():
    # Given the test image's pip layers, in build order
    text = TEST_DOCKERFILE.read_text(encoding="utf-8")
    upgrade = text.find("pip install --no-cache-dir --upgrade pip setuptools wheel")
    lock = text.find("-r /tmp/requirements.txt")

    # Then the toolchain upgrade lands before the locked install
    assert upgrade != -1, "the test image must upgrade pip/setuptools/wheel"
    assert lock != -1 and upgrade < lock, "the upgrade must precede the locked install"


def test_agent_apt_layer_upgrades_inherited_debs():
    # Given the agent image's runtime apt layer
    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    m = re.search(r"apt-get update; \\\s*\n(?:.*\n)*?\s*apt-get install", text)

    # Then the layer upgrades inherited debs between update and install
    assert m, "no apt update->install layer found"
    assert "apt-get upgrade -y" in m.group(0), m.group(0)


def test_hermes_install_skips_unused_toolchains():
    # Given the agent image's Hermes install args
    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    arg = re.search(r'ARG HERMES_INSTALL_ARGS="([^"]*)"', text)
    env = re.search(r"^ENV HERMES_INSTALL_URL=.*?(?:\n.*?)*?HERMES_INSTALL_ARGS",
                    text, re.M)

    # Then the default skips both toolchains and the env exports it to the install step
    assert arg and "--skip-browser" in arg.group(1) and "--skip-computer-use" in arg.group(1), \
        "the published image must default to skipping the unused toolchains"
    assert env, "HERMES_INSTALL_ARGS must reach the install step via ENV"


def test_install_script_forwards_hermes_args():
    # Given the CI Hermes install seam
    text = INSTALL_SCRIPT.read_text(encoding="utf-8")

    # Then the installer receives the forwarded flag list (issue #2958: the fetched
    # script runs from a verified temp file, not straight off the pipe)
    assert re.search(r'bash "\$installer_tmp" \$\{HERMES_INSTALL_ARGS:-\}', text), \
        "install_hermes_ci.sh must forward HERMES_INSTALL_ARGS to install.sh"


def test_installer_content_is_pinned_and_verified():
    """issue #2958: the Hermes installer is fetched over an unversioned URL. Its content
    must be checked against a pinned sha256 BEFORE the build runs it: a mismatch fails
    the install step instead of shipping into every agent:<hash> image."""
    # Given the pin in the image definition and the check in the install seam
    docker = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    arg = re.search(r'ARG HERMES_INSTALL_SCRIPT_SHA="([0-9a-f]{64})"', docker)
    assert arg, "the Dockerfile must pin the installer content with a sha256 ARG"
    assert re.search(r"HERMES_INSTALL_SCRIPT_SHA=\$\{HERMES_INSTALL_SCRIPT_SHA\}", docker), \
        "the pin must reach the install step via ENV"

    # When  the install script's URL path is read in statement order
    script = INSTALL_SCRIPT.read_text(encoding="utf-8")
    fetch = script.find('curl -fsSL "$HERMES_INSTALL_URL" -o "$installer_tmp"')
    verify = script.find('got_sha="$(sha256sum "$installer_tmp"')
    run = script.find('bash "$installer_tmp"')

    # Then  fetch lands to a file, verification precedes execution, drift exits non-zero
    assert fetch != -1 and verify != -1 and run != -1, "fetch/verify/run statements missing"
    assert fetch < verify < run, "verify must happen BEFORE the fetched script runs"
    assert "exit 1" in script[verify:run], "a content mismatch must fail the install step"


def test_the_pinned_installer_sha_matches_the_bytes_the_url_serves():
    """issue #6225: main run 47613313178 died in the Dockerfile build because the installer the
    URL serves is no longer the bytes the Dockerfile pinned. The lane must measure the pin
    against the live installer, on the real URL, and pass."""
    # Given the pin and the URL in containers/agent/Dockerfile
    import scripts.ci_images as ci_images  # noqa: PLC0415  (the real seam)

    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    pin, url = ci_images.installer_pin(text), ci_images.installer_url(text)
    assert pin and url, "the image must pin both the installer URL and its sha256"

    # When  the same bytes the build fetches are measured
    # Then  they are exactly the pinned ones
    assert ci_images.installer_sha() == 0, (
        f"{url} serves bytes the Dockerfile no longer pins (pin {pin}); re-measure with "
        f"`curl -fsSL {url} | sha256sum` and bump ARG HERMES_INSTALL_SCRIPT_SHA"
    )


def test_a_stale_pin_is_reported_and_a_current_one_is_not(tmp_path):
    """issue #6225: the drift verdict is a computed finding, not a build-time surprise. A pin
    that differs from the served bytes reddens the target; the matching pin clears it."""
    import scripts.ci_images as ci_images  # noqa: PLC0415  (the real seam)

    body = b"#!/usr/bin/env bash\n# hermes installer under test\n"
    current = hashlib.sha256(body).hexdigest()
    docker = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    root = tmp_path / "repo"
    (root / "containers" / "agent").mkdir(parents=True)

    # Given the real Dockerfile with its pin replaced by a stale one
    stale = docker.replace(ci_images.installer_pin(docker), "0" * 64, 1)
    (root / "containers" / "agent" / "Dockerfile").write_text(stale, encoding="utf-8")

    # When  the served bytes are measured against it
    # Then  the target reports the drift and exits 1; with the current pin it exits 0
    assert ci_images.installer_sha(root=root, body=body) == 1, "a stale pin must redden the target"
    (root / "containers" / "agent" / "Dockerfile").write_text(
        stale.replace("0" * 64, current, 1), encoding="utf-8")
    assert ci_images.installer_sha(root=root, body=body) == 0, "the matching pin must clear the target"


def test_the_publish_lane_measures_the_installer_pin_before_it_builds():
    """issue #6225: the check must run in the lane that builds the image, and BEFORE the build —
    a stale pin found after 60 minutes of building is a red run with no artifact."""
    workflow = (REPO / ".github/workflows/publish-agent-image.yml").read_text(encoding="utf-8")
    measure = workflow.index("make agent-image-installer-sha")
    build = workflow.index("run: make publish-agent-image")
    assert measure < build, "the installer pin must be measured before the image is built"


def test_agent_image_stages_profile_import_chain():
    """check_agent_profiles.py imports frontmatter() from check_agent_skills.py at import time,
    and the agent image's build-time provisioning step imports that chain transitively. The
    module must be a hashed build input AND COPY'd into the image's bin dir, or the provisioning
    step dies with ModuleNotFoundError (the latent main breakage issue #2836 caught)."""
    import scripts.ci_images as ci_images  # noqa: PLC0415  (the real seam)

    staged = {p.name for p in ci_images.inputs("agent", REPO)}
    assert "check_agent_skills.py" in staged, sorted(staged)

    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(
        r"COPY check_agent_skills\.py /opt/llgenie/bin/check_agent_skills\.py", text
    ), "the Dockerfile must COPY check_agent_skills.py beside the other profile modules"


def test_agent_dockerfile_never_spells_user_root():
    """issue #2970: the pinned semgrep lane's `last-user-is-root` rule cannot resolve
    its `USER root ... USER <non-root>` exemption span in a file this size, so any
    literal `USER root` instruction in the agent Dockerfile is a blocking ERROR
    finding no reordering can clear. The numeric `USER 0` carries identical uid-0
    privileges and the rule cannot match it. This test pins that shape so the
    literal never returns."""
    lines = [
        line.strip()
        for line in AGENT_DOCKERFILE.read_text(encoding="utf-8").splitlines()
        if re.match(r"^\s*USER\s", line)
    ]
    assert lines, "the agent Dockerfile must carry USER instructions"
    assert not [l for l in lines if re.match(r"^USER\s+root\b", l)], (
        "no literal `USER root` in the agent Dockerfile (semgrep last-user-is-root, #2970)"
    )
    assert any(re.match(r"^USER\s+0(:\d+)?$", l) for l in lines), (
        "the root-privilege stage must use the numeric `USER 0` form"
    )
    assert not re.match(r"^USER\s+root\b", lines[-1]), "the last USER must be non-root"


def _msgpack_guard_snippet(text: str) -> str:
    """Return the shipped guard RUN block from the real Dockerfile, not a copy of it."""
    lines = text.splitlines()
    arg = next(i for i, line in enumerate(lines)
               if line.startswith("ARG MSGPACK_GUARD_ROOTS="))
    start = next(i for i in range(arg, len(lines)) if lines[i].startswith("RUN "))
    block = [lines[start][4:]]  # drop Docker's `RUN ` keyword; keep the shipped shell
    while block[-1].rstrip().endswith("\\"):
        block.append(lines[start + len(block)])
    return "\n".join(block)


def test_agent_dockerfile_refuses_vulnerable_msgpack(tmp_path):
    """issue #2832 / GHSA-6v7p-g79w-8964: the build guard shipped in the real Dockerfile
    must refuse a 1.1.2 artifact and accept a patched one — execute that exact snippet."""
    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    assert re.search(r'^ARG MSGPACK_GUARD_ROOTS="[^"]+"$', text, re.M), \
        "the agent Dockerfile must expose configurable roots for the msgpack guard"
    assert re.search(r"^ENV MSGPACK_GUARD_ROOTS=\$\{MSGPACK_GUARD_ROOTS\}$", text, re.M), \
        "the guard roots must reach the build step"
    guard = _msgpack_guard_snippet(text)
    assert guard.startswith("set -eu;"), guard
    assert "GHSA-6v7p-g79w-8964" in guard

    wheel = tmp_path / "uv" / "wheels-v7" / "pypi" / "msgpack"
    wheel.mkdir(parents=True)
    env = {**os.environ, "MSGPACK_GUARD_ROOTS": str(tmp_path)}

    bad = wheel / "1.1.2-abc.msgpack"
    bad.write_text("vulnerable", encoding="utf-8")
    refused = subprocess.run(["bash", "-c", guard], env=env, capture_output=True, text=True)
    assert refused.returncode != 0, refused.stdout
    assert "GHSA-6v7p-g79w-8964" in refused.stderr, refused.stderr
    assert str(bad) in refused.stderr, refused.stderr

    bad.unlink()
    good = wheel / "1.2.3-abc.msgpack"
    good.write_text("patched", encoding="utf-8")
    passed = subprocess.run(["bash", "-c", guard], env=env, capture_output=True, text=True)
    assert passed.returncode == 0, passed.stderr
    assert passed.stderr == "", passed.stderr
    assert "guard OK" in passed.stdout, passed.stdout


def _pip_vendored_assertion(text: str) -> str:
    """Return the shipped build-time assertion from the real pip guard, not a copy."""
    match = re.search(r"-c '([^']+)'", text)
    assert match is not None, "the pip guard must run an inline version assertion"
    return match.group(1)


def test_agent_build_asserts_patched_pip_vendored_msgpack(tmp_path):
    """issue #2832/#3161: trivy's msgpack finding comes from pip's vendored copy in the
    bundled Python toolchains, so the build must upgrade pip in every interpreter
    and run an assertion that refuses 1.1.2 while accepting a fixed version. The
    upgrade now lives in the guard script that shares the PM publish RUN — pinning
    the old inline Dockerfile spelling here would reject that correct shape."""
    text = AGENT_DOCKERFILE.read_text(encoding="utf-8")
    guard = PIP_GUARD.read_text(encoding="utf-8")
    assert "--upgrade 'pip>=26.3'" in guard, (
        "the agent image's pip guard must upgrade pip to a release vendoring msgpack >= 1.2.1"
    )
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines)
                 if line.startswith("RUN ") and "install_hermes_ci.sh" in line)
    install_run = lines[start]
    for line in lines[start + 1:]:
        if not line.strip() or line.startswith("RUN ") or line.startswith("#"):
            if line.startswith("#"):
                continue  # inline explanation inside the same shell instruction
            break
        install_run += "\n" + line
    assert "/usr/local/bin/agent_pip_guard.sh" in install_run, (
        "the pip guard must share the RUN that publishes PM's python entry (#3161)"
    )
    for root in ("tools/python-*/bin/python3",
                 ".local/share/uv/python/cpython-*/bin/python3",
                 "/usr/local/bin/python3"):
        assert root in guard, f"pip upgrade must cover bundled interpreter root {root}"
    code = _pip_vendored_assertion(guard)
    vendor = tmp_path / "pip" / "_vendor" / "msgpack"
    vendor.mkdir(parents=True)
    (tmp_path / "pip" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "pip" / "_vendor" / "__init__.py").write_text("", encoding="utf-8")
    version_file = vendor / "__init__.py"
    env = {**os.environ, "PYTHONPATH": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}
    for value, should_pass in (("1.1.2", False), ("1.2.1", True), ("1.2.4", True)):
        version_file.write_text(f'__version__ = "{value}"\n', encoding="utf-8")
        result = subprocess.run([sys.executable, "-c", code, "fixture"],
                                env=env, capture_output=True, text=True)
        assert (result.returncode == 0) is should_pass, (value, result.stdout, result.stderr)


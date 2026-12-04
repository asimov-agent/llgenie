"""The agent image's docker CLI comes from a pinned upstream stage, not the distro deb
(issue #5862). Grype reports the published agent image as carrying a Go stack built with
go1.24.4 — one HIGH advisory per package (stdlib, golang.org/x/net, golang.org/x/text,
x/crypto, klauspost/compress), issues #5849-#5865 — and the only way to change that stack
is the Dockerfile that ships the binary. These tests pin the shape of that fix: the deb is
gone, the CLI is copied from an explicit version, and the version is at least the one the
advisory cluster was filed against."""

import re
from pathlib import Path

AGENT_DOCKERFILE = Path(__file__).resolve().parents[1] / "containers" / "agent/Dockerfile"
# the first CLI release whose Go toolchain postdates the advisory cluster's go1.24.4
MIN_CLI = (29, 10, 1)


def test_agent_image_no_longer_installs_the_distro_docker_deb():
    text = AGENT_DOCKERFILE.read_text()
    assert "docker.io" not in text, (
        "the apt docker.io deb is the Go 1.24.4 binary grype reports in the published image "
        "(issues #5849-#5865); the CLI must come from the pinned upstream stage"
    )


def test_agent_image_copies_the_cli_from_an_explicit_cli_version():
    text = AGENT_DOCKERFILE.read_text()
    stages = re.findall(r"COPY --from=docker:([0-9.]+)-cli", text)
    assert stages, "the agent image must COPY the docker CLI from a docker:<version>-cli stage"
    assert all(s.count(".") >= 2 for s in stages), (
        f"a floating CLI tag ({stages}) is not re-scannable: pin an explicit version"
    )
    version = max(tuple(int(p) for p in s.split(".")) for s in stages)
    assert version >= MIN_CLI, f"the CLI stage {version} predates {MIN_CLI}"


def test_the_cli_stage_is_the_same_one_the_test_image_uses():
    """The gates the loop runs are the test image's; both images must carry the same CLI
    version so a finding cleared in one is cleared in the other."""
    agent = AGENT_DOCKERFILE.read_text()
    test = (AGENT_DOCKERFILE.parents[1] / "test/Dockerfile").read_text()
    agent_cli = set(re.findall(r"COPY --from=docker:([0-9.]+)-cli", agent))
    test_cli = set(re.findall(r"COPY --from=docker:([0-9.]+)-cli", test))
    assert agent_cli and agent_cli == test_cli, (
        f"agent {sorted(agent_cli)} vs test {sorted(test_cli)}: the images must pin the same CLI"
    )

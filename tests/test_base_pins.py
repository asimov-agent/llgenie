"""Every base image a generated Dockerfile pulls is pinned to a resolved digest (issue #4984).

The base tag is the sha256 of the rendered base Dockerfile, so a bare `FROM ubuntu:24.04`
never changes and the distro snapshot baked into every engine image stays frozen: measured
2026-12-02, 237 open issues name `linux-libc-dev`, 77 `ffmpeg`, 64 `pillow` and 28 the Go
`stdlib`, and base-cpu/base-cuda/base-rocm/base-vulkan each have exactly 3 published versions,
all created before 2026-11-01. `containers/base-pins.json` pins each upstream ref to the
digest it was built from, which makes a refresh a one-line change that moves the base tag.

Only the registry seam is stubbed (a fake resolver); the rendering, the file and the tag hash
are the real ones.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import base_pins, engine_skills

DIGEST = "sha256:" + "a" * 64
OTHER = "sha256:" + "b" * 64


def _pins(tmp_path: Path, mapping: dict[str, str], monkeypatch) -> Path:
    """Given a pin file on disk, point both the renderer and the checker at it."""
    path = tmp_path / "base-pins.json"
    path.write_text(json.dumps(mapping, indent=2, sort_keys=True) + "\n")
    monkeypatch.setattr(engine_skills, "BASE_PINS_PATH", path)
    monkeypatch.setattr(base_pins, "PINS_PATH", path)
    return path


def test_a_pinned_base_renders_with_its_digest(tmp_path, monkeypatch):
    # Given a pin for ubuntu:24.04
    _pins(tmp_path, {"ubuntu:24.04": DIGEST}, monkeypatch)
    # When the cpu base Dockerfile is rendered
    text = engine_skills.render_base_dockerfile("cpu")
    # Then the pull carries the digest, not the floating tag
    assert f"FROM ubuntu:24.04@{DIGEST}" in text
    assert "FROM ubuntu:24.04\n" not in text


def test_a_base_ref_with_no_pin_renders_bare(tmp_path, monkeypatch):
    # Given a pin file that does not name the ref
    _pins(tmp_path, {"nvidia/cuda:13.0.2-devel-ubuntu24.04": DIGEST}, monkeypatch)
    # When the cpu base is rendered
    text = engine_skills.render_base_dockerfile("cpu")
    # Then nothing is invented: the ref stays as the skill declares it
    assert "FROM ubuntu:24.04" in text


def test_a_malformed_pin_is_not_used(tmp_path, monkeypatch):
    # Given a pin whose value is not a sha256 digest
    _pins(tmp_path, {"ubuntu:24.04": "latest"}, monkeypatch)
    # When the ref is pinned
    # Then the renderer refuses it rather than emitting a fake digest
    assert engine_skills.pin_base("ubuntu:24.04") == "ubuntu:24.04"
    assert base_pins.check() == 1


def test_check_passes_on_the_committed_pins():
    # Given the pins committed in containers/base-pins.json
    # When the gate runs
    rc = base_pins.check()
    # Then every base ref the renderers pull is digest-pinned
    assert rc == 0, "the committed pins do not cover every base ref"
    pins = base_pins.load_pins()
    assert set(pins) >= set(base_pins.base_pins())
    for ref, digest in pins.items():
        assert base_pins.DIGEST_RE.match(digest), f"{ref}: {digest}"


def test_check_names_the_base_ref_that_is_not_pinned(tmp_path, monkeypatch, capsys):
    # Given pins missing one base ref
    _pins(tmp_path, {"ubuntu:24.04": DIGEST}, monkeypatch)
    # When the gate runs
    rc = base_pins.check()
    # Then it fails and says which ref and how to fix it
    captured = capsys.readouterr()
    assert rc == 1
    assert "nvidia/cuda:13.5.0-devel-ubuntu24.04" in captured.out
    assert "make refresh-base-pins" in captured.err


def test_a_pin_change_moves_the_content_addressed_base_tag(tmp_path, monkeypatch):
    # Given the same base ref pinned to two different digests
    _pins(tmp_path, {"ubuntu:24.04": DIGEST}, monkeypatch)
    before = engine_skills.base_tag("cpu")
    _pins(tmp_path, {"ubuntu:24.04": OTHER}, monkeypatch)
    after = engine_skills.base_tag("cpu")
    # Then the tag the engines are built on changes, which is what forces a rebuild
    assert before != after


def test_registry_url_maps_hub_and_ghcr():
    # Given refs from the two registries the repo pulls from
    # Then each maps to its manifest endpoint, with a bare name resolving to Hub's library/
    # namespace and an org-owned name to its own repository
    assert base_pins.registry_url("ubuntu:24.04") == "https://registry-1.docker.io/v2/library/ubuntu/manifests/24.04"
    assert base_pins.registry_url("rocm/dev-ubuntu-24.04:7.0-complete") == "https://registry-1.docker.io/v2/rocm/dev-ubuntu-24.04/manifests/7.0-complete"
    assert base_pins.registry_url("ghcr.io/asimov-agent/llgenie/agent:latest") == "https://ghcr.io/v2/asimov-agent/llgenie/agent/manifests/latest"


def test_refresh_writes_the_resolved_digest(tmp_path, monkeypatch):
    # Given a registry that answers every base ref with a digest
    _pins(tmp_path, {}, monkeypatch)
    calls = []

    def fake_resolve(ref: str) -> str:
        calls.append(ref)
        return DIGEST

    # When the pins are refreshed
    rc = base_pins.refresh(fake_resolve)
    # Then every base ref is pinned and the file is written
    assert rc == 0
    assert calls == base_pins.base_pins()
    assert base_pins.load_pins() == {ref: DIGEST for ref in base_pins.base_pins()}


def test_refresh_drops_a_pin_for_a_base_the_fleet_no_longer_builds(tmp_path, monkeypatch):
    # Given a pin file that still carries the superseded base ref from the previous base tag
    _pins(tmp_path, {"ubuntu:24.04": DIGEST, "nvidia/cuda:13.0.2-devel-ubuntu24.04": OTHER}, monkeypatch)

    def fake_resolve(ref: str) -> str:
        return DIGEST

    # When the pins are refreshed
    rc = base_pins.refresh(fake_resolve)
    # Then the dead ref is gone and every live ref is pinned
    assert rc == 0
    pins = base_pins.load_pins()
    assert "nvidia/cuda:13.0.2-devel-ubuntu24.04" not in pins
    assert set(pins) == set(base_pins.base_pins())


def test_every_base_ref_the_renderers_name_is_pinned_in_the_committed_file():
    # Given the refs the base renderers pull for each backend
    refs = set(base_pins.base_pins())
    # When the committed pin file is read
    pins = base_pins.load_pins()
    # Then every one of them is digest-pinned, so bumping a base moves the base tag
    assert refs <= set(pins), f"unpinned base refs: {sorted(refs - set(pins))}"
    assert all(pins[ref].startswith("sha256:") for ref in refs)


def test_refresh_keeps_the_commit_when_the_registry_cannot_answer(tmp_path, monkeypatch, capsys):
    # Given a pin already committed and a registry that is unreachable
    path = _pins(tmp_path, {"ubuntu:24.04": DIGEST}, monkeypatch)

    def unreachable(ref: str) -> str:
        return ""

    # When the pins are refreshed
    rc = base_pins.refresh(unreachable)
    # Then nothing is dropped or invented, and the run says so
    assert rc == 0
    assert base_pins.load_pins() == {"ubuntu:24.04": DIGEST}
    assert "no digest resolved" in capsys.readouterr().out
    assert json.loads(path.read_text()) == {"ubuntu:24.04": DIGEST}
    assert path.read_text().count(DIGEST) == 1

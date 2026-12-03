"""Issue #5049: the internal base tag must never reach the container builder.

`FROM llgenie/base-<backend>:<hash>` is a readable pin in every committed cell Dockerfile, but the
tag is never published (issue #5022). Only `_combine_base_stage` turns it into a stage inside the same
buildx invocation, so the guard in `scripts/engine_image.py` refuses any Dockerfile text a build route
hands to the builder that still carries it. These tests are hermetic: no container, no network.
"""
from __future__ import annotations

import inspect
from pathlib import Path

import pytest

import scripts.engine_image as ei
import scripts.engine_skills as es

BACKENDS = ("cpu", "cuda", "rocm", "vulkan")


def _cell_texts() -> list[tuple[str, str, str]]:
    """(repo-relative path, text, backend) for every committed cell Dockerfile that FROMs the base tag."""
    out = []
    for df in sorted((es.REPO_ROOT / "containers" / "engines" / "dockerfiles").rglob("Dockerfile.*")):
        text = df.read_text()
        for backend in BACKENDS:
            if f"FROM {es.base_tag(backend)}" in text:
                out.append((str(df.relative_to(es.REPO_ROOT)), text, backend))
                break
    return out


def test_every_committed_cell_dockerfile_carries_the_internal_base_pin():
    """The guard has something to catch: the committed files DO name the internal tag."""
    cells = _cell_texts()
    assert cells, "no committed cell Dockerfile references a base tag"
    assert all(ei.UNPUBLISHED_BASE_REF.search(text) for _, text, _ in cells)


def test_the_seam_removes_the_internal_base_ref_from_every_cell():
    """Every cell that FROMs the base, run through the seam, comes out clean."""
    for path, text, backend in _cell_texts():
        combined = ei._combine_base_stage(backend, text, es.base_tag(backend))
        assert not ei.UNPUBLISHED_BASE_REF.search(combined), f"{path}: seam left an internal base FROM"
        assert "FROM llgenie-base" in combined, f"{path}: seam did not alias the base stage"


def test_the_guard_refuses_a_cell_text_that_skips_the_seam():
    cells = _cell_texts()
    assert cells
    with pytest.raises(SystemExit) as exc:
        ei._no_unpublished_base_ref(cells[0][1], "build")
    message = str(exc.value)
    assert "build" in message and "llgenie/base-" in message and "line" in message
    assert "#5049" in message, "the failure must name the issue that defines the rule"


def test_a_registry_qualified_base_ref_is_allowed():
    text = "FROM ghcr.io/asimov-agent/llgenie/llgenie/base-cpu:168a88cc61\nRUN true\n"
    assert ei._no_unpublished_base_ref(text, "build") == text


def test_the_base_route_is_guarded():
    """build_base's own context Dockerfile passes the same guard (it FROMs the pinned ubuntu)."""
    seen = 0
    for backend in BACKENDS:
        df = es.BASE_DIR / f"Dockerfile.{backend}"
        if df.exists():
            assert ei._no_unpublished_base_ref(df.read_text(), "build_base")
            seen += 1
    assert seen, "no generated base Dockerfile found to guard"


def test_every_named_route_exists_in_the_module():
    for name in ei.CELL_BUILD_ROUTES:
        assert callable(getattr(ei, name, None)), f"CELL_BUILD_ROUTES names a non-function: {name}"


def test_both_context_writes_call_the_guard():
    """Each route's own source runs the guard before the builder sees the text."""
    for route in ("build_base", "build"):
        body = inspect.getsource(getattr(ei, route))
        assert "_no_unpublished_base_ref(" in body, f"{route} writes a Dockerfile without the guard"


def test_the_guard_is_module_scoped_not_a_one_off():
    src = inspect.getsource(ei)
    assert src.count("_no_unpublished_base_ref(") >= 3, "the guard is defined once and applied per route"

"""Hermetic tests for the registry retention rule (issue #4986).

The live registry is never touched: a fake gh seam serves the package list and
version pages, and records the DELETE calls the GC run would make.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import registry_tag_prune as rtp  # noqa: E402


def version(id_: str, created: str, tags: list[str]) -> dict:
    return {"id": id_, "name": f"sha256-{id_}", "created_at": created,
            "metadata": {"container": {"tags": tags}}}


class FakeGh:
    def __init__(self, packages: list[str], versions: dict[str, list[dict]]):
        self.packages = packages
        self.versions = versions
        self.deletes: list[str] = []

    def json(self, path: str):
        if path.startswith("users/") and "packages?package_type" in path:
            return [{"name": p} for p in self.packages]
        for pkg, vs in self.versions.items():
            q = rtp.urllib.parse.quote(pkg, safe="")
            if f"{pkg}/versions" in path or f"{q}/versions" in path:
                return vs
        return None

    def delete(self, path: str) -> bool:
        self.deletes.append(path)
        return True


def pinned_from(tmp_path: Path) -> set[str]:
    params_dir = tmp_path / "params"
    params_dir.mkdir()
    params = {"id": "llama.cpp", "engine": "llama.cpp", "pinned": "aabbccddeeff00", "variants": {"cpu": {"backend": "llama-server",
            "base": "ubuntu:24.04", "apt": [], "build_args": {}, "run_args": [], "port": 8080}}}
    (params_dir / "llama.cpp.json").write_text(json.dumps(params))
    return rtp.pinned_tags(params_dir)


def test_pinned_tag_is_kept_regardless_of_age(tmp_path):
    pinned = pinned_from(tmp_path)
    versions = [version("old", "2025-01-01T00:00:00Z", sorted(pinned)),
                version("new", "2026-12-01T00:00:00Z", ["other"])]
    cls = rtp.classify(versions, pinned, 1)
    by_id = {v["id"]: kept for v, kept in cls}
    assert by_id["old"] is True and by_id["new"] is True


def test_latest_alias_is_kept():
    versions = [version(f"v{i}", f"2026-11-{20+i:02d}T00:00:00Z", ["latest"]) for i in range(3)]
    cls = rtp.classify(versions, set(), 1)
    assert all(kept for _, kept in cls)


def test_superseded_digest_tags_are_pruned():
    versions = [version(f"v{i}", f"2026-10-{i:02d}T00:00:00Z", [f"pin{i}-hash-cpu"]) for i in range(10)]
    cls = rtp.classify(versions, set(), 5)
    kept = [v["id"] for v, k in cls if k]
    pruned = [v["id"] for v, k in cls if not k]
    assert kept == ["v9", "v8", "v7", "v6", "v5"]
    assert pruned == ["v4", "v3", "v2", "v1", "v0"]


def test_dry_run_deletes_nothing(tmp_path):
    gh = FakeGh(["llgenie/llama-cpp"], {"llgenie/llama-cpp": [
        version("a", "2026-12-01T00:00:00Z", ["pin-a-cpu"]),
        version("b", "2026-01-01T00:00:00Z", ["pin-b-cpu"])]})
    rc = rtp.main(["--repo", "asimov-agent/llgenie"], gh_json_fn=gh.json, gh_delete_fn=gh.delete)
    assert rc == 0
    assert gh.deletes == []


def test_gc_deletes_only_pruned_versions(tmp_path):
    gh = FakeGh(["llgenie/llama-cpp"], {"llgenie/llama-cpp": [
        version("a", "2026-12-01T00:00:00Z", ["pin-a-cpu"]),
        version("b", "2026-01-01T00:00:00Z", ["pin-b-cpu"])]})
    rc = rtp.main(["--repo", "asimov-agent/llgenie", "--gc", "--tool-keep", "1"],
                  gh_json_fn=gh.json, gh_delete_fn=gh.delete)
    assert rc == 0
    assert len(gh.deletes) == 1
    assert gh.deletes[0].endswith("/versions/b")


def test_unreadable_package_list_is_red():
    gh = FakeGh([], {})
    assert rtp.main(["--repo", "asimov-agent/llgenie"], gh_json_fn=gh.json, gh_delete_fn=gh.delete) == 2


def test_delete_failure_is_red(tmp_path):
    gh = FakeGh(["llgenie/llama-cpp"], {"llgenie/llama-cpp": [
        version("a", "2026-12-01T00:00:00Z", ["x"]),
        version("b", "2026-01-01T00:00:00Z", ["y"])]})
    rc = rtp.main(["--repo", "asimov-agent/llgenie", "--gc", "--tool-keep", "1"],
                  gh_json_fn=gh.json, gh_delete_fn=lambda path: False)
    assert rc == 2

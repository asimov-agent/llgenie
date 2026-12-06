"""The registry GC prunes only tags the committed fleet can no longer name (issue #4984).

A bump moves a published tag (`<pin8>-<hash8>-<variant>`) and nothing retires the one it
replaced: measured 2026-12-05, `llgenie/strata` carries 32 GHCR versions while the committed
matrix names two. The supersession rule is a pure function over the registry's version list,
so it is testable without touching GHCR; the delete itself is an explicit human action
(`make registry-tag-gc GC=1`), never a CI step.
"""
from __future__ import annotations

import contextlib
import io

from scripts import engine_image, engine_skills, registry_tag_gc as gc


def _version(tags: list[str], vid: int = 1) -> dict:
    return {"id": vid, "metadata": {"container": {"tags": tags}}}


def test_a_tag_outside_the_committed_matrix_is_superseded():
    # Given a package whose live tag is 779b413a-ea6d84be-cuda, already published
    allowed = {"779b413a-ea6d84be-cuda", "779b413a-ea6d84be-cuda-buildcache"}
    live = _version(["779b413a-ea6d84be-cuda"], 1)
    # When the registry also lists a version tagged only with the previous content hash
    stale = _version(["779b413a-19bb47da-cuda"], 2)
    # Then that version is a pruning candidate
    assert gc.candidates([live, stale], allowed, "llgenie/llama-cpp") == [stale]


def test_a_dead_tag_is_kept_while_its_replacement_has_not_been_built(monkeypatch):
    # Given a branch whose params moved to 7f6ead10-74ac2c01-cuda, and nothing published for it
    allowed = {"7f6ead10-74ac2c01-cuda", "7f6ead10-74ac2c01-cuda-buildcache"}
    previous = _version(["779b413a-19bb47da-cuda"], 3)
    # When the candidate rule runs against the registry as it stands
    # Then the only cuda image in the cell is kept: pruning it would empty the cell
    assert gc.candidates([previous], allowed, "llgenie/llama-cpp") == []
    monkeypatch.setattr(gc, "packages", lambda user: ["llgenie/llama-cpp"])
    monkeypatch.setattr(gc, "versions", lambda user, package: [previous])
    monkeypatch.setattr(gc, "committed_tags", lambda: {"llgenie/llama-cpp": allowed})
    buf = io.StringIO()
    # When the report runs with the delete flag against that package
    with contextlib.redirect_stdout(buf):
        gc.report(["asimov-agent"], delete=True, only={"llgenie/llama-cpp"})
    # Then nothing is deleted and the deferral is named
    assert "removed:" not in buf.getvalue()
    assert "are KEPT" in buf.getvalue()
    assert "not published yet" in buf.getvalue()


def test_the_current_tag_of_a_cell_is_never_a_candidate():
    # Given every tag the committed params derive
    keep = gc.committed_tags()
    assert keep, "the keep set is empty — the params directory is unreadable"
    # When each is tested against its own package's keep set
    for package, tags in keep.items():
        for tag in tags:
            # Then none of them is superseded
            assert not gc.candidates([_version([tag])], tags), f"{package}:{tag} would be deleted"


def test_the_keep_set_covers_every_cell_the_matrix_builds():
    # Given the build matrix the fleet publishes
    # When the keep set is built from the committed manifests
    keep = gc.committed_tags()
    # Then every cell's tag is in it, so a bump never prunes a live image
    for cell in engine_image.matrix():
        params = engine_image.load_params(cell["engine"])
        package, tag = engine_skills.image_spec(params, cell["variant"])["tag"].split(":", 1)
        assert package in keep and tag in keep[package], f"{package}:{tag} is not in the keep set"


def test_the_latest_alias_is_never_a_candidate():
    # Given a version tagged only `:latest`, an alias several lanes pull
    keep = gc.committed_tags()["llgenie/llama-cpp"]
    # When it is tested against the package's keep set
    # Then it is kept
    assert not gc.candidates([_version(["latest"])], keep)


def test_the_scanned_agent_image_is_in_the_keep_set():
    # Given the agent image the security lane scans by ref
    keep = gc.committed_tags()
    # When the keep set is built
    # Then its package and its `latest` alias are named, so the GC will not prune it
    assert "llgenie/agent" in keep
    assert "latest" in keep["llgenie/agent"]


def test_a_package_no_manifest_names_is_refused(monkeypatch):
    # Given a package the repository never references, and a registry that has versions of it
    monkeypatch.setattr(gc, "packages", lambda user: ["llgenie/ghost-package"])
    monkeypatch.setattr(gc, "versions", lambda user, package: [_version(["anything:old"], 7)])
    buf = io.StringIO()
    # When the report runs against it with the delete flag
    with contextlib.redirect_stdout(buf):
        gc.report(["andyholst"], delete=True)
    # Then no version is deleted and the refusal is printed
    assert "refusing to touch it" in buf.getvalue()
    assert "removed:" not in buf.getvalue()


def test_the_sweep_names_the_namespace_the_fleet_publishes_into(monkeypatch):
    # Given a token whose login is the fork while the fleet publishes under the upstream owner
    monkeypatch.setattr(gc, "gh", lambda args: "andyholst\n")
    # When the namespaces to sweep are resolved
    # Then the namespace the manifests name comes first, the token's own second, no duplicates
    assert gc.owners() == ["asimov-agent"]
    # When the operator asks for every namespace a lane could have published into
    # Then the token's own namespace joins the manifest namespace, still deduped
    assert gc.owners(include_fork=True) == ["asimov-agent", "andyholst"]


def test_a_deletion_addresses_the_namespace_it_came_from(monkeypatch):
    # Given a live committed tag that IS published, and a registry version tagged with an older
    # content hash of the same cell
    package = next(p for p in gc.committed_tags() if p.startswith("llgenie/"))
    live = next(t for t in sorted(gc.committed_tags()[package]) if t != "latest")
    calls: list[list[str]] = []
    monkeypatch.setattr(gc, "packages", lambda user: [package])
    monkeypatch.setattr(gc, "versions", lambda user, pkg: [_version([live], 1),
                                                          _version([live + "-old"], 42)])
    monkeypatch.setattr(gc, "gh", lambda args: calls.append(list(args)) or "")
    buf = io.StringIO()
    # When the sweep deletes in the upstream namespace
    with contextlib.redirect_stdout(buf):
        gc.report(["asimov-agent"], delete=True)
    # Then the DELETE call is scoped to that namespace and its version id
    assert any(a[0] == "--method" and a[1] == "DELETE"
               and a[2] == f"users/asimov-agent/packages/container/{package.replace('/', '%2F')}/versions/42"
               for a in calls), calls
    assert f"removed:    asimov-agent/{package}" in buf.getvalue()


def test_the_buildcache_tag_of_a_live_cell_is_not_pruned_on_its_own():
    # Given a cell whose live tag and its -buildcache tag are both published
    allowed = {"779b413a-ea6d84be-cuda", "779b413a-ea6d84be-cuda-buildcache"}
    versions = [_version(["779b413a-ea6d84be-cuda"], 1),
                _version(["779b413a-ea6d84be-cuda-buildcache"], 2)]
    # When an old cell's tags (tag and cache) are tested
    # Then both are candidates only because the cell itself has a published replacement
    old = _version(["779b413a-19bb47da-cuda", "779b413a-19bb47da-cuda-buildcache"], 3)
    assert gc.candidates(versions + [old], allowed, "llgenie/llama-cpp") == [old]
    # And when the replacement is missing, neither old tag is pruned
    assert gc.candidates([_version(["779b413a-19bb47da-cuda"]), old], allowed,
                         "llgenie/llama-cpp") == []

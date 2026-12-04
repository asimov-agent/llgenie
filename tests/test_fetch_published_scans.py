"""The published-report fetch (issue #3157): every publish-time scan must reach the verdict.

NO-SKIP POLICY: a missing prerequisite is a LOUD FAILURE, never a skip. The fetch is proven on a
fake `gh` — no network, no CI: the shape of the walk (which runs it reads, where each artifact
lands, what it calls a failure) is the behaviour under test, and the fold it ends with is the real
`security_scan.collect_published_reports`.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import fetch_published_scans as fps
from scripts import security_scan as ss

PREFIX = ss.PUBLISHED_ARTIFACT_PREFIX
REF = "ghcr.io/asimov-agent/llgenie/llama.cpp@sha256:" + "a" * 64


class FakeGh:
    """A gh that answers for a known set of runs and artifacts, and records what it was asked."""

    def __init__(self, runs: list[str], artifacts: dict[str, list[str]],
                 fail: set[str] | None = None):
        self.runs = runs
        self.artifacts = artifacts
        self.fail = set(fail or ())
        self.read_runs: list[str] = []
        self.downloads: list[str] = []

    def gh_json(self, path: str, jq: str) -> list[str]:
        if "/runs?status=success" in path:
            return self.runs
        run = path.split("/runs/")[1].split("/")[0]
        self.read_runs.append(run)
        return self.artifacts.get(run, [])

    def download_artifact(self, repo: str, run_id: str, name: str, dest: Path) -> bool:
        self.downloads.append(f"{run_id}:{name}")
        if name in self.fail:
            return False
        dest.mkdir(parents=True, exist_ok=True)
        engine, variant = name[len(PREFIX):].rsplit("-", 1)
        (dest / f"{name}.meta.json").write_text(
            json.dumps({"engine": engine, "variant": variant, "ref": REF}), encoding="utf-8")
        # two artifacts of one run can carry the SAME filename: that is the collision under test
        (dest / "image-ollama-8ae8acb8-vulkan.cdx.json").write_text("{}\n", encoding="utf-8")
        return True


def _wire(monkeypatch, fake: FakeGh, cells: set[tuple[str, str]]) -> None:
    monkeypatch.setattr(fps, "gh_json", fake.gh_json)
    monkeypatch.setattr(fps, "download_artifact", fake.download_artifact)
    monkeypatch.setattr(ss, "published_cells", lambda: cells)


def test_each_artifact_of_a_run_lands_in_its_own_directory(tmp_path, monkeypatch, capsys):
    """`gh run download` unpacks every artifact of a run into one folder, so two artifacts carrying
    the same filename collide and the fetch called a download failure a missing artifact (issue
    #5064, run 47028079534). One artifact per directory is the guard.
    """
    fake = FakeGh(["100"], {"100": [f"{PREFIX}ollama-cpu", f"{PREFIX}ollama-vulkan"]})
    _wire(monkeypatch, fake, {("ollama", "cpu"), ("ollama", "vulkan")})

    fetched = fps.fetch("owner/repo", ["100"], tmp_path)

    assert fetched == 2
    assert (tmp_path / f"{PREFIX}ollama-cpu" / f"{PREFIX}ollama-cpu.meta.json").is_file()
    assert (tmp_path / f"{PREFIX}ollama-vulkan" / f"{PREFIX}ollama-vulkan.meta.json").is_file()
    assert fake.downloads == ["100:%sollama-cpu" % PREFIX, "100:%sollama-vulkan" % PREFIX]


def test_a_failed_download_is_named_as_a_download_failure(tmp_path, monkeypatch, capsys):
    fake = FakeGh(["100"], {"100": [f"{PREFIX}sglang-cuda"]}, fail={f"{PREFIX}sglang-cuda"})
    _wire(monkeypatch, fake, {("sglang", "cuda")})

    fetched = fps.fetch("owner/repo", ["100"], tmp_path)

    cap = capsys.readouterr()
    out = cap.out + cap.err  # the FAILED line goes to stderr
    assert fetched == 0
    assert "FAILED" in out and "issue #5064" in out
    assert "no published-scan-* artifact" not in out  # a download failure is not a missing scan


def test_a_run_with_no_artifact_is_a_note_not_an_error(tmp_path, monkeypatch, capsys):
    fake = FakeGh(["101", "100"], {"101": [], "100": [f"{PREFIX}llama.cpp-cuda"]})
    _wire(monkeypatch, fake, {("llama.cpp", "cuda")})

    fetched = fps.fetch("owner/repo", ["101", "100"], tmp_path)

    assert fetched == 1
    assert "uploaded no" in capsys.readouterr().out


def test_the_walk_stops_once_every_published_cell_has_a_report(tmp_path, monkeypatch, capsys):
    """Coverage is the stop condition (issue #5064): the walk does not read a fixed window of runs,
    so a cell whose last publish is old is still folded in and the API storm is bounded.
    """
    fake = FakeGh(["100", "101", "102"],
                 {"100": [f"{PREFIX}llama.cpp-cuda"], "101": [f"{PREFIX}vllm-cpu"],
                  "102": [f"{PREFIX}vllm-cpu"]})
    _wire(monkeypatch, fake, {("llama.cpp", "cuda"), ("vllm", "cpu")})

    fps.fetch("owner/repo", fake.runs, tmp_path)

    out = capsys.readouterr().out
    assert "coverage complete after 2 run(s)" in out
    assert fake.read_runs == ["100", "101"]  # run 102 is never read


def test_a_missing_cell_is_named_when_the_walk_ends(tmp_path, monkeypatch, capsys):
    fake = FakeGh(["100"], {"100": [f"{PREFIX}llama.cpp-cuda"]})
    _wire(monkeypatch, fake, {("llama.cpp", "cuda"), ("sglang", "rocm")})

    fps.fetch("owner/repo", ["100"], tmp_path)

    out = capsys.readouterr().out
    assert "MISSING: sglang/rocm" in out


def test_folded_cells_reads_the_meta_of_a_nested_artifact(tmp_path):
    meta = tmp_path / f"{PREFIX}ollama-cpu" / f"{PREFIX}ollama-cpu.meta.json"
    meta.parent.mkdir(parents=True)
    meta.write_text(json.dumps({"engine": "ollama", "variant": "cpu", "ref": REF}), encoding="utf-8")
    assert fps.folded_cells(tmp_path) == {("ollama", "cpu")}

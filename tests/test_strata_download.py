"""Strata gets exactly the GGUF files its own setup.py names (OpenSpec
fix-engine-model-download-map).

`llgenie` -> Qwen3.8-Flash-Next 125B -> Strata used to download Unsloth's UD-IQ1_M
(3 shards, 75 GB), a file Strata's setup refuses. These tests pin the fix against
Strata's REAL setup.py at the engine's pinned commit (fetched once per session),
the live Hugging Face Hub at Strata's pinned revisions, the real hf downloader
(scripts/hf_download.py -> `hf download --revision`) and the interactive llgenie in
a pseudo-terminal. No mocks.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
from scripts import hf_auth
from scripts import model_engine_pick as mp
from scripts import strata_models as sm
from ptydrive import Pty  # noqa: E402

SERVE = REPO / "scripts" / "llgenie_serve.py"
PARAMS = REPO / "containers" / "engines" / "params" / "strata.json"
HUB_CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
GIB = 2**30
ISTA = "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF"
# what setup.py --yes installs, by RAM (setup.py main(), step 2): IQ3_XXS from 60 GB
EXPECTED = {
    8: ("qwen", "Q2_0"), 32: ("qwen", "Q2_0"), 48: ("qwen", "Q2_0"), 59: ("qwen", "Q2_0"),
    60: ("qwen", "IQ3_XXS"), 64: ("qwen", "IQ3_XXS"), 128: ("qwen", "IQ3_XXS"),
}


@pytest.fixture(scope="session")
def strata_src(tmp_path_factory) -> Path:
    """Strata's source at the skill's pinned commit (the commit the image builds)."""
    return sm.checkout(tmp_path_factory.mktemp("strata") / "src")


@pytest.fixture(scope="session")
def setup_py(strata_src):
    """Strata's own setup.py, imported (its main() only runs as __main__)."""
    return sm.load_setup(strata_src)


def _model() -> dict:
    return next(m for m in mp.load_registry()["models"] if m["id"] == "qwen3.8-flash-next-125b")


def _env(tmp_path: Path, ram_gb: int, **extra) -> dict:
    env = {**os.environ, "LLAMA_MODELS_ROOT": str(tmp_path), "LLAMA_BACKEND": "cuda",
           "LLAMA_RAM_BYTES": str(16 * GIB), "LLGENIE_SYSTEM_RAM_BYTES": str(ram_gb * GIB),
           "HOME": str(tmp_path / "home"), "XDG_CACHE_HOME": str(HUB_CACHE), **extra}
    env.pop("LLGENIE_REGISTRY_SRC", None)
    return env


def _shard_set(root: Path, family: str, size: str, only: int | None = None) -> list[Path]:
    """Placeholder files named like a downloaded Strata choice (repo dir/subdir/name)."""
    fam = mp.strata_map()["families"][family]
    out = []
    for i, f in enumerate(mp.strata_files(family, size), 1):
        if only is not None and i != only:
            continue
        p = root / fam["repo"].replace("/", "__") / f
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"GGUF")
        out.append(p)
    return out


# ---------------------------------------------------------------------------
# the vendored map IS Strata's setup.py
# ---------------------------------------------------------------------------
def test_vendored_map_matches_strata_setup_py_at_the_pinned_commit(strata_src, tmp_path):
    # Given Strata at the pinned commit, When the map is checked, Then it is identical
    assert sm.main(["check", "--src", str(strata_src)]) == 0
    # and a drifted copy is caught
    bad = json.loads(sm.OUT.read_text())
    bad["models"]["IQ3_XXS"]["ram_gb"] = 1
    (tmp_path / "m.json").write_text(json.dumps(bad, indent=2) + "\n")
    assert sm.main(["check", "--src", str(strata_src), "--out", str(tmp_path / "m.json")]) == 1


def test_map_pinned_commit_is_the_image_commit():
    params = json.loads(PARAMS.read_text())
    s = mp.strata_map()
    assert s["pinned"] == params["pinned"] and s["ref"] == params["ref"]


def test_map_tables_equal_setup_py_tables(setup_py):
    s = mp.strata_map()
    assert list(s["families"]) == list(setup_py.FAMILIES)          # setup's order: its default first
    assert list(s["models"]) == list(setup_py.MODELS)
    assert s["hf_revisions"] == setup_py.HF_REVISIONS
    for fam, d in s["families"].items():
        src = setup_py.FAMILIES[fam]
        # A family the pin declares without `hf` (Strata's `nvfp4`, v0.2.11+) has no URL to build:
        # the map says so instead, and this test must read that shape rather than crash on `repo`.
        if "hf" not in src:
            assert d.get("hub") is False and "repo" not in d, fam
        else:
            assert "hub" not in d and setup_py.hf(d["repo"]) + d["subdir"] == src["hf"], fam


def test_the_not_hub_set_is_whatever_the_pinned_setup_py_declares(setup_py):
    """Derived from the pin, so the next bump that adds a Hub-less family is not a red test."""
    # Given the pin's own FAMILIES table and the map generated from it
    s = mp.strata_map()

    # When  each side's not-Hub set is read
    want = {name for name, fam in setup_py.FAMILIES.items() if not fam.get("hf")}
    have = {name for name, d in s["families"].items() if d.get("hub") is False}

    # Then  they are the same set — whichever families the pin happens to declare that way
    assert have == want
    assert sm.family_shape_problems(s["families"]) == []


# ---------------------------------------------------------------------------
# model name -> Strata's choice -> exact files
# ---------------------------------------------------------------------------
def test_the_registry_model_is_the_one_strata_serves():
    """Strata serves ONE family's checkpoints: every store row of that base model, and no other.

    The vendored store now carries per-box rows of the same base model (`Qwen3.8-Flash-Next` on a
    Strix Halo, an iPad eGPU, an MTPLX Mac), so "exactly one row" is a store-shape pin rather than
    the rule — the rule is that what Strata serves is that base model and nothing else (#750).
    """
    # Given the family repo Strata's setup.py installs from
    base = next(iter(mp.strata_map()["families"].values()))["repo"].rsplit("/", 1)[-1].lower()

    # When every vendored row is asked whether Strata serves it
    served = [m for m in mp.load_registry()["models"] if mp.strata_serves(m)]

    # Then the fixture model is one, every served row names that base model, and another
    # model never is
    assert mp.strata_serves(_model())
    assert served, "no store row is the model Strata serves"
    # Each row's OWN base name (the part after the owner) sits inside the family repo's name:
    # `org/Qwen3.8-Flash-Next` -> "qwen3.8-flash-next" in "qwen3.8-flash-next-gsq-rco-gguf".
    assert all(
        str(m.get("hf") or "").rsplit("/", 1)[-1].lower() in base for m in served
    ), [m.get("hf") for m in served]
    assert not mp.strata_serves({"id": "not-it", "hf": "org/definitely-not-the-family"})


@pytest.mark.parametrize("ram,want", sorted(EXPECTED.items()))
def test_choice_is_setup_py_default_for_the_ram(ram, want):
    assert mp.strata_choice(ram) == want


def test_every_choice_file_name_is_what_setup_py_builds_and_maps_back(setup_py):
    """For every (family, size) setup.py offers: our shard names == setup.model_file(),
    our count == setup.model_shards(), and setup.gguf_choice(first shard) names the same
    choice: the --family/--model llgenie passes the engine.

    A family the pinned setup.py declares WITHOUT an `hf` is vendor-hosted (`hub: false`, no repo):
    it has no Hub path to build, so the contract is the opposite — `strata_files` must REFUSE it
    by name rather than hand back a URL built from None (issue #643; `nvfp4` at v0.2.11)."""
    for fam, d in setup_py.FAMILIES.items():
        for size, md in setup_py.MODELS.items():
            if fam not in md.get("families", ("qwen", "swift")):
                continue
            if "hf" not in d:  # not Hub-downloadable at this pin: refusal is the contract
                with pytest.raises(ValueError, match="not Hub-downloadable"):
                    mp.strata_files(fam, size)
                assert fam not in {f for f, _m in mp.strata_first_shards().values()}
                continue
            files = mp.strata_files(fam, size)
            assert [Path(f).name for f in files] == [setup_py.model_file(d, size, i)
                                                     for i in range(1, setup_py.model_shards(d, size) + 1)]
            assert setup_py.gguf_choice(Path(files[0]).name) == (fam, size)
            assert Path(files[0]).name in mp.strata_first_shards()


def test_downloaded_folder_is_accepted_by_setup_py_gguf_dir(setup_py, tmp_path):
    """setup.py --gguf-dir <folder> --family F --model M on the folder llgenie downloads
    into finds exactly the planned shards and reports no problem."""
    for ram in (48, 64):
        family, size = mp.strata_choice(ram)
        shards = _shard_set(tmp_path / str(ram), family, size)
        folder = shards[0].parent
        fam = setup_py.FAMILIES[family]
        got = setup_py.gguf_dir_shards(folder, fam, size)
        assert got == shards
        assert setup_py.gguf_dir_problem(folder, got[0], fam, size) is None


def test_the_old_unsloth_ud_iq1_m_is_a_strata_model_at_this_pin_and_never_planned(setup_py):
    # The #643 refusal died with the pin: at v0.2.15 setup.py's MODELS carries UD-IQ1_M,
    # so the shard maps like any other model file. It is still never PLANNED — it is not
    # the size this host's choice picks at any RAM in the table.
    old = "Qwen3.8-Flash-Next-UD-IQ1_M-00001-of-00003.gguf"
    assert setup_py.gguf_unsupported(old) is None and setup_py.gguf_choice(old) == ("unsloth", "UD-IQ1_M")
    for ram in EXPECTED:
        plan = mp.plan_download(_model(), 16, ram, "gguf", "cuda", engine="strata")
        assert "UD-IQ1_M" not in json.dumps(plan)
        assert setup_py.gguf_choice(Path(plan["path"]).name) == mp.strata_choice(ram)


@pytest.mark.parametrize("ram", [48, 64])
def test_plan_is_every_shard_from_strata_repo_at_its_pinned_revision_live_hub(ram):
    family, size = mp.strata_choice(ram)
    plan = mp.plan_download(_model(), 16, ram, "gguf", "cuda", engine="strata")
    fam = mp.strata_map()["families"][family]
    assert plan["repo"] == fam["repo"] == ISTA
    assert plan["revision"] == fam["revision"] == mp.strata_map()["hf_revisions"][ISTA]
    assert plan["files"] == mp.strata_files(family, size) and len(plan["files"]) == 2
    assert plan["path"] == plan["files"][0] and plan["strata"] == {"family": family, "model": size}
    tree = {f["path"]: int(f["size"]) for f in mp._tree(ISTA, plan["revision"]) if f.get("type") == "file"}
    assert plan["size"] == sum(tree[f] for f in plan["files"])
    # the published size setup.py states (download_gb, decimal GB) within 3%
    assert abs(plan["size"] / 1e9 - mp.strata_map()["models"][size]["download_gb"]) < 0.03 * plan["size"] / 1e9


def test_strata_plan_ignores_other_engines_and_formats():
    m = _model()
    assert mp.plan_download(m, 16, 64, "mlx-safetensors", "cuda", engine="strata") is None
    other = next(x for x in mp.load_registry()["models"] if x["id"] == "qwen3-8b")
    assert mp.plan_download(other, 16, 64, "gguf", "cuda", engine="strata") is None
    # llama.cpp for the same model keeps its own (generic) plan, never Strata's
    generic = mp.plan_download(m, 16, 64, "gguf", "cuda", engine="llama.cpp")
    assert generic and generic["repo"] != ISTA and "revision" not in generic


# ---------------------------------------------------------------------------
# offer(): Strata's plan + local copy, separate from the format's generic plan
# ---------------------------------------------------------------------------
def test_offer_gives_strata_its_own_plan_and_llama_cpp_its_own(tmp_path):
    rows = {r["model"]["id"]: r for r in mp.offer(mp.load_registry(), "cuda", 16, root=tmp_path, ram_gb=64)}
    row = rows["qwen3.8-flash-next-125b"]
    # Select the engines by id, never by index: the engine ORDER is vendored upstream
    # data (rank_engines sorts same-backend engines by measured t/s) and legitimately
    # changes between syncs. A new upstream measurement on CUDA-class hardware (e.g.
    # TensorFold on a DGX Spark, 67 t/s) can slot above llama.cpp (33.7 t/s) for this
    # model, so [0]/[1] is not the contract — the engine ids are.
    by_id = {e["id"]: e for e in row["engines"]}
    strata, llama = by_id["strata"], by_id["llama.cpp"]
    assert mp.engine_plan(row, strata)["path"] == "IQ3_XXS/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.gguf"
    assert mp.engine_plan(row, llama)["repo"] == "unsloth/Qwen3.8-Flash-Next-GGUF"
    assert mp.engine_local(row, strata) is None


def test_complete_local_set_is_reused_partial_and_unsupported_are_not(tmp_path):
    # a partial set (shard 1 only) and a quant the pinned setup.py's MODELS does not carry
    # (IQ1_S): neither is a Strata model file at this pin
    _shard_set(tmp_path, "qwen", "IQ3_XXS", only=1)
    u = tmp_path / "unsloth__Qwen3.8-Flash-Next-GGUF" / "IQ1_S"
    u.mkdir(parents=True)
    for i in (1, 2, 3):
        (u / f"Qwen3.8-Flash-Next-IQ1_S-0000{i}-of-00003.gguf").write_bytes(b"GGUF")
    assert mp.strata_local(tmp_path, 64) is None
    # a complete Q2_0 set is reused even on a 64 GB host (no 71 GB download for IQ3_XXS) ...
    q2 = _shard_set(tmp_path, "qwen", "Q2_0")
    assert mp.strata_local(tmp_path, 64) == q2[0]
    # ... and this host's own choice wins once it is complete too
    full = _shard_set(tmp_path, "qwen", "IQ3_XXS")
    assert mp.strata_local(tmp_path, 64) == full[0]
    assert mp.strata_local(tmp_path, 48) == q2[0]
    row = next(r for r in mp.offer(mp.load_registry(), "cuda", 16, root=tmp_path, ram_gb=64)
               if r["model"]["id"] == "qwen3.8-flash-next-125b")
    assert mp.engine_local(row, row["engines"][0]) == full[0] and mp.engine_plan(row, row["engines"][0]) is None


def test_a_complete_unsloth_ud_iq1_m_set_is_reused_at_this_pin(tmp_path):
    # v0.2.15 lifted the #643 refusal: setup.py's MODELS carries the UD-IQ1_M shards now,
    # so a complete set under the model root is reused like any other choice's set.
    u = _shard_set(tmp_path, "unsloth", "UD-IQ1_M")
    assert mp.strata_local(tmp_path, 64) == u[0]


# ---------------------------------------------------------------------------
# the download: real hf downloader at the pinned revision, every shard
# ---------------------------------------------------------------------------
def test_download_fetches_the_first_bytes_of_every_shard_at_the_pinned_revision(tmp_path, monkeypatch):
    monkeypatch.setenv("LLGENIE_DOWNLOAD_MAX_BYTES", "4096")
    plan = mp.plan_download(_model(), 16, 64, "gguf", "cuda", engine="strata")
    out = mp.download(_model(), 16, tmp_path, engine="strata", plan=plan)
    assert out == tmp_path / ISTA.replace("/", "__") / plan["path"]
    for f in plan["files"]:
        p = tmp_path / ISTA.replace("/", "__") / f
        assert p.stat().st_size == 4096 and p.read_bytes()[:4] == b"GGUF", f


def test_hf_downloader_uses_the_pinned_revision_for_real(tmp_path):
    """scripts/hf_download.py with HF_REVISION runs `hf download --revision <sha>` and
    places the file: a small file of Strata's repo at Strata's pinned revision."""
    rev = mp.strata_map()["hf_revisions"][ISTA]
    name = "tensor-allocation/Qwen3.8-Flash-Next-GSQ-RCO-IQ3_XXS-00001-of-00002.rco-allocation.txt"
    size = next(int(f["size"]) for f in mp._tree(ISTA, rev) if f["path"] == name)
    env = {**os.environ, "HF_REVISION": rev, "HF_STALL_SECONDS": "120"}
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "hf_download.py"), ISTA, name, str(tmp_path),
                        "strata-rev", "0", str(size)], env=env, capture_output=True, text=True,
                        timeout=hf_auth.TOP_TIER_DRY_RUN_TIMEOUT)
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]
    assert (tmp_path / name).stat().st_size == size
    log = (tmp_path / "strata-rev.progress.log").read_text()
    assert f"@ {rev}" in log


def test_download_passes_the_revision_to_the_hf_downloader(tmp_path):
    """mp.download() of a Strata plan hands HF_REVISION to scripts/hf_download.py: a
    tiny plan of one small file of Strata's repo, downloaded in full."""
    rev = mp.strata_map()["hf_revisions"][ISTA]
    name = "tensor-allocation/Qwen3.8-Flash-Next-GSQ-RCO-Q2_0-00001-of-00002.rco-allocation.txt"
    plan = {"repo": ISTA, "revision": rev, "path": name, "files": [name], "size": 0}
    out = mp.download(_model(), 16, tmp_path, engine="strata", plan=plan)
    assert out.is_file() and out.stat().st_size > 0
    assert f"@ {rev}" in (out.parent.parent / "qwen3.8-flash-next-125b.progress.log").read_text()


# ---------------------------------------------------------------------------
# the engine start: setup.py gets the choice the files are
# ---------------------------------------------------------------------------
def _pre_launch_args(strata_src: Path, model: Path) -> subprocess.CompletedProcess:
    """The image's pre_launch with Strata's real setup.py, the final setup run replaced
    by an echo of its arguments (the engine itself needs the image and a GPU)."""
    p = json.loads(PARAMS.read_text())["variants"]["cuda"]["pre_launch"]
    p = p.replace("/opt/llgenie/engines/strata/src", str(strata_src)).replace("{model}", str(model))
    p = p.replace("{port}", "11434").replace("{host}", "0.0.0.0")
    p = p.replace("py/bin/python setup.py", "echo ARGS").replace("py/bin/python", sys.executable)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", p], capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("ram", [48, 64])
def test_pre_launch_names_the_downloaded_choice(strata_src, tmp_path, ram):
    family, size = mp.strata_choice(ram)
    first = _shard_set(tmp_path, family, size)[0]
    r = _pre_launch_args(strata_src, first)
    assert r.returncode == 0, r.stderr
    args = r.stdout.split("ARGS", 1)[1].split()
    assert args[args.index("--gguf-dir") + 1] == str(first.parent)
    assert args[args.index("--family") + 1] == family and args[args.index("--model") + 1] == size
    assert "--yes" in args and "--no-start" in args


def test_pre_launch_refuses_a_file_strata_cannot_run(strata_src, tmp_path):
    bad = tmp_path / "Qwen3.8-Flash-Next-IQ1_S-00001-of-00003.gguf"
    bad.write_bytes(b"GGUF")
    r = _pre_launch_args(strata_src, bad)
    assert r.returncode != 0 and "ARGS" not in r.stdout
    assert "is not a Strata model file" in r.stderr


# ---------------------------------------------------------------------------
# the interactive llgenie: pick 1 (the 125B) -> 1 (Strata)
# ---------------------------------------------------------------------------
def _interactive(tmp_path: Path, ram: int, engine: str = "1") -> str:
    # drive the pick to the model Strata serves (Qwen3.8-Flash-Next), wherever it
    # sits in the current README order, so the test follows the vendored registry
    rows = mp.offer(mp.load_registry(), "cuda", 15.9921875, root=tmp_path, ram_gb=ram)
    target = next(r for r in rows if r["model"]["id"] == "qwen3.8-flash-next-125b")
    model_no = rows.index(target) + 1
    p = Pty([sys.executable, str(SERVE), "--dry"], _env(tmp_path, ram), cwd=str(REPO))
    try:
        p.expect(r"Pick model \[1\]: ", 300)
        p.send(str(model_no))
        p.expect(r"Engines for Qwen3.8-Flash-Next 125B", 120)
        p.expect(r"Pick inference server \[1\]: ", 120)
        p.send(engine)
        assert p.wait(300) == 0, p.out
    finally:
        p.close()
    return p.out


@pytest.mark.parametrize("ram", [48, 64])
def test_interactive_pick_strata_downloads_strata_files_and_starts_strata_on_them(tmp_path, ram):
    family, size = mp.strata_choice(ram)
    files = mp.strata_files(family, size)
    out = _interactive(tmp_path, ram)
    assert "Engine : Strata [cuda]" in out
    assert f"would download {ISTA}/{files[0]} (2 files)" in out
    for f in files:
        assert f"(dry)   {ISTA}/{f}" in out
    assert "unsloth" not in out.split("Engines for")[1] and "UD-IQ1_M" not in out
    first = tmp_path / ISTA.replace("/", "__") / files[0]
    assert re.search(r"Command: \S*llgenie-engine-strata " + re.escape(str(first)) + " 11434", out), out


def _engine_no(tmp_path: Path, ram: int, engine_id: str) -> str:
    """The 1-based position of engine_id in the model's engine list, so the
    interactive test follows the vendored registry's ranking instead of hardcoding
    a number. The engine ORDER is upstream data and changes between syncs (a new
    TensorFold measurement on CUDA-class hardware can outrank llama.cpp), so a
    literal "2" that used to be llama.cpp can silently become another engine."""
    rows = mp.offer(mp.load_registry(), "cuda", 15.9921875, root=tmp_path, ram_gb=ram)
    target = next(r for r in rows if r["model"]["id"] == "qwen3.8-flash-next-125b")
    return str([e["id"] for e in target["engines"]].index(engine_id) + 1)


def test_interactive_pick_llama_cpp_for_the_same_model_gets_its_own_files(tmp_path):
    out = _interactive(tmp_path, 64, engine=_engine_no(tmp_path, 64, "llama.cpp"))
    assert "Engine : llama.cpp [cuda]" in out
    assert "would download unsloth/Qwen3.8-Flash-Next-GGUF/" in out and ISTA not in out.split("Engines for")[1]


def test_interactive_reuses_a_complete_local_strata_set(tmp_path):
    first = _shard_set(tmp_path, "qwen", "IQ3_XXS")[0]
    out = _interactive(tmp_path, 64)
    listing = out.split("Pick model")[0]
    assert next(l for l in listing.splitlines() if "Qwen3.8-Flash-Next 125B" in l).endswith("[local]")
    assert "would download" not in out and f"llgenie-engine-strata {first} 11434" in out


# ---------------------------------------------------------------------------
# the engine start: the launch line Strata's own server.py accepts, serving llm-local
# ---------------------------------------------------------------------------
@pytest.fixture(scope="session")
def strata_python(strata_src, tmp_path_factory) -> str:
    """A venv with the server's own pinned packages (jinja2, regex, ...), the way the image
    installs them; cmake/ninja/numpy (engine build only) are left out."""
    venv = tmp_path_factory.mktemp("strata-py") / "py"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True)
    py = str(venv / "bin" / "python")
    # From v0.2.16 the pinned requirements file lives in terminal/, not at the repo root
    # (issue #3543): reading the root path here 404s and the fixture dies before the test runs.
    req_file = strata_src / "terminal" / "requirements.txt"
    if not req_file.exists():
        req_file = strata_src / "requirements.txt"
    req = [l.strip() for l in req_file.read_text().splitlines()
           if l.strip() and not l.startswith("#") and not l.split("==")[0] in ("numpy", "cmake", "ninja")]
    subprocess.run([py, "-m", "pip", "install", "-q", "--disable-pip-version-check", *req], check=True, timeout=600)
    return py


def test_launch_line_is_accepted_by_strata_server_and_serves_llm_local(strata_src, strata_python, tmp_path):
    """The image's launch line, run against Strata's REAL serve/server.py at the pinned
    commit (its mock engine stands in for the GPU engine; argument parsing, the config's
    aliases and the HTTP API are the real ones): server.py must accept every argument
    (it once failed with "unrecognized arguments: --model-alias llm-local"), list
    llm-local in /v1/models and answer a chat sent to model=llm-local."""
    import socket
    import time
    import urllib.request
    # a config like the one setup.py writes (strata-<tag>.json beside setup.py). From v0.2.16
    # setup.py's home() is terminal/, so that is where the launch line looks for it (#3543).
    cfg_dir = strata_src / "terminal" if (strata_src / "terminal").is_dir() else strata_src
    cfg = cfg_dir / "strata-iq3_xxs.json"
    cfg.write_text(json.dumps({"exe": "/bin/true", "args": [], "model_name": "qwen3.8-flash-next"}))
    try:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        p = json.loads(PARAMS.read_text())["variants"]["cuda"]
        launch = p["launch"].replace("/opt/llgenie/engines/strata/src", str(strata_src))
        launch = launch.replace("{port}", str(port)).replace("{host}", "127.0.0.1")
        launch = launch.replace("py/bin/python", strata_python).replace("--engine strata", "--engine mock")
        proc = subprocess.Popen(["bash", "-euo", "pipefail", "-c", launch], stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, text=True, start_new_session=True)
        try:
            models, end = None, time.time() + 60
            while time.time() < end and proc.poll() is None:
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=2) as r:
                        models = json.load(r)
                    break
                except OSError:
                    time.sleep(0.5)
            assert models is not None, (proc.poll(), proc.stdout.read() if proc.poll() is not None else "")
            assert "llm-local" in [m["id"] for m in models["data"]], models
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                         data=json.dumps({"model": "llm-local", "max_tokens": 16, "messages": [
                                             {"role": "user", "content": "hi"}]}).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                reply = json.load(r)
            msg = reply["choices"][0]["message"]
            assert reply["model"] == "llm-local", reply
            assert (msg.get("content") or msg.get("reasoning_content") or "").strip(), reply
        finally:
            os.killpg(proc.pid, 15)
            proc.wait(10)
    finally:
        cfg.unlink(missing_ok=True)

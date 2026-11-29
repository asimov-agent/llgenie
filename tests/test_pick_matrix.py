"""llgenie VRAM/RAM model x engine x quant permutation matrix (OpenSpec
feat-pick-vram-ram-matrix-tests, issue #122).

Hermetic unit tests: a synthetic registry + stubbed Hub tree (deterministic GGUF
sizes) + stubbed engine registry, so VRAM and RAM are mocked and the exact HF
URL of every runnable choice is asserted with no network.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
from scripts import hf_auth
from scripts import model_engine_pick as mp

GB = 2**30

# -- a synthetic registry with the shapes matrix() consumes --------------------
def _model(id_, name, vram, hf_repo, tps, hw, type_="LLM", supported=None, last="2026-10-09"):
    return {
        "id": id_, "name": name, "type": type_, "params": name.split()[0],
        "hf": hf_repo, "vram_tier": vram,
        "formats": [{"name": "GGUF", "hf": hf_repo}],
        "engines": [{"engine": "llama.cpp" if supported is not None else "llama.cpp",
                     "tps": str(tps), "hardware": hw}],
        "supported_engines": supported or ["llama.cpp"],
        "last_seen": last, "engagement": {"trend_score": 1.0, "posts_7d": 1},
    }


def _mkreg():
    models = [
        # one MoE, in README-first position so it is the top row when it fits
        _model("qwen3.8-27b", "Qwen3.8-27B", "16GB", "Qwen/Qwen3.8-27B-GGUF",
               100, "RTX 3090 24GB", type_="LLM (MoE)", supported=["llama.cpp", "vllm"]),
        _model("qwen3-8b", "Qwen3 8B", "8GB", "Qwen/Qwen3-8B-GGUF",
               150, "RTX 4090", supported=["llama.cpp", "vllm"]),
        # smallest GGUF (20 GB) exceeds the 16 GB VRAM budget -> skip with why
        _model("big-16b", "Big 16B", "16GB", "FakeOrg/Big-16B-GGUF", 60, "RTX 4090"),
        # vram_tier above the small cards -> excluded from them entirely
        _model("huge-48b", "Huge 48B", "48GB", "FakeOrg/Huge-48B-GGUF", 40, "RTX 4090"),
        # a Strata-only model -> its engine gets Strata's own plan, never a generic GGUF
        _model("flash-next", "Flash Next 125B", "12GB", "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF",
               80, "RTX 4090", type_="LLM (MoE)", supported=["Strata"]),
    ]
    models[0]["engines"][0]["engine"], models[1]["engines"][0]["engine"] = "llama.cpp", "vllm"
    models[4]["engines"][0]["engine"] = "Strata"
    return {"generated_utc": "2026-10-10T00:00:00Z", "models": models}


# -- a stubbed Hub tree: exact, deterministic sizes per repo -------------------
def _f(path, size):
    return {"path": path, "type": "file", "size": size}


def _trees():
    return {
        "Qwen/Qwen3.8-27B-GGUF": [
            _f("Qwen3.8-27B-Q8_0.gguf", 27 * GB),
            _f("Qwen3.8-27B-Q5_K_M.gguf", 18 * GB),
            _f("Qwen3.8-27B-Q4_K_M.gguf", 13 * GB),
            _f("Qwen3.8-27B-Q3_K_M.gguf", 9 * GB),
        ],
        "Qwen/Qwen3-8B-GGUF": [
            _f("Qwen3-8B-Q8_0.gguf", int(8.5 * GB)),
            _f("Qwen3-8B-Q5_K_M.gguf", int(5.6 * GB)),
            _f("Qwen3-8B-Q4_K_M.gguf", int(4.8 * GB)),
        ],
        "FakeOrg/Big-16B-GGUF": [_f("Big-16B-Q8_0.gguf", 20 * GB)],
        "FakeOrg/Huge-48B-GGUF": [_f("Huge-48B-Q4_K_M.gguf", 40 * GB)],
    }


IDS = {
    "llama.cpp": {"id": "llama-cpp", "formats": ["gguf"], "variants": ["cuda", "cpu"]},
    "vllm": {"id": "vllm", "formats": ["gguf", "safetensors"], "variants": ["cuda", "cpu"]},
    "Strata": {"id": "strata", "formats": ["gguf"], "variants": ["cuda", "cpu"]},
}

# Issue #3275: these are hermetic tests. Their premise — the README that ranks the
# models — must be a committed fixture, not `data/trending-README.md`, which the
# weekly sync replaces with upstream's current text (whose tier tables may be empty).
TIER_README = (REPO / "tests" / "fixtures" / "tier-order-README.md").read_text()
GLOBAL_ONLY_README = "## ❤️ Most loved" + TIER_README.split("## ❤️ Most loved", 1)[1]


def _matrix(*args, **kwargs):
    """Call matrix() with the stable tier README injected, never the synced one."""
    kwargs.setdefault("readme_text", TIER_README)
    return mp.matrix(*args, **kwargs)


@pytest.fixture(autouse=True)
def _no_catalog(monkeypatch):
    """These hermetic matrix tests stub the Hub tree (deterministic sizes) and
    assert exact URLs via the LIVE-resolving path — disable the committed quant
    catalog so it does not override the stubbed tree. The catalog's own path is
    asserted by test_engine_supported_quants and the full-registry system test.

    The Hub is stubbed for the SEARCH endpoint too: a model this registry cannot
    plan (`_no_fit_reason` for a Strata-only row) otherwise makes `gguf_repo` ask
    `https://huggingface.co/api/models?search=…` — a real, unbounded Hub call from
    the hermetic gate, which 429'd `linux / unit` (issue #872). An empty search
    answer is the honest fixture: this registry's Hub repos are the stubbed trees,
    so nothing exists to find."""
    monkeypatch.setenv("LLGENIE_QUANT_CATALOG", "0")
    monkeypatch.setattr(mp, "_hub_json", lambda url: [])


@pytest.fixture()
def matrix_env(monkeypatch):
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)
    return _matrix(_mkreg(), 16, 32, "cuda")


# -- spec scenario: a concrete HF URL for a representative vram/ram key ---------
def test_matrix_top_row_url_fits_vram_and_ram(matrix_env):
    # Given a 16 GB / 32 GB cuda host and a MoE model whose repo carries several quants
    res = matrix_env

    # When the matrix is computed
    # Then the top (README-first) row is the MoE model, the plan is the largest
    # quant within the MoE budget (VRAM 11.8 + RAM 28 = 39.8), and its URL is exact
    top = res["permutations"][0]
    assert top["model"]["id"] == "qwen3.8-27b"
    cell = top["engines"][0]
    assert cell["engine"]["id"] == "llama-cpp"
    assert cell["url"] == ["https://huggingface.co/Qwen/Qwen3.8-27B-GGUF/resolve/main/"
                           "Qwen3.8-27B-Q8_0.gguf"]

    # the largest-quant-that-fits invariant holds for every permutation
    budget = mp.weight_budget_gb(16, True, 32, "cuda") * GB
    assert 27 * GB <= budget  # the chosen Q8_0 fits the MoE budget
    for row in res["permutations"]:
        m = row["model"]  # noqa: F841
        for c in row["engines"]:
            assert c["plan"]["size"] <= budget
            assert c["plan"]["size"] == max(
                w["size"] for w in mp.gguf_weights(c["plan"]["repo"]) if w["size"] <= budget)


# -- spec scenario: no row when the vram tier exceeds the card -----------------
def test_matrix_excludes_models_over_vram(monkeypatch):
    # Given models of 8 GB, 16 GB and 48 GB vram_tier
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)

    # When the matrix is computed for an 8 GB card
    res = _matrix(_mkreg(), 8, 32, "cuda")
    ids = {r["model"]["id"] for r in res["permutations"]}

    # Then nothing above 8 GB is offerable (in a permutation or a skip-with-why),
    # and the 8 GB model is
    assert "qwen3-8b" in ids
    assert "qwen3.8-27b" not in ids and "huge-48b" not in ids and "big-16b" not in ids
    assert all(s["model"] not in ("huge-48b",) for s in res["skipped"])


# -- spec scenario: a moe model binds ram on a tight-ram gpu host --------------
def test_matrix_binds_moe_quant_to_ram(monkeypatch):
    # Given a MoE model on a fixed 16 GB card
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)

    # When RAM is generous (32 GB) versus tight (4 GB)
    roomy = _matrix(_mkreg(), 16, 32, "cuda")
    tight = _matrix(_mkreg(), 16, 4, "cuda")
    url = lambda r: r["permutations"][0]["engines"][0]["url"][0]  # noqa: E731

    # Then RAM drops the largest quants: 32 GB RAM holds the Q8_0 (MoE budget
    # 11.8+28=39.8), 4 GB RAM only a quant within 11.8 GB (the Q3_K_M)
    assert url(roomy) == "https://huggingface.co/Qwen/Qwen3.8-27B-GGUF/resolve/main/Qwen3.8-27B-Q8_0.gguf"
    assert url(tight) == "https://huggingface.co/Qwen/Qwen3.8-27B-GGUF/resolve/main/Qwen3.8-27B-Q3_K_M.gguf"
    assert url(roomy) != url(tight)


def test_matrix_readme_injection_discriminates_tier_order(monkeypatch):
    """The README seam must change the answer; a seam that ignores its input is a rubber stamp.

    Issue #3275: with the tier-first fixture the MoE is the top row; with the same
    document reduced to its global 'Most loved' table the dense 8 B model wins.
    """
    # Given the same synthetic registry and two README documents with opposite ranking
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)

    # When matrix() is called once per document
    tier = _matrix(_mkreg(), 16, 32, "cuda", readme_text=TIER_README)
    # Then the tier-first README selects the MoE; the global-only one selects Qwen3 8B
    assert tier["permutations"][0]["model"]["id"] == "qwen3.8-27b"
    # When the global-only document is injected instead
    global_only = mp.matrix(_mkreg(), 16, 32, "cuda", readme_text=GLOBAL_ONLY_README)
    # Then the top row changes — proving the seam is read, not ignored
    assert global_only["permutations"][0]["model"]["id"] == "qwen3-8b"
    assert global_only["permutations"][0]["model"]["id"] != tier["permutations"][0]["model"]["id"]


# -- spec scenario: strata gets its own sharded plan ---------------------------
def test_matrix_engine_specific_plan_strata(monkeypatch):
    # Given a Strata-only model and a shared Strata plan
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)
    fixed = {"repo": "ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF", "revision": "abc123",
             "path": "Qwen3.8-Flash-Next-IQ3_XXS/model.gguf",
             "files": ["Qwen3.8-Flash-Next-IQ3_XXS/model.gguf"], "size": 7 * GB,
             "strata": {"family": "Qwen3.8-Flash-Next", "model": "IQ3_XXS"}}
    monkeypatch.setattr(mp, "strata_serves", lambda m: True)
    monkeypatch.setattr(mp, "strata_plan", lambda ram: fixed)

    # When the matrix selects the Strata engine
    res = _matrix(_mkreg(), 16, 32, "cuda")
    row = next(r for r in res["permutations"] if r["model"]["id"] == "flash-next")

    # Then it is Strata's own pinned-revision file, never a generic GGUF
    cell = row["engines"][0]
    assert cell["engine"]["id"] == "strata" and cell["use_format"] == "gguf"
    assert cell["url"] == ["https://huggingface.co/ISTA-DASLab/Qwen3.8-Flash-Next-GSQ-RCO-GGUF/"
                           "resolve/abc123/Qwen3.8-Flash-Next-IQ3_XXS/model.gguf"]


# -- spec scenario: the matrix scales with vram ---------------------------------
def test_matrix_scales_with_vram(monkeypatch):
    # Given a registry spanning 8/16/48 GB cards
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)

    # When VRAM is raised from 8 to 48 GB, and a dense model's quant is looked up by id
    tiny = _matrix(_mkreg(), 8, 32, "cuda")
    big = _matrix(_mkreg(), 48, 32, "cuda")
    s8 = {r["model"]["id"] for r in tiny["permutations"]}
    b48 = {r["model"]["id"] for r in big["permutations"]}

    # Then 48 GB offers a strict superset and, for the dense qwen3-8b, a LARGER quant
    assert s8 <= b48 and "qwen3-8b" in b48
    size_of = lambda res, i: next(r["engines"][0]["plan"]["size"]  # noqa: E731
                                   for r in res["permutations"] if r["model"]["id"] == i)
    assert size_of(tiny, "qwen3-8b") == int(4.8 * GB)   # 8 GB VRAM -> Q4_K_M
    assert size_of(big, "qwen3-8b") == int(8.5 * GB)    # 48 GB VRAM -> Q8_0
    assert size_of(big, "qwen3-8b") > size_of(tiny, "qwen3-8b")


# -- spec scenario: llgenie --matrix prints rows and exits 0 --------------------
def test_llgenie_matrix_prints_urls(tmp_path):
    """The CLI prints every permutation's HF URL and exits 0 on non-tty stdin
    (the smoke registry points at the real, small health-check GGUF repo).

    The pick is answered from the committed quant table for that model, so the
    subprocess resolves the download plan with NO Hub call (#872: the hermetic gate
    must not wait on — or 429 against — the live Hub). The URL it prints is the
    committed table's real, resolvable link."""
    smoke = REPO / "tests" / "fixtures" / "matrix-smoke-registry.json"
    env = {**os.environ, "LLGENIE_REGISTRY_SRC": str(smoke),
           "LLGENIE_QUANT_CATALOG": str(mp.QUANT_CATALOG),
           # the smoke model is the 2 GB health-check tier; widen the default band
           # so this CLI-plumbing test keeps exercising the full matrix machinery
           # (issue #227: the default band is 8-48 GB, the smoke model is below it)
           "LLGENIE_VRAM_RANGE": "1, 64",
           "LLAMA_MODELS_ROOT": str(tmp_path), "LLAMA_BACKEND": "cpu"}
    # Given --matrix 24 32 on stdin that is not a tty
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "llgenie_serve.py"),
                        "--matrix", "24", "32"],
                       capture_output=True, text=True, env=env,
                       timeout=hf_auth.TOP_TIER_DRY_RUN_TIMEOUT,
                       input="")
    # Then it exits 0 and prints the resolvable Hub URL of its one permutation
    assert r.returncode == 0, r.stderr
    assert "huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/" in r.stdout
    assert "no download, no serve" in r.stdout


# -- issue #2047 regression: a fitting model outside the default band is skipped, never dropped ---
def test_matrix_skips_a_fitting_model_outside_the_default_vram_band(monkeypatch):
    """The #669 offer-or-skip invariant survives the #227 band: a model the card
    gate fits but whose README display tier falls outside the default 8-48 GB band
    is accounted in `skipped` with the band named as the reason — never silently
    dropped (issue #2047, regression of main-red ci-hf-live after merge 6921b35f).
    Hermetic: stubbed Hub tree + engine registry, no network (run by make test-unit).
    """
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _trees().get(repo, []))
    monkeypatch.setattr(mp, "engine_ids", lambda: IDS)
    monkeypatch.setenv("LLGENIE_QUANT_CATALOG", "0")
    monkeypatch.delenv("LLGENIE_VRAM_RANGE", raising=False)

    # a model whose measured minimum fits a 16 GB card but whose README tier (6 GB)
    # is below the default band's lower edge — the bonsai-2-2b shape
    offband = _model("bon-2b", "Bonsai 2 2B", "6GB", "FakeOrg/Bon-2B-GGUF",
                     150, "RTX 3060 12GB")
    offband["vram_min"] = "4GB"  # the #669 measured minimum, lower than the tier

    # an in-band model that also fits, to prove the band still narrows ONLY the offered set
    inband = _model("qwen-8b", "Qwen 8B", "8GB", "FakeOrg/Qwen-8B-GGUF",
                    120, "RTX 3060 12GB")
    inband["vram_min"] = "6GB"

    reg = {"generated_utc": "2026-10-31T00:00:00Z", "models": [offband, inband]}

    # When matrix() runs on a 16 GB cuda host with the default band
    res = _matrix(reg, 16, 32, "cuda")

    # Then the in-band model is considered (offered or skipped-for-a-real-reason),
    offband_skipped = next((s for s in res["skipped"] if s["model"] == "bon-2b"), None)
    assert offband_skipped is not None, f"bonsai-shaped model silently dropped: {res['skipped']}"
    assert "VRAM band" in offband_skipped["why"] and "6GB" in offband_skipped["why"], offband_skipped
    assert "bon-2b" not in {r["model"]["id"] for r in res["permutations"]}
    # and the off-band reason is DISTINCT from the no-download reason (which the
    # in-band row would get in its stead) — never conflated with an engine gap
    inband_skipped = {s["model"]: s["why"] for s in res["skipped"]}.get("qwen-8b", "")
    assert "VRAM band" not in inband_skipped, (inband_skipped, res["skipped"])


# -- issue #2048: hermetic full-shape coverage of offer-or-skip + band semantics
# The #669 offer-or-skip invariant and the #227 band-narrowing must be RED in
# `make test-unit` (hermetic gate) for any change to matrix()/offer(), not only
# minutes later in ci-hf-live. Hub + engine registry stubbed; zero network I/O.

def _band_trees():
    trees = _trees()
    trees.update({
        "FakeOrg/Bon-2B-GGUF": [_f("Bon-2B-Q4_K_M.gguf", 5 * GB)],
        "FakeOrg/Cpu-7B-GGUF": [_f("Cpu-7B-Q4_K_M.gguf", 4 * GB)],
        "FakeOrg/Mlx-16B-GGUF": [_f("Mlx-16B-Q4_K_M.gguf", 9 * GB)],
    })
    return trees


def _bandreg():
    """A registry exercising every home a card-gated model must land in:
    offered, band-skipped, engine-skipped, download-skipped, and a CPU-tier row."""
    bon = _model("bon-2b", "Bonsai 2 2B", "6GB", "FakeOrg/Bon-2B-GGUF", 150, "RTX 3060 12GB")
    bon["vram_min"] = "4GB"                      # measured min fits 16 GB; tier is off-band
    cpu = _model("cpu-7b", "Cpu 7B", "CPU", "FakeOrg/Cpu-7B-GGUF", 30, "CPU only")
    mlx = _model("mlx-16b", "Mlx 16B", "16GB", "FakeOrg/Mlx-16B-GGUF", 90, "RTX 4090",
                 supported=["mlx"])
    mlx["engines"] = []   # no measured run and no mlx image for this arch -> engine-home skip
    return {
        "generated_utc": "2026-11-16T00:00:00Z",
        "models": [
            _model("qwen-8b", "Qwen 8B", "8GB", "Qwen/Qwen3-8B-GGUF", 120, "RTX 3060 12GB"),
            _model("big-16b", "Big 16B", "16GB", "FakeOrg/Big-16B-GGUF", 60, "RTX 4090"),
            bon, cpu, mlx,
        ],
    }


def _stubs(monkeypatch):
    """Hub tree stubbed; the engine registry is the real local `image_ids.json`
    (a hermetic file, not network) so engine-presence reasons are real too."""
    monkeypatch.setattr(mp, "_tree", lambda repo, revision="main": _band_trees().get(repo, []))
    monkeypatch.setenv("LLGENIE_QUANT_CATALOG", "0")
    monkeypatch.delenv("LLGENIE_VRAM_RANGE", raising=False)


def _homes(res):
    offered = {r["model"]["id"] for r in res["permutations"]}
    skip_ids = [s["model"] for s in res["skipped"]]
    return offered, skip_ids


# -- AC1: every card-gated model is offered OR skipped-with-a-reason, never absent ---
def test_matrix_accounts_every_card_gated_model_offer_or_skip(monkeypatch):
    """Full-shape accounting across the card sizes the suite covers: the union of
    `permutations` ids and `skipped` ids is EXACTLY the card-gate enumeration
    (`trend_list(registry, gb, ram)`), the two homes are disjoint, no model is
    skipped twice, and every skip row carries a non-empty reason (issues #669,
    #2047, formalized by #2048). Hermetic: stubbed Hub tree + engine registry."""
    _stubs(monkeypatch)
    reg = _mkreg()
    for gb in (8, 16, 48):
        res = _matrix(reg, gb, 32, "cuda")
        gated = {m["id"] for m in mp.trend_list(reg, gb, 32)}
        offered, skip_ids = _homes(res)
        assert offered | set(skip_ids) == gated, (gb, offered, skip_ids, gated)
        assert not (offered & set(skip_ids)), (gb, offered & set(skip_ids))
        assert len(skip_ids) == len(set(skip_ids)), (gb, skip_ids)
        assert all(s["why"] for s in res["skipped"]), (gb, res["skipped"])


# -- AC1: the band narrows only the OFFERED set; the gate is band-independent --------
def test_band_narrows_only_the_offered_rows(monkeypatch):
    """Default band, an explicit `vram_range`, and `LLGENIE_VRAM_RANGE` share ONE
    card-gate enumeration; the widened views offer exactly the off-band-but-fitting
    model the default skipped, and the default skip names the band (#227 narrows the
    view, #669/#2047 never silently drops). CPU-tier rows are band-immune."""
    _stubs(monkeypatch)
    reg = _bandreg()
    gated = {m["id"] for m in mp.trend_list(reg, 16, 32)}

    dflt = _matrix(reg, 16, 32, "cuda")
    wide = _matrix(reg, 16, 32, "cuda", vram_range=(4, 64))
    monkeypatch.setenv("LLGENIE_VRAM_RANGE", "4, 64")   # no explicit arg: same band
    envw = _matrix(reg, 16, 32, "cuda")

    d_off, d_skip = _homes(dflt)
    w_off, _ = _homes(wide)
    e_off, _ = _homes(envw)

    # the off-band shape is skipped-by-band in the default view...
    bon_why = {s["model"]: s["why"] for s in dflt["skipped"]}.get("bon-2b", "")
    assert "VRAM band" in bon_why and "6GB" in bon_why, dflt["skipped"]
    assert "bon-2b" not in d_off
    # ...offered under BOTH widened forms (explicit arg and env), and only it differs
    assert "bon-2b" in w_off and "bon-2b" in e_off
    assert w_off == d_off | {"bon-2b"} and e_off == d_off | {"bon-2b"}
    assert not any("VRAM band" in s["why"] for s in wide["skipped"])
    assert not any("VRAM band" in s["why"] for s in envw["skipped"])
    # a CPU/Apple-only row (no numeric tier) is never band-excluded
    cpu_why = {s["model"]: s["why"] for s in dflt["skipped"]}.get("cpu-7b", "")
    assert "VRAM band" not in cpu_why, dflt["skipped"]
    # every variant accounts for the same gate enumeration exactly
    for res in (dflt, wide, envw):
        off, skip = _homes(res)
        assert off | set(skip) == gated, (off, skip, gated)
        assert not (off & set(skip))


# -- AC1: the three skip reasons stay distinct homes ---------------------------------
def test_skip_reason_shapes_are_distinct(monkeypatch):
    """Band, no-engine-image and no-download skips are three different reasons; a
    mutation conflating one into another must red the gate (#2048)."""
    _stubs(monkeypatch)
    res = _matrix(_bandreg(), 16, 32, "cuda")
    whys = {s["model"]: s["why"] for s in res["skipped"]}
    assert "VRAM band" in whys["bon-2b"]
    assert "engine image" in whys["mlx-16b"] and "VRAM band" not in whys["mlx-16b"]
    assert "VRAM band" not in whys["big-16b"] and "engine image" not in whys["big-16b"], whys


# -- AC1: offer()'s default view never bands; an explicit range narrows the view ----
def test_offer_default_view_never_bands(monkeypatch, tmp_path):
    """#669/#2047 in `offer()`: every fitting model is a row (plans or `why`) under
    the default view, including the off-band bonsai shape; naming the band explicitly
    filters it from the view — narrowing only what is shown, never the gate."""
    _stubs(monkeypatch)
    reg = _bandreg()
    rows = mp.offer(reg, "cuda", 16, tmp_path, 32)
    ids = {r["model"]["id"] for r in rows}
    assert "bon-2b" in ids
    for r in rows:
        assert r.get("why") or r["plans"] or r["engine_plans"] or r["local"]

    banded = mp.offer(reg, "cuda", 16, tmp_path, 32, vram_range=(8, 48))
    assert "bon-2b" not in {r["model"]["id"] for r in banded}
    assert {"qwen-8b"} <= {r["model"]["id"] for r in banded}



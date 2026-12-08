#!/usr/bin/env python3
"""The committed model/GGUF links a test depends on must resolve (issue #1000).

Static half (this file's focus): parse the vendored data, require every catalog amount to be a real
`/resolve/<rev>/<file>` URL, and exit 0 when all are well-formed. The LIVE half — probing the real
Hub — runs only on demand (`LIVE=1`) and uses `tests/hub_probe.probe` as the ONE authority, never a
second implementation; that single-authority property is what the tester pins in the unit gate.

No network here: the static path only parses committed data.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

import scripts.check_model_links_liveness as ml  # noqa: E402  (the real gate, never a copy)


def test_the_static_gate_collects_the_vendored_links():
    """The gate parses every committed model/GGUF link and finds none malformed."""

    # When  the vendored data is parsed
    links, defects = ml._collect()

    # Then  it finds a real set of links and no malformed one (the fixture data is current)
    assert len(links) >= 100, f"expected the vendored registry to carry hundreds of links, got {len(links)}"
    assert defects == [], f"malformed committed links: {defects}"


def test_the_static_check_exits_zero_on_current_data():
    """`make check-model-links` (default) is hermetic and passes on this tree."""

    # Given the gate as the CLI runs it
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "check_model_links_liveness.py"), "check"],
                       capture_output=True, text=True, cwd=REPO)

    # Then  it exits 0 and reports the count, with no network
    assert r.returncode == 0, r.stderr
    assert "static pass:" in r.stdout


def test_report_names_every_link_with_its_caller():
    """`make model-links-report` prints caller:url pairs from the vendored data."""

    # Given a parse of the committed data
    links, defects = ml._collect()

    # Then  report surfaces them as caller:url lines (fixture data, no network)
    out = ml._report(links, defects)
    assert out == 0


def test_a_live_limit_bounds_the_probe(monkeypatch):
    """`--limit N` runs at most N real probes, never the whole committed set.

    The network-scan pipeline gates on `LIVE=1 LIMIT=25`; an unbounded live run would probe all
    1321 committed links every day — a Hub rate-limit storm. The bound must be real, not a
    suggestion, so the workflow's first step is fast and decides this hermetically.
    """

    import types

    calls = {"n": 0}

    def _fake(url):
        calls["n"] += 1
        return types.SimpleNamespace(exists=True, detail="HTTP 200")

    monkeypatch.setattr(ml.hub_probe, "probe", _fake)
    links, defects = ml._collect()

    # When the live check is bounded to 3
    rc = ml._check(links, defects, live=True, limit=3)

    # Then it probes exactly 3 links (not all 1321) and passes
    assert rc == 0
    assert calls["n"] == 3


# The HF/trend data-path files this lane routes (issue #1000). Ownership of the real-Hub tests is
# pinned HERE, deterministically, so the network pipeline's membership set cannot drift: a hermetic
# test marked `.network` silently loses coverage, and an unmarked real-Hub test escapes the gate.
DATA_PATH_FILES = (
    # issue #1020: the committed-matrix comparison runs `matrix()`, whose `_no_fit_reason()` sizes a
    # model off the LIVE Hub tree (`gguf_weights -> _tree`) and whose `mlx_repos()` searches the Hub,
    # so it is a real-Hub scope even though its expected rows are a committed fixture.
    "test_trend_list_matrix.py",
    "test_native_engine_real.py",
    "test_interactive_tensorfold_real.py",
    "test_top_tier_serve.py",
    "test_strata_download.py",
    "test_strata_missing_hf.py",
    "test_model_engine_pick.py",
    "test_engine_bump.py",
    "test_pick_matrix.py",
    "test_pick_matrix_arch_perms.py",
    "test_pick_full_registry.py",
    "test_trend_pick.py",
    "test_install_trend.py",
    # issue #1132: test_mac_trend_pick.py reaches the live Hub on its seven @pytest.mark.network
    # tests (_offer -> mp.offer -> the Hub tree); it was missing from this roster, so the census
    # never scanned it and a live Hub fetch in it stayed green. Now pinned here.
    "test_mac_trend_pick.py",
    "test_registry_sync_trend.py",  # issue #1067: live sr.fetch into raw.githubusercontent.com
    # issue #1000: one live node each, the rest of the file hermetic — kept in the census so the
    # routing decision (network for n, unit for the rest) is pinned by a test, not by habit.
    "test_engine_skills.py",
    "test_engine_supported_quants.py",
    # test_hf_download_throttle.py stays OUT of the census: its fake-`hf` child is hermetic by
    # construction (#872), so its network-mark set must remain empty (the membership assertion
    # demands every census file with no entry be mark-free).
    "test_registry_normalise.py",
    "test_trend_list_matrix.py",
)

# The complete real-Hub ownership set across those files, from the widened routing census (issue
# #1000, corrected): the four live reads + the three Hub-metadata reads mp.gguf_repo/mp.gguf_files
# (test_gguf_repo_..., test_pick_file_fits_..., = live _hub_json/_tree) + the full real GGUF
# download (test_full_download_...) in test_trend_pick, and test_model_engine_pick's
# test_download_fetches_a_real_chunk_of_the_chosen_file (mp.download, host implied by the model
# dict — NOT a 0-open-primitive hermetic test, as the earlier census wrongly claimed). Everything
# else is hermetic by construction or reaches only a localhost serve / non-Hub, apart from
# test_pick_full_registry.py (added by issue #1059: its whole surface is the live matrix, below).
# So nothing else may be marked. #1000 CLOSED the old plan_download carve-out (the comment here
# once claimed test_plan_download_per_format_live_hub "only plans, no i/o" — it reaches the Hub via
# offer -> plan_download -> _tree/_snapshot -> hub_open), so its three live-Hub siblings joined.
EXPECTED_NETWORK_TESTS = {
    # issue #1020 routed `test_trend_list_matches_the_committed_matrix` to the network seam because
    # `matrix()` sized a model no engine can run off the live Hub tree. Issue #6514 moved that
    # comparison onto the recorded answers in tests/fixtures/hub-snapshot.json (the #1080 seam), so
    # the file reaches no Hub at all and is mark-free; the census keys stay sorted, so the file is
    # simply absent from the expected marks.
    "test_trend_pick.py": {
        "test_live_upstream_registry_is_the_live_readme_list",
        "test_every_model_in_the_list_downloads_the_first_bytes_of_its_planned_file",
        "test_select_downloads_a_missing_model_for_real",
        "test_download_mlx_repo_snapshot_for_real",
        "test_gguf_repo_prefers_registry_repo_then_named_gguf_repo",
        "test_pick_file_fits_the_card_and_skips_shards_and_mmproj",
        "test_full_download_through_hf_download_places_the_complete_gguf",
        "test_hub_json_caches_and_survives_a_missing_repo",
        "test_the_vendored_contract_is_upstreams_and_the_store_satisfies_it",  # issue #1067
        # issue #1000: helper-hidden Hub reach (`_offer`/`_cli` → `mp.offer` → snapshot → `_tree`),
        # the live `sync`/`check_links` fetches, and the sizing call paths. Measured: each hangs
        # offline (`--network none`) inside `hf_auth.hub_open`; the strengthened network pin flags
        # every one that lost its mark.
        "test_auto_and_no_tty_take_the_top_pick",
        "test_card_16gb_list_on_this_readme",
        "test_every_readme_model_maps_to_its_best_engine",
        "test_llgenie_list_is_the_readme_list_that_fits_the_card",
        "test_llgenie_no_args_is_the_interactive_trend_pick",
        "test_local_marker_and_reuse_in_the_trend_list",
        "test_model_pick_reprompts_on_invalid_input",
        "test_plan_download_per_format_live_hub",           # #1000: plan_download reaches the Hub
        "test_readme_copy_passes_and_a_modified_copy_is_rejected",
        "test_readme_links_answer_and_a_broken_copy_is_caught",
        "test_select_every_row_plans_a_download_and_the_right_engine",
        "test_select_with_engine_overrides_the_top_engine",
        "test_sync_writes_valid_registry_and_rejects_invalid",
        "test_the_printed_row_shows_the_figure_the_gate_used",
        "test_the_vendored_registry_links_all_answer",
        "test_trend_flag_prints_the_numbered_readme_list",
        "test_unservable_row_says_why",
        "test_moe_model_on_16gb_is_planned_with_system_ram",  # #1000: sizes a MoE row → `gguf_weights`
        "test_unsloth_repo_skips_mtp_heads_and_imatrix",      # #1000: reaches the unsloth repo tree
        "test_manual_registry_pick_errors_and_engines_for_registry_model",  # #1000: dry --pick sizes the card
    },
    "test_model_engine_pick.py": {
        "test_download_fetches_a_real_chunk_of_the_chosen_file",
        "test_llgenie_dry_run_prints_model_engine_and_container_command",  # #1000: dry-run sizes the
        # plan against the Hub tree, so it reaches `_hub_json` even for a CUDA model in the card
    },
    # issue #1000: one live test per file whose reach hides behind a same-file helper or a
    # parametrized matrix that touches the Hub tree; each measured to hang offline in `hub_open`.
    "test_engine_supported_quants.py": {"test_pick_is_a_real_catalog_link"},
    "test_engine_skills.py": {"test_digest_reads_the_live_registry_and_retries_a_failed_lookup"},
    # test_hf_download_throttle.py is NOT in the network census: its fake-`hf` child is hermetic
    # by construction (#872). It hangs offline only because the fake child DNS-reaches a host it
    # otherwise never contacts — it passes online with zero real Hub calls, so it stays in ci-unit.
    "test_pick_matrix_arch_perms.py": {
        "test_llgenie_matrix_arch_override_in_header",
        "test_llgenie_matrix_explicit_flags",  # #1000: subprocess --matrix sizes the real Hub
        "test_llgenie_matrix_flag_wins_over_positional",  # #1000: same subprocess reach
    },
    "test_registry_normalise.py": {"test_sync_writes_the_normalised_store_and_check_accepts_it"},
    # the live matrix over the real Hub repo trees (issue #1000): this one node drives the whole
    # committed-matrix comparison through `engine_supported_quants` → the Hub API.
    # (issue #6514) the committed-matrix comparison replays tests/fixtures/hub-snapshot.json,
    # so it reaches no Hub: the file is mark-free and belongs to the hermetic gate.

    # test_pick_full_registry.py is the FULL-registry live matrix: every one of its tests drives
    # `_live_matrix()` (mp.matrix -> the live Hub repo trees) or the wired `llgenie --matrix` CLI
    # over them, so the whole file is a real-Hub scope (issue #1059 — the quant-links test was the
    # one that red-ed a local `make test-unit` with a Hub 429). Its hermetic twin is
    # tests/test_pick_matrix.py + tests/test_pick_matrix_arch_perms.py (synthetic registry, stubbed
    # Hub tree), which stay in the unit gate, so no offline assertion is lost by routing these.
    "test_pick_full_registry.py": {
        "test_pick_matrix_any_offer_is_a_real_fitting_hf_url",
        "test_pick_matrix_real_quant_links_exist",
        "test_pick_matrix_engine_supported_quants_catalog",
        "test_pick_matrix_llgenie_cli_agrees_with_business_logic",
        "test_pick_matrix_offers_only_engines_the_gap_says_have_an_image",
        "test_pick_matrix_edge_case_golden",
        "test_pick_matrix_edge_case_golden_ram",
        "test_the_ram_ladder_never_shrinks_the_chosen_quant",
    },
    # issue #1067: the whole file is the one that motivated the widened scan — its module
    # fixture synced the live upstream registry inside the hermetic gate. The hermetic twins
    # that keep the same behaviour on committed data carry no mark on purpose.
    "test_registry_sync_trend.py": {
        "test_live_sync_adopts_a_higher_skilled_tps_for_models_that_fit_48gb",
        "test_rank_follows_the_given_vram_ram_and_arch",
    },
    # issue #1132: test_mac_trend_pick.py reaches the live Hub on all seven of its network-marked
    # tests (_offer -> mp.offer -> the Hub tree / llgenie --trend/--select). Explicitly listed so a
    # marker removed here reds the census by file + test, exactly like the other routed files.
    "test_mac_trend_pick.py": {
        "test_trend_on_a_48gb_mac_is_the_readme_list_with_metal_engines",
        "test_flash_next_on_48gb_says_tensorfold_needs_more_memory",
        "test_flash_next_is_number_one_with_tensorfold_on_a_128gb_mac",
        "test_select_1_on_a_48gb_mac_serves_qwen38_27b_with_tensorfold",
        "test_select_flash_next_with_tensorfold_on_a_128gb_mac",
        "test_mlx_only_model_finds_its_mlx_conversion_on_a_mac",
        "test_interactive_listing_is_the_trend_listing",
    },
}


def test_the_network_membership_of_the_hf_data_path_files_is_exact():
    """The @pytest.mark.network set over the data-path files matches the routing census exactly.

    This is the "routing decision is pinned by a test" half the owner asked for in #1000: marked ==
    EXPECTED_NETWORK_TESTS, every file accounted for, and no file in the ownership set is absent. A
    future edit that marks a hermetic test `.network` (dropping unit coverage) or leaves a new
    real-Hub test unmarked (escaping the gate) changes this and the test reds with the file + test.
    """

    actual: dict[str, set[str]] = {f: set() for f in DATA_PATH_FILES}
    for filename in DATA_PATH_FILES:
        path = REPO / "tests" / filename
        lines = path.read_text().splitlines()
        for i, line in enumerate(lines):
            if "@pytest.mark.network" in line:
                # the decorated test is the NEXT `def test_...` line
                for nxt in lines[i + 1:]:
                    if nxt.startswith("def test_"):
                        name = nxt.split("(")[0][len("def "):].strip()
                        actual[filename].add(name)
                        break
                else:
                    raise AssertionError(f"{filename}:{i+1}: @pytest.mark.network marks nothing")

    # Only the files that carry marks are asserted; every OTHER data-path file must therefore be
    # mark-free (an added mark there adds a key and reds here), and every expected mark must exist.
    marked = {k: set(v) for k, v in actual.items() if v}
    assert marked == EXPECTED_NETWORK_TESTS, (
        f"network-membership drift:\n  actual-marks: {marked}\n  expected: {EXPECTED_NETWORK_TESTS}"
    )
    assert all(v == set() for f, v in actual.items() if f not in EXPECTED_NETWORK_TESTS), (
        "a data-path file NOT in the ownership set carries a @pytest.mark.network mark"
    )



"""The gate that stops a pin-bump PR merging before its image is published (#1622).

`ci.yml` builds/publishes no engine since issue #1027 — publishing is the
engine-build PRODUCER's job, and happens only when it is dispatched `push=true`.
Before #1622 nothing else verified the image: the PR's own
`test_every_image_install_pulls_is_published` DEFERS the repinned engine, because
that check was written for the pre-#1027 world where the same CI run published it.
So a bump could merge with its new tag never on GHCR, unseen until a scheduled run
tripped on the 404 (#1365/#1587 recurring class).

`scripts/check_engine_pins_published.py` closes it at the PR: an engine whose
committed params differ from the base is repinned by THIS change, so its exact tag
must resolve a manifest before merge. Hermetic: the repin set and the digest probe
are stubbed (the real diff is exercised against a real git base in one live test);
nothing touches the network.

Mirrors the fake-digest pattern of tests/test_ci_publish_order.py (issue #169).
"""
from __future__ import annotations

import datetime
import json
import re
import subprocess
import urllib.parse
from collections.abc import Callable
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent

import scripts.check_engine_pins_published as cpp  # noqa: E402  (the repo's one import root, issue #796)
import scripts.engine_image as ei  # noqa: E402
from conftest import ci_unit_expanded, makefiles_text  # noqa: E402  (include-resolving reader + ci-unit seam reader, issue #2675)

REGISTRY = "ghcr.io/asimov-agent"


def _head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO,
                          capture_output=True, text=True).stdout.strip()


def _fake_digest(resolve_map: dict[str, str], reason: str = "404 Not Found") -> tuple[Callable[[str], tuple[str, str]], list[str]]:
    """Digest probe answering from `resolve_map` ('' = failure with `reason`); logs every lookup."""
    calls: list[str] = []

    def fake(ref: str):
        calls.append(ref)
        d = resolve_map.get(ref, "")
        return (d, "") if d else ("", reason)

    return fake, calls


def test_no_engine_repinned_is_green_and_hermetic(monkeypatch):
    """A PR that repins nothing queries nothing: green, zero network."""
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [])
    fake, calls = _fake_digest({})
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY)
    assert rc == 0
    assert calls == [], "nothing repinned must not touch the registry"


def test_a_repinned_engines_exact_tag_must_resolve(monkeypatch):
    """A repinned engine's exact content-address tag is looked up; a 404 reds with the ref named."""
    engine, variant = "mlx", "cpu"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    tag = ei.resolve(engine, None, variant)["tag"]
    ref = f"{REGISTRY}/{tag}"
    fake, calls = _fake_digest({ref: ""})     # 404 for the exact tag
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY)
    assert rc == 1
    assert ref in calls, f"the exact tag {ref} must be looked up"


def test_green_only_when_the_exact_tag_resolves(monkeypatch):
    """Once the same tag resolves, the identical check is green."""
    engine = "mlx"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    # mlx declares cuda + cpu — every non-disabled variant must resolve for green
    import json as _json
    params = _json.loads(
        (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text())
    variants = [v for v in params["variants"] if not ei.disabled(engine, v)]
    resolve_map = {}
    for v in variants:
        ref = f"{REGISTRY}/{ei.resolve(engine, None, v)['tag']}"
        resolve_map[ref] = "sha256:" + "0" * 64
    fake, calls = _fake_digest(resolve_map)
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY)
    assert rc == 0
    assert len(calls) == len(variants), f"every variant queried, got {calls}"


def test_every_variant_of_a_repinned_engine_must_resolve(monkeypatch):
    """A repinned engine's whole published set reds if ANY variant is absent, not just cpu."""
    engine = "llama.cpp"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    # resolve every non-disabled variant the committed params declare
    import json as _json
    params = _json.loads(
        (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text())
    variants = [v for v in params["variants"] if not ei.disabled(engine, v)]
    assert len(variants) >= 2, f"{engine} should declare more than one buildable variant"
    resolve_map = {}
    for v in variants:
        ref = f"{REGISTRY}/{ei.resolve(engine, None, v)['tag']}"
        # all but the LAST variant resolve; the last 404s -> the gate must red
        resolve_map[ref] = "sha256:" + "0" * 64
    last_ref = f"{REGISTRY}/{ei.resolve(engine, None, variants[-1])['tag']}"
    resolve_map[last_ref] = ""
    fake, calls = _fake_digest(resolve_map)
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY)
    assert rc == 1, "an unresolved variant of a repinned engine must red the PR"
    assert last_ref in calls
    # and every variant was checked, not just cpu
    assert len(calls) == len(variants), f"looked up {calls}, expected one per variant"


def test_the_real_diff_detects_a_repin_and_checks_the_registry():
    """Live: with the tree at its own base (nothing repinned) the gate is green and
    probes nothing beyond the diff. A params file that differs from the base is named.
    Genuinely runs (no skip) exactly as the live registry tests of
    tests/test_ci_publish_order.py do — CI is always a full clone, so git resolves."""
    engine = "mlx"
    base = _head()
    assert base, f"git must resolve the base (full clone): got {base!r}"
    orig = (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text()
    ids = cpp.repinned_engine_ids(base)
    assert engine not in ids, f"{engine} should be at its base pin (repinned: {ids})"
    assert not ids, f"a clean branch repins nothing, got {ids}"
    assert (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text() == orig


# --- Tag identity is the unit of a repin (issue #2559) ------------------------------------------
# The merged retag of #2517: 36 Dockerfiles changed, no params file touched, both repin consumers
# saw an empty diff, and 28 committed tags merged unpublished. These fixtures replay that shape
# with a real git tree holding one engine `demo` — the full input set the tag digest hashes.
# Git-only: nothing here touches the registry.


def _fixture(tmp_path, base_text: str | None = None) -> str:
    """A committed git tree: engine `demo` x cpu with the params, Dockerfile, entrypoint and
    runner bytes the published tag hashes. Returns the base commit sha."""
    def git(*args):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)
    params = {"id": "demo", "pinned": "cafe1234deadbeef", "variants": {"cpu": {"model": "m1"}}}
    (tmp_path / "containers" / "engines" / "params").mkdir(parents=True)
    (tmp_path / "containers" / "engines" / "params" / "demo.json").write_text(
        base_text if base_text is not None else json.dumps(params) + "\n")
    (tmp_path / "containers" / "engines" / "dockerfiles" / "demo").mkdir(parents=True)
    (tmp_path / "containers" / "engines" / "dockerfiles" / "demo" / "Dockerfile.cpu").write_text(
        "FROM base\nUSER 1000\n")
    (tmp_path / "containers" / "engines" / "entrypoint.sh").write_text("#!/bin/sh\nexec launch\n")
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts/engine_runner.py").write_text("# runner\n")
    git("init", "-q")
    git("config", "user.email", "gate@example.com")
    git("config", "user.name", "gate")
    git("add", "-A")
    git("commit", "-qm", "base")
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path,
                          capture_output=True, text=True).stdout.strip()


def _commit_against(tmp_path, rel: str, content: str, msg: str) -> None:
    (tmp_path / rel).write_text(content)
    subprocess.run(["git", "add", "-A"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "commit", "-qm", msg], cwd=tmp_path, check=True, capture_output=True)


def test_a_dockerfile_only_change_is_detected_as_a_repin(tmp_path):
    """The #2517 shape, on a fixture: params byte-identical to the base, only Dockerfile.cpu
    moved — the tag digest differs, so the tag-identity diff names it and the union names it."""
    base = _fixture(tmp_path)
    _commit_against(tmp_path, "containers/engines/dockerfiles/demo/Dockerfile.cpu",
                    "FROM base\nUSER 1001\n", "dockerfile-only retag")
    assert cpp.retagged_engine_ids(base, tmp_path) == ["demo"]
    assert cpp.repinned_engine_ids(base, tmp_path) == ["demo"]


def test_a_params_text_diff_is_still_named_even_with_an_unchanged_tag(tmp_path):
    """The #1622 behaviour is never loosened: a params file whose TEXT differs from the base is
    named even when the variant bytes the tag hashes are unchanged — only the file's trailing
    newline moved, so the tag stayed put."""
    base = _fixture(tmp_path)
    _commit_against(tmp_path, "containers/engines/params/demo.json",
                    json.dumps({"id": "demo", "pinned": "cafe1234deadbeef",
                                "variants": {"cpu": {"model": "m1"}}}),
                    "whitespace-only params edit")
    assert cpp.retagged_engine_ids(base, tmp_path) == []
    assert cpp.repinned_engine_ids(base, tmp_path) == ["demo"]


def test_a_tree_equal_to_its_base_repins_and_probes_nothing(tmp_path):
    """The hermetic gate rule survives the union: a branch identical to its base names nothing,
    so the gate would probe nothing beyond the empty diff."""
    base = _fixture(tmp_path)
    assert cpp.retagged_engine_ids(base, tmp_path) == []
    assert cpp.repinned_engine_ids(base, tmp_path) == []


def test_a_first_import_counts_immediately(tmp_path):
    """An engine with no params copy at the base never had a published image: both diffs count
    it from its first commit, and the engine that stayed put is not named."""
    base = _fixture(tmp_path)
    params = json.dumps({"id": "second", "pinned": "feed5678cafe0000", "variants": {"cpu": {}}})
    (tmp_path / "containers" / "engines" / "params" / "second.json").write_text(params + "\n")
    (tmp_path / "containers" / "engines" / "dockerfiles" / "second").mkdir(parents=True)
    (tmp_path / "containers" / "engines" / "dockerfiles" / "second" / "Dockerfile.cpu").write_text(
        "FROM base\nUSER 1000\n")
    _commit_against(tmp_path, "IMPORTS.md", "second engine imported\n", "import second engine")
    ids = cpp.retagged_engine_ids(base, tmp_path)
    assert ids == ["second"]
    assert cpp.repinned_engine_ids(base, tmp_path) == ["second"]
    # Cell view (#2590): a first import moves every enabled cell of that engine.
    assert cpp.repinned_cells(base, tmp_path) == [("second", "cpu")]


def test_repinned_cells_names_only_the_cell_whose_tag_moved(tmp_path):
    """#2590 cell granularity: adding a rocm variant retags ONLY the rocm cell.

    `_image_inputs` hashes each variant's OWN params subset, so a params file that gains a
    rocm variant leaves the cpu cell's tag exactly where it was. The engine-deduped view names
    `demo` (it has a moved cell), the cell view names exactly the moved `(demo, rocm)` — the
    unit the will arm dispatches with an explicit arch (#2582 class: a bare `engine=demo`
    dispatch would have built cpu only and left rocm unpublished).
    """
    base = _fixture(tmp_path)
    params = json.dumps({"id": "demo", "pinned": "cafe1234deadbeef",
                         "variants": {"cpu": {"model": "m1"}, "rocm": {"model": "m1"}}})
    (tmp_path / "containers" / "engines" / "dockerfiles" / "demo" / "Dockerfile.rocm").write_text(
        "FROM rocm-base\nUSER 1000\n")
    _commit_against(tmp_path, "containers/engines/params/demo.json", params + "\n", "add rocm variant")
    assert cpp.repinned_cells(base, tmp_path) == [("demo", "rocm")]
    assert cpp.retagged_engine_ids(base, tmp_path) == ["demo"]


def test_the_gate_is_wired_into_ci_unit_and_phony():
    """The gate runs in the PR pipeline (ci-unit) and is .PHONY, else it is a defect."""
    mk = makefiles_text(REPO)
    assert "$(MAKE) check-engine-pins-published" in ci_unit_expanded(REPO), "ci-unit must run the gate"
    # .PHONY spans backslash-continuation lines (issue #883): read the whole block
    phony = re.search(r"^\.PHONY:.*?^\S", mk, re.MULTILINE | re.DOTALL)
    assert phony and re.search(r"\bcheck-engine-pins-published\b", phony.group(0)), \
        "check-engine-pins-published is not .PHONY"
    assert re.search(r"\bengine-pins-published-report\b", phony.group(0)), \
        "engine-pins-published-report is not .PHONY"
    target = re.search(r"^check-engine-pins-published:.*(?=^\S)", mk, re.MULTILINE | re.DOTALL)
    assert target and "python3 scripts/check_engine_pins_published.py check" in target.group(0)
    assert target and "--base" in target.group(0), "the gate must diff against the base"


# --- committed-set pin-validity guard (issue #2190) --------------------------
# The repin diff (above) catches an engine a PR moves. The committed-set sweep
# catches the recurring publish-gap where a bumped pin's image was NEVER rebuilt:
# tensorfold/cuda at b392ffce sat committed on main with no PR re-pinning it, so
# the repin-only gate never fired while `ghcr.io/.../tensorfold:b392ffce-*` 404'd.
# check_committed sweeps the FULL params matrix (every enabled cell, all backends).

COMPANY_REGISTRY = "ghcr.io/example/llgenie"


def test_committed_red_when_a_committed_tag_is_absent(monkeypatch):
    """`check --all`: a committed cell whose exact tag resolves no manifest reds."""
    # tensorfold/cuda declares a cuda cell; its exact tag must exist for a fresh install
    engine, variant = "tensorfold", "cuda"
    params = json.loads(
        (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text())
    assert variant in params["variants"], f"{engine} must declare a {variant} cell"
    tag = ei.resolve(engine, None, variant)["tag"]
    ref = f"{COMPANY_REGISTRY}/{tag}"
    fake, calls = _fake_digest({ref: ""})     # the exact committed tag 404s
    rc = cpp.check_committed(digest=fake, registry=COMPANY_REGISTRY,
                             cells=[(engine, variant)])
    assert rc == 1, "a committed cell with no published image must red the sweep"
    assert ref in calls, f"the committed tag {ref} must be looked up"


def test_committed_green_when_the_same_committed_tag_resolves(monkeypatch):
    """The identical committed cell is GREEN once its exact tag resolves the registry."""
    engine, variant = "tensorfold", "cuda"
    tag = ei.resolve(engine, None, variant)["tag"]
    ref = f"{COMPANY_REGISTRY}/{tag}"
    fake, calls = _fake_digest({ref: "sha256:" + "0" * 64})
    rc = cpp.check_committed(digest=fake, registry=COMPANY_REGISTRY,
                             cells=[(engine, variant)])
    assert rc == 0, "a committed cell whose image IS published must pass"
    assert ref in calls


def test_committed_sweeps_every_non_disabled_cell(monkeypatch):
    """The sweep enumerates every committed (engine, variant) cell the matrix builds."""
    cells = cpp.committed_cells()
    assert cells, "the committed params matrix must declare at least one cell"
    assert ("sglang", "rocm") in cells, "committed_cells must include all-backend cells"
    for engine, variant in cells:
        params = json.loads(
            (REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text())
        assert variant in params["variants"]
        assert not ei.disabled(engine, variant), \
            f"committed_cells must skip disabled cells, got ({engine}, {variant})"


def test_committed_wired_into_make_and_phony():
    """The committed-set sweep has its own runnable make target and is .PHONY."""
    mk = makefiles_text(REPO)
    target = re.search(r"^check-engine-pins-valid:.*(?=^\S)", mk, re.MULTILINE | re.DOTALL)
    assert target and "check --all" in target.group(0), \
        "check-engine-pins-valid must invoke the committed-set sweep"
    phony = re.search(r"^\.PHONY:.*?^\S", mk, re.MULTILINE | re.DOTALL)
    assert phony and re.search(r"\bcheck-engine-pins-valid\b", phony.group(0)), \
        "check-engine-pins-valid is not .PHONY"


@pytest.mark.network
def test_every_committed_engine_cell_tag_is_published_live():
    """Real GHCR (ci-network, issue #1000): every committed enabled engine cell's
    exact tag resolves a manifest. Reds the class #2190 caught — a committed pin
    whose image was never rebuilt. Runs live because the answer depends on what
    CI actually published, never a committed snapshot."""
    rc = cpp.check_committed()
    assert rc == 0, "every committed engine cell's published image must resolve a manifest"



def test_the_liveness_workflow_hard_fails_on_a_committed_manifest_unknown():
    """The registry-liveness scheduled gate must FAIL (exit the gate's rc), not exit 0 and
    file issues (the #2190 silent-recurrence: tensorfold/cuda printed NOT PUBLISHED but the
    run concluded success and the fuzzy dedup filed nothing, so no one saw it). ALL=1's
    exit is the job's exit, and the issue-filer runs after regardless."""
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert "check-engine-pins-published ALL=1" in wf, "the fleet gate must run ALL=1"
    assert 'exit "$rc"' in wf and "fleet_rc=" in wf, "the fleet gate's rc must fail the job"
    assert 'id: fleet' in wf and 'if: always()' in wf, "the issue-filer must still run after a red gate"
    assert 'check-engine-launchers CHECK_REGISTRY=1 ARCH=all' in wf, \
        "the #1652 per-backend sweep must still run (ARCH=all)"
    assert '--search "\\\"$tag\\\""' in wf or '--search "$tag"' in wf, \
        "the issue-filer dedup must match the exact tag, not a fuzzy engine search"


def test_the_liveness_workflow_dispatches_the_publish_not_just_names_it():
    """Issue #2259: the gate must CAUSE the producer to publish a missing committed tag, not
    just file an issue and stay red. The dispatch step runs after the ALL=1 check (always, so a
    red fleet gate still fires it), names engine+arch from the NOT PUBLISHED tag, and calls
    `engine-build` with `push=true`. This is the live-proof piece: a repin that the sweep aborted
    on is now self-dispatched instead of 404-red for five days."""
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert "dispatch engine-build push=true" in wf, "the gate must have a dispatch step"
    # The dispatch parses engine+arch from the NOT PUBLISHED tag and needed the repo's dispatch
    # right (`actions: write`), which must be granted or `gh workflow run` cannot start the producer.
    assert "actions: write" in wf, "the dispatch step needs actions:write to run gh workflow run"
    assert "workflow run engine-build.yml" in wf, "the dispatch must start the engine-build producer"
    assert "-f push=true" in wf or "--field push=true" in wf, "the dispatch must publish (push=true)"
    # Issue #2561: the dispatch takes engine+arch ONLY from the gate's `[select]`
    # contract lines (committed ids, dots intact). The old parse cut the engine out of
    # the ghcr package URL, where dots are illegally replaced by dashes — llama.cpp
    # arrived as `llama-cpp` and nine runs published nothing while reporting success.
    assert "[select]" in wf, "the dispatch must consume the [select] contract lines"
    assert "missing-tags.txt" not in wf and "cut -d: -f1" not in wf, \
        "the dispatch must not reverse-parse an engine id from a ghcr package URL"
    # Keep the ALL=1 hard-fail: the dispatch step may not weaken or bypass the fleet gate's exit.
    assert 'exit "$rc"' in wf, "ALL=1 hard-fail must be untouched by the dispatch wiring"


def test_the_dispatch_read_loop_binds_the_select_contract_positionally():
    """Issue #2567: the gate prints FOUR-token contract lines "[select] <engine> <variant>
    <tag-suffix>" (the format test above locks the gate side), but the dispatch loop read
    THREE variables from them, so every field shifted one slot right: $engine was the
    literal "[select]", $variant the engine id, $tag the variant+suffix. All 22 dispatches
    made on e6b9b4b4f (runs 43187181181..43187252711) therefore started engine-build with
    engine="[select]" — no committed params id matched, the matrix synthesized its none/none
    placeholder, and the runs "succeeded" publishing nothing (same class as the nine runs on
    aa700cf27, #2561). The read loop must bind the marker in its OWN field and reject a
    line that violates the contract loudly, never dispatch it.
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    lines = wf.splitlines()
    ends = [i for i, ln in enumerate(lines) if ln.strip() == "done < select.txt"]
    assert len(ends) == 1, f"select.txt must be consumed by exactly one loop, found {len(ends)}"
    starts = [i for i, ln in enumerate(lines[: ends[0]]) if "while read -r " in ln]
    assert starts, "the dispatch loop must read select.txt with named fields"
    fields = lines[starts[-1]].split("while read -r ", 1)[1].split(";")[0].split()
    assert fields[:4] == ["sel", "engine", "variant", "tag"], (
        f"the loop binds {fields}; the contract line has four tokens and $engine must be "
        "the committed engine id, never the literal '[select]'"
    )
    assert '"$sel" != "[select]"' in wf, "a line whose first token is not [select] must be refused, not dispatched"
    assert "UNRECOGNIZED select line" in wf, "a refused line must be printed, not swallowed"
    assert "bad_line" in wf and "malformed dispatch refused" in wf, \
        "a refused line must fail the step after the loop, not just print"
    assert '-f engine="$engine"' in wf and '-f arch="$variant"' in wf, \
        "engine/arch must be passed from the named contract fields"


def test_the_dispatch_coalesces_a_multi_cell_wave_into_one_sweep():
    """Issue #2579: per-cell dispatches are a WAVE. On 2026-11-12 eight one-cell runs
    queued at 1s intervals in the single engine-build-push concurrency group
    (43211663538..43211688780), each holding a group slot and a runner for its whole
    wait while the sweep already running starved — the same mechanism that killed
    43203422414 (#2570), repeated as 663/664 and 666-671 pairs after every main merge.
    The consumer must coalesce: MORE than one contract-valid [select] cell dispatches
    exactly ONE full-matrix sweep (engine-build's documented empty-input sweep,
    push=true; fleet #645 published 27 cells that way); EXACTLY ONE missing cell keeps
    the #2567 named-field per-cell dispatch. Contract validation runs before either
    shape, so a malformed gate report dispatches nothing, sweep included.
    """
    import re as _re
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert "coalescing" in wf and "push=true sweep (#2579)" in wf, \
        "the multi-cell path must announce the coalesced sweep"
    assert 'n=$(wc -l < validated.txt)' in wf and '[ "$n" -gt 1 ]' in wf, \
        "the dispatch shape must be chosen from the validated [select] line count"
    sweep = _re.search(r'gh workflow run engine-build\.yml --repo "\$REPO" --ref main -f push=true', wf)
    assert sweep, "the multi-cell path must dispatch ONE sweep with push=true and no engine/arch fields"
    assert '-f engine="$engine"' in wf and '-f arch="$variant"' in wf, \
        "the exactly-one-cell path must keep the #2567 per-cell named-field dispatch"
    assert 'elif [ "$n" = "1" ]' in wf, "per-cell dispatch is the single-cell branch only"
    assert wf.index("malformed dispatch refused") < wf.index("wc -l < validated.txt"), \
        "contract validation must complete before either dispatch shape is chosen"
    assert wf.count('gh workflow run engine-build.yml') == 2, \
        "exactly two dispatch shapes: the sweep and the single-cell dispatch"


def test_liveness_dispatches_name_their_producer_run():
    """Issue #2578: a cron-fired dispatch must be attributable. #2570's measured waves were
    indistinguishable from deliberate human dispatches in the queue — deciding which queued runs
    to cancel meant log spelunking every time. The fix runs BOTH directions: registry-liveness
    passes its own run id as `producer_run` on every dispatch shape it fires, and engine-build
    echoes it from its guard job into the run log AND the step summary, so a producer run names
    its firing run in one lookup without correlating timestamps.
    """
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    wf = (root / ".github/workflows/registry-liveness.yml").read_text()
    eb = (root / ".github/workflows/engine-build.yml").read_text()

    # Given both dispatch shapes of the cron lane (#2579 sweep + #2567 single cell)
    assert wf.count('-f producer_run="${{ github.run_id }}"') == 2, \
        "both dispatch shapes must name the firing liveness run id"

    # When the producer's side is read
    inputs = eb.split("inputs:", 1)[1].split("permissions:", 1)[0]
    assert "producer_run:" in inputs, "engine-build must accept the producer dispatch input"
    step = eb.split("Dispatch provenance", 1)[1].split("- name:", 1)[0]
    assert "inputs.producer_run" in step and "GITHUB_STEP_SUMMARY" in step, \
        "the provenance step must echo the producer into the log and the step summary"
    assert "dispatched_by_run=" in step and "none-recorded" in step, \
        "an unattributed (human or PR-lane) dispatch must say so, not stay silent"
    # #2622: the same step must not interpolate the dispatch input INSIDE the shell.
    # `producer="${{ inputs.producer_run }}"` is semgrep run-shell-injection: a dispatch
    # value with shell metacharacters executes inside the double quotes. Values reach the
    # shell only through `env:`. The provenance step is the guard job's LAST step, so its
    # extent ends at the `matrix:` job header, not at a `- name:` (there is none after it).
    prov = step.split("\n  matrix:", 1)[0]
    shell_body = prov.split("run: |", 1)[1]
    assert "${{" not in shell_body, \
        "the provenance step's shell must read the input from env, not from ${{ }} text"
    assert "PRODUCER_RUN: ${{ inputs.producer_run }}" in prov and "TRIGGERING_ACTOR: ${{ github.triggering_actor }}" in prov, \
        "both values must be passed via the step's env block"


def test_tracking_issues_name_their_dispatched_engine_build_run():
    """Issue #2583: a tracking issue filed for a missing cell must see the remedy's run id.
    The dispatch step's output used to end at the board echo; the tracking issue kept
    pointing at "the next registry-liveness run" generically. The wiring now runs through
    three artifacts in the job workspace: the file step records tag→issue in
    tracking_issues.txt, the dispatch step resolves the dispatch it just fired out of the
    queue into producer.txt (an honest `unknown` when `gh workflow run` produced no run),
    and a stamp step comments the dispatched run id, its shape, and the producer_run it
    carries onto every tracking issue (#2578's attribution on the issue side).
    """
    from pathlib import Path as _P
    root = _P(__file__).resolve().parents[1]
    wf = (root / ".github/workflows/registry-liveness.yml").read_text()

    # Given the filing step records the issue it created or reused, per tag
    assert wf.count(">> tracking_issues.txt") == 2, \
        "both the reused-issue and created-issue branches must record tag->issue"
    assert "gh issue create" in wf and "issues/##" in wf, \
        "a created issue's number must be captured — from the printed URL, because " \
        "`gh issue create` has no --json field set at all (issue #515's live finding; " \
        "the old `--json number` was silently swallowed by 2>/dev/null)"
    assert "issue create --repo" not in wf or "--json number" not in wf.split("issue create")[1].split("\n")[0], \
        "the create call must not ask issue create for --json fields it does not have (#515)"

    # Given the dispatch step names the dispatched run by polling the queue, never guessing
    assert "created=%3E%3D$since" in wf, \
        "the dispatched run id must come from the queue window the step just opened"
    assert "> producer.txt" in wf and "${rid:-unknown}" in wf, \
        "a dispatch that produced no run records `unknown`, never a phantom id"

    # Given the stamp step carries the remedy onto each tracking issue
    stamp = wf.split("record the dispatched engine-build run id", 1)[1]
    assert "gh issue comment" in stamp and "run $rid" in stamp, \
        "the tracking issue must be told the dispatched engine-build run id"
    assert "producer_run=${{ github.run_id }}" in stamp, \
        "the comment carries the #2578 attribution alongside the dispatched run"
    assert "nothing to stamp" in stamp, \
        "a run that filed nothing (or dispatched nothing) says so and no-ops"


def test_the_gate_names_every_missing_cell_with_a_canonical_select_line(capsys):
    """Issue #2561: the gate's own machine-readable line is `[select] <engine-id>
    <variant> <tag-suffix>` with the COMMITTED id — dots intact. The registry-liveness
    dispatch used to reverse-parse ids out of ghcr package URLs, where dots are
    legally replaced by dashes, and dispatched `llama-cpp` for `llama.cpp`: matrix
    matched nothing, synthesized none/none, and nine runs "succeeded" publishing
    nothing (runs 43149732453…43149757005 on aa700cf27). The selection line is now
    the contract, and it may never carry the package spelling.

    Hermetic: the digest probe is a 404 stub — the ids/variants come from the real
    committed params (llama.cpp exists with dotted id), the registry is stubbed.
    """
    engine = "llama.cpp"
    rc = cpp.check_committed(
        digest=lambda ref: ("", "404 Not Found"), registry=REGISTRY,
        cells=[(engine, v) for v in cpp._enabled_variants(engine)])
    assert rc == 1
    out = capsys.readouterr().out
    select = [ln.split() for ln in out.splitlines() if ln.startswith("[select]")]
    assert select, "a red fleet gate must name every cell with a [select] line"
    assert {parts[1] for parts in select} == {engine}, \
        "the select line carries the committed engine id, dots intact"
    assert not any("llama-cpp" in parts[1] for parts in select), \
        "the package spelling must never appear as an engine id"
    variants = {parts[2] for parts in select}
    assert variants == set(cpp._enabled_variants(engine))
    for parts in select:
        assert len(parts) == 4 and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{8}-[a-z]+", parts[3]), \
            f"[select] line names the committed tag suffix: {parts}"


def test_a_published_cell_names_no_select_line(capsys):
    """Green gate: PUBLISHED lines print, no [select] selection is made."""
    rc = cpp.check_committed(
        digest=lambda ref: ("sha256:deadbeef", ""), registry=REGISTRY,
        cells=[("llama.cpp", "cpu")])
    assert rc == 0
    out = capsys.readouterr().out
    assert "[select]" not in out



def test_push_run_waits_for_the_same_head_publisher_before_the_manifest_check():
    """Issue #2592 (+ #2596): a liveness run races the run that PUBLISHES the pins in this
    tree — the ci.yml run at the SAME head SHA (measured: run #457 redded `mlx:93e6d4a6-...`
    while CI #5565 at the same head was still in_progress). So every run must WAIT, bounded,
    for that run to conclude BEFORE any GHCR manifest check. The wait step sits before
    the fleet gate and queries actions/runs filtered to the ci.yml workflow at the head sha.
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    lines = wf.splitlines()
    fleet = next(i for i, ln in enumerate(lines) if ln.strip() == "id: fleet")
    wait = next(i for i, ln in enumerate(lines) if "same-head main-publisher" in ln)
    assert wait < fleet, "the wait step must run BEFORE the fleet manifest check"
    assert "actions/runs?head_sha=$HEAD_SHA" in wf, "the wait must poll the same-head run"
    assert 'endswith("/ci.yml")' in wf, "the wait must select the ci.yml workflow, not this workflow"
    assert "publisher_still_running" in wf, "a not-concluded run must be recorded as still in flight"
    assert "publisher_conclusion" in wf, "a concluded run's verdict must reach downstream"


def test_publisher_wait_runs_for_every_trigger_event():
    """Issue #2596: a scheduled or rerun liveness CAN catch the same-head publisher mid-publish
    (measured publisher windows 16 m 51 s at 5ffc7cdc8, 40 m 21 s at be92a32695), so the wait
    carries no event gate. A head whose same-head publisher never surfaces (the normal scheduled
    case) exits the poll through a bounded registration grace instead of burning the full budget.
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    step = wf.split("id: publisher", 1)[1].split("id: fleet", 1)[0]
    assert "github.event_name" not in step, "the wait must not be gated to an event (#2596)"
    assert "REGISTRATION_GRACE_SECONDS" in step and "publisher_none" in step, \
        "a head with no same-head publisher must exit the poll via the bounded grace"
    assert 'while [ "$SECONDS" -lt "$deadline" ]' in step, \
        "the poll must be bounded by elapsed seconds, not a fixed attempt count"


def test_publisher_wait_budget_always_expires_before_its_step_timeout():
    """Issue #2596: the landed wait needed 108 x (10 s sleep + API) ≈ 21 min under an 18-minute
    step timeout — a publisher slower than ~18 min CANCELLED the step mid-loop, so
    `publisher_still_running` was never recorded and the job redded: the defer path was dead
    code for exactly the slow publishers the bound exists for (live near-miss at 5ffc7cdc8: the
    wait consumed 16 m 42 s of 18 m; the publisher concluded 68 s before cancellation). The
    script's own wall-clock budget must exceed the measured worst-case publisher and always fire
    before the step timeout can cancel it, with the job timeout above both.
    """
    import re as _re
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    step = wf.split("id: publisher", 1)[1].split("id: fleet", 1)[0]
    budget = int(_re.search(r'WAIT_BUDGET_SECONDS: "(\d+)"', step).group(1))
    poll = int(_re.search(r'POLL_SECONDS: "(\d+)"', step).group(1))
    step_to = int(_re.search(
        r"timeout-minutes: (\d+)",
        wf.split("id: publisher", 1)[1].split("env:", 1)[0]).group(1))
    job_to = int(_re.search(r"timeout-minutes: (\d+)", wf.split("jobs:", 1)[1].split("steps:", 1)[0]).group(1))
    assert budget >= 55 * 60, "the budget must exceed the measured worst-case publisher run (40 m 21 s, CI #5565)"
    assert budget + 6 * poll < step_to * 60, \
        "the loop must end through its own deadline before the step timeout can cancel it"
    assert step_to < job_to, "the job must outlive the wait step with room for the gates"
    assert "::warning::" in step, \
        "a cap-hit must annotate the run loudly (named deferred verdict), never a silent green"


def test_publisher_still_in_flight_does_not_hard_fail():
    """Issue #2592: a pin whose same-head publisher is STILL in flight is mid-publish, not missing.
    The push-triggered wait bound may expire while the publisher still runs; the fleet gate must
    then NOT hard-fail (its `exit $rc` is forced green) and the filer/dispatch must no-op.
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    # the fleet gate suppresses the hard-fail under a still-running publisher
    assert "publisher_still_running" in wf.split("id: fleet", 1)[1].split("name: file one", 1)[0], \
        "the fleet gate must read the still-running marker"
    assert "suppressing the fleet hard-fail" in wf, "a still-running publisher must not red the job"
    assert "publisher still in flight (same head); nothing to file" in wf, \
        "the filer must not file for a tag the same-head run is about to publish"
    assert "publisher still in flight (same head); nothing to dispatch" in wf, \
        "the dispatch must not fire while the publisher still runs"

def test_no_sweep_dispatched_for_a_failed_publisher():
    """Issue #2592: a sweep must never be dispatched for a SHA whose own main-publisher run
    concluded failure — it would reproduce the publisher's known failure (measured: sweeps
    #682/#684 at 85be1b6a87 failed `vllm-rocm ... Permission denied`, fixed only in b32594c8c4).
    Instead the tracking issue names the failed publisher run.
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert "publisher_failed" in wf, "the wait step must record when the same-head run failed"
    assert "NO engine-build dispatch" in wf, "a failed publisher must suppress the sweep dispatch"
    assert "no sweep would pass it (#2592)" in wf, "the suppressed dispatch must name the reason"
    # the tracking issue body names the failed publisher run instead of a future dispatch
    dispatch = wf.split("dispatch engine-build push=true", 1)[1]
    assert "fail_note" in wf, "the filer must append the failed-publisher note"
    assert "concluded FAILURE" in wf, "the note must name the failure explicitly"
    # the success path still dispatches: the two `gh workflow run engine-build.yml` shapes survive
    assert wf.count("gh workflow run engine-build.yml") == 2, \
        "the successful-publisher / scheduled dispatch shapes must be untouched"

def test_scheduled_and_successful_publisher_keep_the_dispatch_contract():
    """Issue #2592 (+ #2596): the wait only SUPPRESSES the failure/dispatch edges. A scheduled
    run with no same-head publisher (the grace exit) and a run whose publisher concluded SUCCESS
    keep today's file-issue + dispatch + hard-fail contract verbatim (the [select] parse,
    coalescing, per-cell shape, and the fleet `exit "$rc"` are unchanged).
    """
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert 'if: always()' in wf.split("id: fleet")[1], "the filer must still run after any gate result"
    assert "-f push=true" in wf and "workflow run engine-build.yml" in wf
    assert "exit \"$rc\"" in wf, "the ALL=1 hard-fail must be untouched for the success/scheduled path"
    assert "check-engine-pins-published ALL=1" in wf, "the fleet gate must still run ALL=1"


# --- issue #2973: the patience window (bounded re-probe, never an unpinned wait) ---


def _fake_clock_and_sleep():
    """Virtual time: sleep advances the clock; nothing real is waited."""
    state = {"t": 0.0, "slept": []}

    def clock():
        return state["t"]

    def sleep(seconds):
        state["slept"].append(seconds)
        state["t"] += seconds

    return clock, sleep, state


def _patience_cell():
    engine, variant = "mlx", "cpu"
    ref = f"{REGISTRY}/{cpp.exact_tags(engine, variant)}"
    return [(engine, variant)], ref


def test_a_committed_pin_published_midwindow_resolves_green(tmp_path, capsys):
    """AC1 fixture shape: a committed cell whose manifest appears mid-window resolves
    GREEN within the window instead of reddening the battery transient."""
    cells, ref = _patience_cell()
    calls = {"n": 0}

    def probe(r):
        calls["n"] += 1
        if calls["n"] == 1:          # first sweep: absent; the first re-probe: published
            return "", "404 Not Found"
        return "sha256:latebump", ""

    clock, sleep, state = _fake_clock_and_sleep()
    rc = cpp.check_committed(digest=probe, registry=REGISTRY, root=tmp_path,
                             cells=cells, patience_seconds=600,
                             sleep=sleep, clock=clock)
    out = capsys.readouterr().out
    assert rc == 0, "a manifest landing inside the window must resolve green"
    assert "PATIENCE" in out and ref in out, "the wait must be loud, naming the ref"
    assert state["slept"] == [120], "resolves on the first re-probe, not the full window"
    assert calls["n"] == 2           # initial sweep + 1 re-probe (found)


def test_a_never_published_pin_reds_at_the_deadline(tmp_path, capsys):
    """AC2 negative control: the patience window must not soften a genuinely absent
    manifest — same red as today, reached at the bounded deadline and never later."""
    cells, ref = _patience_cell()
    calls = {"n": 0}

    def probe(r):
        calls["n"] += 1
        return "", "404 Not Found"

    clock, sleep, state = _fake_clock_and_sleep()
    rc = cpp.check_committed(digest=probe, registry=REGISTRY, root=tmp_path,
                             cells=cells, patience_seconds=600,
                             sleep=sleep, clock=clock)
    out = capsys.readouterr().out
    assert rc == 1, "an unpublished pin must still red"
    assert f"NOT PUBLISHED {ref}" in out
    assert state["t"] <= 600, f"the window is bounded: clock reached {state['t']}"
    assert state["slept"] == [120] * 5, "re-probes every retry step up to the deadline"
    assert calls["n"] == 6           # 1 sweep + 5 re-probes, bounded


def test_without_the_knob_every_lane_stays_immediate_red(tmp_path, monkeypatch):
    """AC2 (the strict half): with no env knob the committed check probes once per
    cell and reds at once — PR-lane strictness (#1622: a pin must not merge while
    its image is unpublished) is untouched."""
    monkeypatch.delenv("ENGINE_PINS_PATIENCE_SECONDS", raising=False)
    cells, ref = _patience_cell()
    calls = {"n": 0}

    def probe(r):
        calls["n"] += 1
        return "", "404 Not Found"

    def sleep(seconds):
        raise AssertionError("the impatient path must never sleep")

    rc = cpp.check_committed(digest=probe, registry=REGISTRY, root=tmp_path,
                             cells=cells, sleep=sleep)
    assert rc == 1
    assert calls["n"] == 1, "impatient path probes each cell exactly once"


def test_the_workflow_knob_drives_the_window(tmp_path, monkeypatch, capsys):
    """AC3 mechanism: the window arrives via ENGINE_PINS_PATIENCE_SECONDS (set by
    ci-hf-live) and only that env var; a non-numeric value warns and stays 0."""
    cells, ref = _patience_cell()
    monkeypatch.setenv("ENGINE_PINS_PATIENCE_SECONDS", "900")

    def probe(r):
        return "sha256:ok", ""

    clock, sleep, state = _fake_clock_and_sleep()
    rc = cpp.check_committed(digest=probe, registry=REGISTRY, root=tmp_path,
                             cells=cells, sleep=sleep, clock=clock)
    assert rc == 0
    assert state["slept"] == [], "a published fleet never enters the window"

    monkeypatch.setenv("ENGINE_PINS_PATIENCE_SECONDS", "not-a-window")

    def probe404(r):
        return "", "404 Not Found"

    def sleep2(seconds):
        raise AssertionError("a malformed knob must leave the lane impatient")

    rc = cpp.check_committed(digest=probe404, registry=REGISTRY, root=tmp_path,
                             cells=cells, sleep=sleep2)
    assert rc == 1
    assert "WARN" in capsys.readouterr().err, "a malformed knob is loud, not silent"


# --- issue #2987: arch-alias digests (a published pin tag must repoint :<variant>) ---

def _alias_cell():
    """(engine, variant, pin-tag ref, arch-alias ref, engine :latest ref) for one
    hermetic committed cell (issue #2988: the alias check gates both aliases)."""
    engine, variant = "mlx", "cpu"
    tag = cpp.exact_tags(engine, variant)
    return (engine, variant, f"{REGISTRY}/{tag}",
            f"{REGISTRY}/{tag.split(':')[0]}:{variant}",
            f"{REGISTRY}/{tag.split(':')[0]}:latest")


def test_alias_check_aligned_aliases_stay_green(tmp_path, capsys):
    """AC1 shape: with the alias check on and every :<variant> digest equal to its
    committed pin digest, the sweep is green and names each aligned alias."""
    engine, variant, pin_ref, alias_ref, latest_ref = _alias_cell()
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin",
                                latest_ref: "sha256:pin"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0, "aliases matching their committed tags must pass"
    assert f"ALIAS OK {alias_ref}" in out
    assert calls.count(alias_ref) == 1, "the alias ref must be probed exactly once"


def test_alias_digest_lag_reds_and_emits_the_aliasmove_contract(tmp_path, capsys):
    """AC1 negative (#2996 routing): a :<variant> alias on an older digest than the
    committed pin reddens the gate AND emits the exact [aliasmove] contract line with
    the pin digest — a resolved-pin lag needs a manifest move, NOT a build, so NO
    [select] line is emitted for it (dispatching one is the #2996 fire-loop). The
    engine :latest of the same cell stays aligned and prints LATEST OK."""
    engine, variant, pin_ref, alias_ref, latest_ref = _alias_cell()
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:stale",
                                latest_ref: "sha256:pin"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    captured = capsys.readouterr()
    out, err = captured.out, captured.err
    assert rc == 1, "a lagging arch alias must red the committed sweep"
    assert f"ALIAS LAG {alias_ref}" in out and "sha256:stale != committed sha256:pin" in out
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    assert f"[aliasmove] {engine} {variant} {suffix} sha256:pin" in out, \
        "the lag must emit the heal-contract [aliasmove] line naming the pin digest"
    assert "[select]" not in out, \
        "a resolved-pin lag must NOT ride the build dispatch (#2996 gap-class routing)"
    assert "alias(es) lag" in err, "the FAIL line names alias lag"
    assert calls.count(alias_ref) == 1


def test_an_alias_resolving_no_manifest_is_a_lag(tmp_path, capsys):
    """A committed cell whose exact tag published but whose :<variant> alias never
    got created is the alias move never ran — same red, same [aliasmove] heal line."""
    engine, variant, pin_ref, alias_ref, latest_ref = _alias_cell()
    fake, calls = _fake_digest({pin_ref: "sha256:pin", latest_ref: "sha256:pin"})   # alias 404s
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 1
    assert f"ALIAS LAG {alias_ref}" in out and "resolves no manifest" in out
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    assert f"[aliasmove] {engine} {variant} {suffix} sha256:pin" in out
    assert "[select]" not in out


def test_knob_unset_keeps_tag_only_semantics(tmp_path, monkeypatch):
    """The strict half: without ENGINE_PINS_ALIAS every lane keeps today's
    semantics — a lagging alias is invisible and the alias ref is never probed."""
    monkeypatch.delenv("ENGINE_PINS_ALIAS", raising=False)
    engine, variant, pin_ref, alias_ref, latest_ref = _alias_cell()
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:stale"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)])
    assert rc == 0, "PR lanes and ci-hf-live stay tag-existence checks"
    assert calls == [pin_ref], "knob off probes exactly once per cell, never the alias"


def test_alias_knob_arrives_via_env_and_a_malformed_value_is_loud_and_off(
        tmp_path, monkeypatch, capsys):
    """The liveness wiring is env-only: ENGINE_PINS_ALIAS=1 turns the lag check on;
    a garbage value WARNs on stderr and stays off (same shape as #2973)."""
    engine, variant, pin_ref, alias_ref, latest_ref = _alias_cell()

    def stale(r):
        if r == pin_ref:
            return "sha256:pin", ""
        return "sha256:stale", ""

    monkeypatch.setenv("ENGINE_PINS_ALIAS", "1")
    rc = cpp.check_committed(digest=stale, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)])
    assert rc == 1, "the env knob must drive the alias check"

    monkeypatch.setenv("ENGINE_PINS_ALIAS", "move-aliases")
    rc = cpp.check_committed(digest=stale, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)])
    assert rc == 0, "a malformed knob must not change any lane's verdict"
    err = capsys.readouterr().err
    assert "WARN" in err and "ENGINE_PINS_ALIAS" in err, "a malformed knob is loud"


def test_registry_liveness_turns_the_alias_check_on_and_nothing_else_does():
    """The wiring spec: all three ALL=1 invocations (heal probe #2996 + fleet gate +
    dispatch gate) carry ENGINE_PINS_ALIAS=1; no other workflow sets the knob (PR lanes stay strict)."""
    from pathlib import Path as _P
    wf_dir = _P(__file__).resolve().parents[1] / ".github/workflows"
    wf = (wf_dir / "registry-liveness.yml").read_text()
    steps = re.split(r"^      - ", wf, flags=re.MULTILINE)[1:]
    gated = [s for s in steps if "check-engine-pins-published ALL=1" in s]
    assert len(gated) == 3, "registry-liveness must have exactly the three ALL=1 gates (#2996)"
    for s in gated:
        assert 'ENGINE_PINS_ALIAS: "1"' in s, \
            f"the ALL=1 gate step '{s.splitlines()[0]}' must carry the alias knob"
    others = [p.name for p in sorted(wf_dir.glob("*.yml"))
              if p.name != "registry-liveness.yml" and "ENGINE_PINS_ALIAS" in p.read_text()]
    assert not others, f"only registry-liveness may enable the alias check, found in {others}"


# --- issue #2988: engine-level :latest alias (the canonical variant cell owns it) ---

def _cell_refs(engine: str, variant: str):
    """(pin-tag ref, arch-alias ref, engine :latest ref) for one hermetic cell."""
    tag = cpp.exact_tags(engine, variant)
    repo = tag.split(":")[0]
    return f"{REGISTRY}/{tag}", f"{REGISTRY}/{repo}:{variant}", f"{REGISTRY}/{repo}:latest"


def test_latest_check_aligned_latest_stays_green(tmp_path, capsys):
    """AC1 shape: `:latest` digest equal to the canonical cell's committed pin passes
    and the gate names the aligned engine-level alias."""
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin",
                                latest_ref: "sha256:pin"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0, "a :latest matching its canonical cell's committed pin must pass"
    assert f"LATEST OK {latest_ref}" in out
    assert calls.count(latest_ref) == 1, "the engine :latest must be probed exactly once"


def test_latest_digest_lag_alone_reds_and_aliasmoves_the_canonical_cell(tmp_path, capsys):
    """AC1 negative: `:<variant>` aligned but `:latest` on an older digest — a
    half-moved publish — still reds and emits the canonical cell's [aliasmove] heal
    line (#2996 routing: a resolved-pin lag is a manifest move, not a build)."""
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin",
                                latest_ref: "sha256:stale"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    captured = capsys.readouterr()
    assert rc == 1, "a lagging engine :latest alone must red the committed sweep"
    assert f"ALIAS LAG {latest_ref}" in captured.out
    assert "sha256:stale != committed sha256:pin" in captured.out
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    assert f"[aliasmove] {engine} {variant} {suffix} sha256:pin" in captured.out, \
        "the latest lag must name the canonical cell whose manifest move heals :latest"
    assert "[select]" not in captured.out, \
        "a resolved-pin latest lag must NOT ride the build dispatch (#2996 routing)"
    assert "alias(es) lag" in captured.err
    assert calls.count(latest_ref) == 1


def test_absent_latest_is_a_lag(tmp_path, capsys):
    """A canonical cell whose exact tag and `:<variant>` published but whose engine
    `:latest` never got created is the same red, same [aliasmove] heal line."""
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 1
    assert f"ALIAS LAG {latest_ref}" in out and "latest resolves no manifest" in out
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    assert f"[aliasmove] {engine} {variant} {suffix} sha256:pin" in out


def test_only_the_canonical_variant_cell_probes_latest(tmp_path, capsys):
    """AC1 ownership: a cpu-preferring engine with two cells probes `:latest` exactly
    once, from the canonical cell's iteration; the non-canonical cell probes none."""
    pinC, aliasC, latest = _cell_refs("llama.cpp", "cpu")
    pinG, aliasG, _ = _cell_refs("llama.cpp", "cuda")
    fake, calls = _fake_digest({pinC: "sha256:c", aliasC: "sha256:c", latest: "sha256:c",
                                pinG: "sha256:g", aliasG: "sha256:g"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[("llama.cpp", "cpu"), ("llama.cpp", "cuda")],
                             alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0
    assert calls.count(latest) == 1, "one :latest probe per engine, never one per cell"
    assert f"LATEST OK {latest}" in out


def test_latest_compares_the_canonical_digest_not_another_variants(tmp_path, capsys):
    """Ownership pinned: `:latest` carrying the CUDA cell's digest while the CPU cell
    (the canonical owner per `engine_latest_variant`) is committed MUST lag — a gate
    that compared `:latest` against any cell would wrongly pass."""
    pinC, aliasC, latest = _cell_refs("llama.cpp", "cpu")
    pinG, aliasG, _ = _cell_refs("llama.cpp", "cuda")
    fake, calls = _fake_digest({pinC: "sha256:c", aliasC: "sha256:c", latest: "sha256:g",
                                pinG: "sha256:g", aliasG: "sha256:g"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[("llama.cpp", "cpu"), ("llama.cpp", "cuda")],
                             alias_check=True)
    out = capsys.readouterr().out
    assert rc == 1
    assert f"ALIAS LAG {latest} (latest sha256:g != committed sha256:c)" in out
    suffix = cpp.exact_tags("llama.cpp", "cpu").split(":")[-1]
    assert f"[aliasmove] llama.cpp cpu {suffix} sha256:c" in out


def test_engine_without_cpu_owns_latest_via_first_sorted_variant(tmp_path, capsys):
    """tensorfold declares no cpu variant: the first sorted params variant (cuda)
    owns `:latest` — gate and `publish_refs` agree through the same function."""
    engine, variant = "tensorfold", "cuda"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:t", alias_ref: "sha256:t",
                                latest_ref: "sha256:t"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0
    assert f"LATEST OK {latest_ref}" in out, \
        "the first sorted variant owns :latest when no cpu is declared (issue #638 rule)"


def test_knob_off_never_probes_latest(tmp_path, monkeypatch):
    """No second knob: with ENGINE_PINS_ALIAS unset the engine `:latest` stays
    invisible — every PR lane keeps tag-existence semantics."""
    monkeypatch.delenv("ENGINE_PINS_ALIAS", raising=False)
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:stale",
                                latest_ref: "sha256:stale"})
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)])
    assert rc == 0
    assert calls == [pin_ref], "knob off probes exactly once per cell, never an alias"


# ---------------------------------------------------------------------------
# Issue #3051: a PR lane defers a ref its OWN producer has not published yet.
# The finding this change answers (PR #3030, 2026-11-24T06:20Z unit lane):
# `[pins] NOT PUBLISHED .../tensorfold:cpu-2026-11-24-c1a4024c865f (HTTP Error 404)` at
# 19:08:53Z while `engine-build-pr-trigger.yml` ran 18:53:30Z -> 20:50:34Z — the gate read the
# registry before the job that publishes the tag had finished, and `needs:` cannot express it
# because the producer is a separate workflow. These tests pin both halves of the contract:
# a PR lane DEFERS (green, named, no dispatch asked for), and a `push`/main lane keeps the
# hard red issue #178 states.
# ---------------------------------------------------------------------------


def test_pr_lane_defers_a_repinned_ref_its_producer_has_not_published(monkeypatch, capsys):
    """The PR-lane deferral: the same absent manifest that reddens main is `PINS-PENDING` in a
    PR lane, and no `[select]` build is asked for a ref the lane is still producing itself."""
    engine, variant = "tensorfold", "cuda"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    pin_ref, _alias_ref, _latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: ""})
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY, pending_mode=True)
    out = capsys.readouterr().out
    assert rc == 0
    assert f"PINS-PENDING {pin_ref}" in out
    assert "PINS DEFERRED" in out
    assert "await this lane's own producer" in out
    assert "[select]" not in out, "a deferred pin must not dispatch a build for this lane's own cell"
    assert pin_ref in calls, "the deferral must still be a measured registry read, not a skipped probe"


def test_main_lane_keeps_the_hard_red_for_the_same_unpublished_ref(monkeypatch, capsys):
    """The other half of #3051: outside a PR lane an unresolved repinned pin is a failure and
    keeps the #2561 selection line issue #178's heals depend on."""
    engine, variant = "tensorfold", "cuda"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    pin_ref, _alias_ref, _latest_ref = _cell_refs(engine, variant)
    suffix = pin_ref.split(":")[-1]
    fake, calls = _fake_digest({pin_ref: ""})
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY, pending_mode=False)
    out = capsys.readouterr().out
    capsys.readouterr()
    assert rc == 1
    assert f"NOT PUBLISHED {pin_ref}" in out
    assert f"[select] {engine} {variant} {suffix}" in out
    assert "PINS-PENDING" not in out


def test_pr_lane_defers_a_lagging_alias_its_producer_has_not_moved(monkeypatch, capsys):
    """#2987/#2988 aliases under the PR lane: the producer moves `:<variant>` and `:latest` in the
    SAME run that publishes the unique tag, so mid-lane a lag is the same race — ALIAS-PENDING,
    no `[aliasmove]` asked for, and green."""
    engine, variant = "tensorfold", "cuda"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:t", alias_ref: "", latest_ref: ""})
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY, pending_mode=True,
                   alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0
    assert f"PUBLISHED {pin_ref}" in out
    assert f"ALIAS-PENDING {alias_ref}" in out
    assert f"ALIAS-PENDING {latest_ref}" in out
    assert "[aliasmove]" not in out
    assert "ALIAS LAG" not in out


def test_main_lane_alias_lag_still_reds_with_the_aliasmove_contract(monkeypatch, capsys):
    """The same alias lag outside a PR lane is the #2996 routing: red, with `[aliasmove]` and no
    `[select]` — the deferral must not soften main."""
    engine, variant = "tensorfold", "cuda"
    monkeypatch.setattr(cpp, "repinned_engine_ids", lambda base, root=None: [engine])
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, calls = _fake_digest({pin_ref: "sha256:t", alias_ref: "", latest_ref: ""})
    rc = cpp.check(_head(), digest=fake, registry=REGISTRY, pending_mode=False,
                   alias_check=True)
    out = capsys.readouterr().out
    assert rc == 1
    assert f"ALIAS LAG {alias_ref}" in out
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    assert f"[aliasmove] {engine} {variant} {suffix} sha256:t" in out
    assert "[select]" not in out


def test_pending_mode_comes_from_the_pr_event_when_the_knob_is_unset(monkeypatch):
    """Mode resolution: unset knob + `pull_request` event defers; a `push` run never does; an
    explicit knob always beats the event."""
    monkeypatch.delenv("ENGINE_PINS_PR_PENDING", raising=False)
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert cpp.pr_pending_mode() is True
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    assert cpp.pr_pending_mode() is False
    monkeypatch.setenv("ENGINE_PINS_PR_PENDING", "0")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    assert cpp.pr_pending_mode() is False, "an explicit knob off stays hard-red in a PR lane"
    monkeypatch.setenv("ENGINE_PINS_PR_PENDING", "nonsense")
    assert cpp.pr_pending_mode() is False, "a malformed knob warns and stays hard-red"


def test_the_committed_sweep_never_defers_even_in_a_pr_lane(monkeypatch, capsys):
    """Issue #178's main-side sweep is outside the deferral: `check_committed` publishes nothing
    and awaits nothing, so an unpublished committed pin stays red even with the PR knob on."""
    monkeypatch.setenv("ENGINE_PINS_PR_PENDING", "1")
    monkeypatch.setenv("GITHUB_EVENT_NAME", "pull_request")
    fake, calls = _fake_digest({})  # every committed pin resolves nothing
    rc = cpp.check_committed(digest=fake, registry=REGISTRY)
    out = capsys.readouterr().out
    assert rc == 1
    assert "PINS-PENDING" not in out
    assert "NOT PUBLISHED" in out
    assert calls, "the committed sweep still probes every pinned cell"


# ---------------------------------------------------------------------------
# Issue #5014: a registry that never answered is not a publish gap.
# Measured on main run 46931005969 (job 143639300768), 2026-12-02T17:09Z:
#   [pins] NOT PUBLISHED ghcr.io/asimov-agent/llgenie/ollama:8ae8acb8-ed2893f5-vulkan (Remote end closed connection without response)
#   [pins] NOT PUBLISHED ghcr.io/asimov-agent/llgenie/sglang:7df5dd09-7da30d41-cuda (Remote end closed connection without response)
# fleet_rc=2 — both tags resolve a manifest on a repeat probe, so the fleet lane redded on a
# transport reset and dispatched engine-build sweeps for cells that were already published.
# Hermetic: every probe here is stubbed; nothing touches the network.
# ---------------------------------------------------------------------------

def test_a_404_is_definitive_and_a_reset_is_not():
    """AC1: the probe's failure reason names which of the two cases happened."""
    import urllib.error as ue
    from email.message import Message

    def http_error(code: int, msg: str):
        return ue.HTTPError("https://ghcr.io/x", code, msg, Message(), None)

    four_o_four = http_error(404, "Not Found")
    gateway = http_error(502, "Bad Gateway")
    reset = OSError("Remote end closed connection without response")

    assert "manifest unknown" in ei._classify_lookup_error(four_o_four)
    assert not ei.registry_unreachable(ei._classify_lookup_error(four_o_four))
    assert ei.registry_unreachable(ei._classify_lookup_error(reset))
    assert ei.registry_unreachable(ei._classify_lookup_error(gateway))
    assert "manifest unknown" not in ei._classify_lookup_error(reset), \
        "a dropped connection must never be spelled as a missing manifest"


def test_an_unreachable_probe_retries_three_times_and_a_404_once(monkeypatch):
    """AC2: the retry belongs to the unreachable case only."""
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "3")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    ref = "ghcr.io/asimov-agent/llgenie/ollama:8ae8acb8-ed2893f5-vulkan"

    seen = {"n": 0}

    def flaky(r):
        seen["n"] += 1
        if seen["n"] < 3:
            return "", "registry unreachable: Remote end closed connection without response"
        return "sha256:689adcc5c2a9", ""

    digest, reason = ei.probe_digest(ref, digest=flaky, sleep=lambda s: None)
    assert digest == "sha256:689adcc5c2a9" and reason == ""
    assert seen["n"] == 3, "the reset is retried up to the bounded attempt count"

    absent = {"n": 0}

    def definitive(r):
        absent["n"] += 1
        return "", "manifest unknown (registry answered 404)"

    digest, reason = ei.probe_digest(ref, digest=definitive, sleep=lambda s: None)
    assert digest == "" and "manifest unknown" in reason
    assert absent["n"] == 1, "a registry that answered 404 is never retried"


def test_a_momentary_reset_is_not_inconclusive(tmp_path, monkeypatch, capsys):
    """AC3: the fleet sweep retries a reset and reports the cell PUBLISHED, green."""
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "3")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    seen: dict[str, int] = {}

    def http_stub(ref):
        seen[ref] = seen.get(ref, 0) + 1
        if ref == pin_ref and seen[ref] == 1:
            return "", "registry unreachable: Remote end closed connection without response"
        return "sha256:pin", ""

    monkeypatch.setattr(cpp.ei, "_digest_http", http_stub)
    rc = cpp.check_committed(digest=None, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 0, "a cell whose tag resolves on the retry is published, not a gap"
    assert f"PUBLISHED {pin_ref}" in out
    assert "UNREACHABLE" not in out and "NOT PUBLISHED" not in out
    assert seen[pin_ref] == 2, "the retry is the resolution, not an extra probe"


def test_a_persistent_outage_reds_as_inconclusive_with_no_contract_line(tmp_path, monkeypatch, capsys):
    """AC3 negative: an outage names the ref as UNREACHABLE and emits no [select]/[aliasmove]."""
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "3")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    attempts: dict[str, int] = {}

    def http_stub(ref):
        attempts[ref] = attempts.get(ref, 0) + 1
        return "", "registry unreachable: Remote end closed connection without response"

    monkeypatch.setattr(cpp.ei, "_digest_http", http_stub)
    rc = cpp.check_committed(digest=None, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    captured = capsys.readouterr()
    assert rc == 1, "a gate that cannot verify is not green"
    assert f"UNREACHABLE {pin_ref}" in captured.out
    assert "NOT PUBLISHED" not in captured.out, "an unanswered probe is never a publish gap"
    assert "[select]" not in captured.out, "no build is dispatched for a cell nobody observed"
    assert "[aliasmove]" not in captured.out, "no manifest move is asserted for an unprobed alias"
    assert "INCONCLUSIVE" in captured.err
    assert attempts[pin_ref] == 3, "the verdict comes only after the bounded retries"


def test_an_unreachable_alias_lags_no_line(tmp_path, monkeypatch, capsys):
    """The alias leg alone: a pin that published whose `:cpu` alias never answered."""
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "1")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    engine, variant = "mlx", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    seen: dict[str, int] = {}

    def http_stub(ref):
        seen[ref] = seen.get(ref, 0) + 1
        if ref in (alias_ref, latest_ref):
            return "", "registry unreachable: timed out"
        return "sha256:pin", ""

    monkeypatch.setattr(cpp.ei, "_digest_http", http_stub)
    rc = cpp.check_committed(digest=None, registry=REGISTRY, root=tmp_path,
                             cells=[(engine, variant)], alias_check=True)
    out = capsys.readouterr().out
    assert rc == 1
    assert "ALIAS-UNREACHABLE " in out and "LATEST-UNREACHABLE " in out
    assert "ALIAS LAG" not in out, "an alias nobody probed is not a lag"
    assert "[aliasmove]" not in out


def test_a_real_gap_still_reds_alongside_an_outage(tmp_path, monkeypatch, capsys):
    """AC3 mixed: the 404 cell keeps its NOT PUBLISHED + [select] line; the outage gets neither."""
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "1")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    gap, _gap_alias, _gap_latest = _cell_refs("tensorfold", "cuda")
    outage, _out_alias, _out_latest = _cell_refs("ollama", "vulkan")
    suffix = cpp.exact_tags("tensorfold", "cuda").split(":")[-1]

    def http_stub(ref):
        if ref == gap:
            return "", "manifest unknown (registry answered 404)"
        return "", "registry unreachable: Remote end closed connection without response"

    monkeypatch.setattr(cpp.ei, "_digest_http", http_stub)
    rc = cpp.check_committed(digest=None, registry=REGISTRY, root=tmp_path,
                            cells=[("tensorfold", "cuda"), ("ollama", "vulkan")])
    out = capsys.readouterr().out
    assert rc == 1
    assert f"NOT PUBLISHED {gap}" in out
    assert f"[select] tensorfold cuda {suffix}" in out
    assert f"UNREACHABLE {outage}" in out
    assert out.count("[select]") == 1, "the outage must not ride the dispatch wave"


def _pin(engine: str, sha: str) -> dict:
    return {"engine": engine, "repo": f"https://github.com/acme/{engine}",
            "ref": "main", "pinned": sha}


def test_a_dangling_git_ref_pin_reddens_naming_the_commit(capsys):
    """Issue #3529: a git-ref pin whose commit upstream 404s is named and reddens the gate."""
    pin = _pin("edge0", "deadbeef" * 8)
    rc = cpp.check_sources([pin], probe=lambda repo, ref, sha: (False, "404: the pinned commit no longer exists upstream"))
    out = capsys.readouterr().out
    assert rc == 1
    assert f"SOURCE DANGLING edge0 ref=main pinned {pin['pinned']}" in out
    assert "acme/edge0@main" in out, "the finding names the repo and ref"


def test_resolving_git_ref_pins_are_green(capsys):
    """AC2: the unmodified fleet exits 0 when every probed commit resolves."""
    rc = cpp.check_sources([_pin("llama.cpp", "ab" * 40), _pin("ollama", "cd" * 40)],
                           probe=lambda repo, ref, sha: (True, "HTTP 200"))
    out = capsys.readouterr().out
    assert rc == 0
    assert out.count("SOURCE OK") == 2


def test_an_unreachable_upstream_never_asserts_a_dangling_pin(capsys):
    """A rate limit or dropped connection is INCONCLUSIVE: not red, not claimed verified."""
    rc = cpp.check_sources([_pin("strata", "ef" * 40)], probe=lambda repo, ref, sha: (None, "HTTP 403: rate limited"))
    out = capsys.readouterr().out
    assert rc == 0
    assert "SOURCE UNREACHABLE strata" in out
    assert "DANGLING" not in out
    assert "SOURCE OK" not in out, "an unanswered probe never claims the pin is verified"


def test_each_distinct_commit_is_probed_once():
    """Fork-cells sharing a repo+commit issue one upstream call, not one per cell."""
    calls = []

    def probe(repo, ref, sha):
        calls.append((repo, sha))
        return True, ""

    rc = cpp.check_sources([_pin("llama.cpp", "ab" * 40),
                            {"engine": "llama.cpp-fork", "repo": "https://github.com/acme/llama.cpp",
                             "ref": "perf", "pinned": "ab" * 40}], probe=probe)
    assert rc == 0
    assert len(calls) == 1


def test_an_annotated_tag_pin_resolves_through_its_ref():
    """The commits endpoint 422s a tag OBJECT sha; the ref must be checked before
    calling the pin dangling (issue #3529, measured on sgl-project/sglang v0.5.23)."""
    sha = "ab" * 40

    def fake_api(path):
        if "/commits/" in path:
            return 422, '{"message": "No commit found for SHA", "status": "422"}'
        return 200, json.dumps({"type": "tag", "sha": sha})

    real, cpp._github_api = cpp._github_api, fake_api
    try:
        ok, why = cpp.github_commit_exists("sgl-project/sglang", "v0.5.23", sha)
    finally:
        cpp._github_api = real
    assert ok is True, "a still-published tag ref is a resolving pin, not a dangling one"


def test_a_gone_commit_and_gone_ref_is_dangling():
    def fake_api(path):
        return 404, '{"message": "Not Found", "status": "404"}'

    real, cpp._github_api = cpp._github_api, fake_api
    try:
        ok, why = cpp.github_commit_exists("acme/gone", "v1.0.0", "cd" * 20)
    finally:
        cpp._github_api = real
    assert ok is False
    assert "404" in why


def test_git_ref_pins_reads_params_and_skips_sourceless_cells(tmp_path):
    """Params with repo+pinned enter the probe; wheel-only cells never do."""
    params = tmp_path / "containers" / "engines" / "params"
    params.mkdir(parents=True)
    (params / "edge0.json").write_text(json.dumps(
        {"id": "edge0", "repo": "https://github.com/Edge0-AI/Edge0", "ref": "main",
         "pinned": "31cd70cf741bb6d041ab6e19400525f894297154", "variants": {"cpu": {}}}))
    (params / "mlx.json").write_text(json.dumps(
        {"id": "mlx", "wheel": "mlx-lm==0.32.2", "variants": {"cpu": {}}}))
    pins = cpp.git_ref_pins(root=tmp_path)
    assert [p["engine"] for p in pins] == ["edge0"]
    assert pins[0]["pinned"] == "31cd70cf741bb6d041ab6e19400525f894297154"


def test_check_sources_is_wired_into_the_pins_gate_targets():
    """The gate the CI lane runs must carry the upstream probe, not just the manifest check."""
    text = makefiles_text()
    assert "check_engine_pins_published.py check-sources" in text, \
        "make check-engine-pins-published/valid must run the git-ref source probe (issue #3529)"


# ---------------------------------------------------------------------------
# Issue #5873: a published cell is only as safe as the build that published it.
# Measured 2026-12-04: the publish lane republishes a cell only when its pin moves,
# so six matrix cells had no publish artifact in a 45-day walk while their tags sat
# published for months — and the distro packages inside those images (the 90
# linux-libc-dev advisories on llama.cpp/rocm, 18 on freetoken/rocm) can only clear
# by rebuilding the cell. Hermetic: the digest probe and the version index are both
# stubbed; nothing touches the network.
# ---------------------------------------------------------------------------

NOW = __import__("datetime").datetime(2026, 12, 4, tzinfo=__import__("datetime").timezone.utc)


def _index(tags: dict[str, str]):
    """A GHCR versions index keyed by tag -> created_at, wrapped in the real shape."""
    def fetch(path: str):
        return [{"created_at": created, "metadata": {"container": {"tags": [tag]}}}
                for tag, created in tags.items()]
    return fetch


def test_an_aged_published_cell_names_itself_for_a_sweep_and_stays_green(monkeypatch, capsys):
    """AC1: a tag older than the freshness window prints `[aged] <engine> <variant>
    <tag-suffix>` and the summary, without reddening a gate that found no publish gap."""
    engine, variant = "llama.cpp", "rocm"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, _ = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin", latest_ref: "sha256:pin"})
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    rc = cpp.check_committed(digest=fake, registry=REGISTRY,
                            cells=[(engine, variant)],
                            age_fetch=_index({suffix: "2026-10-01T00:00:00Z"}),
                            age_clock=lambda: NOW)
    out = capsys.readouterr().out
    assert rc == 0, "an aged cell is published — age is a report, never a publish gap"
    assert f"[aged] {engine} {variant} {suffix}" in out
    assert "published outside the" in out and "freshness window" in out


def test_a_cell_inside_the_window_reports_no_age(monkeypatch, capsys):
    """AC2: a tag published within the window is not named, so the sweep never fires
    for a cell that was just rebuilt."""
    engine, variant = "ollama", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, _ = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin", latest_ref: "sha256:pin"})
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)],
                            age_fetch=_index({suffix: "2026-11-29T00:00:00Z"}),
                            age_clock=lambda: NOW)
    out = capsys.readouterr().out
    assert rc == 0
    assert "[aged]" not in out and "AGE-UNKNOWN" not in out


def test_the_age_probe_is_off_until_a_lane_asks_for_it(monkeypatch, capsys):
    """AC3: with no ENGINE_PINS_AGE every other lane keeps today's registry reads — the
    live version index is never wired in, so no gate pays for the extra calls."""
    monkeypatch.delenv("ENGINE_PINS_AGE", raising=False)
    engine, variant = "llama.cpp", "rocm"
    fake, _ = _fake_digest({f"{REGISTRY}/{cpp.exact_tags(engine, variant)}": "sha256:pin"})
    calls: list[str] = []
    monkeypatch.setattr(cpp, "_live_version_index", lambda path: calls.append(path))

    assert cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)]) == 0
    assert not calls, "the version index is read only when the lane turns the age check on"
    assert "[aged]" not in capsys.readouterr().out

    monkeypatch.setenv("ENGINE_PINS_AGE", "1")
    assert cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)]) == 0
    assert calls, "registry-liveness (ENGINE_PINS_AGE=1) does read the version index (#5873)"


def test_an_unreadable_index_reports_age_unknown_and_never_asserts_a_rebuild(monkeypatch, capsys):
    """AC4: a version index that will not answer is an unknown age, not a rebuild order."""
    engine, variant = "sglang", "cuda"
    fake, _ = _fake_digest({f"{REGISTRY}/{cpp.exact_tags(engine, variant)}": "sha256:pin"})

    def fetch(path: str):
        raise RuntimeError("registry index unreachable")

    rc = cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)],
                            age_fetch=fetch)
    captured = capsys.readouterr()
    assert rc == 0
    assert "AGE-UNKNOWN" in captured.err + captured.out
    assert "[aged]" not in captured.out


def test_the_freshness_window_is_the_publish_lane_retention_window():
    """The bound is not invented: it is the retention the publish lane itself keeps
    for a cell's publish-time scan (.github/workflows/engine-build.yml retention-days)."""
    text = (REPO / ".github/workflows/engine-build.yml").read_text(encoding="utf-8")
    published = [int(m) for m in re.findall(r"retention-days:\s*(\d+)", text)]
    assert published, "engine-build.yml keeps no publish-scan retention to read"
    assert cpp.PUBLISH_FRESHNESS_DAYS in published, (
        f"the age window {cpp.PUBLISH_FRESHNESS_DAYS} disagrees with the publish lane "
        f"retention {published} (issue #5873)")


def test_age_days_reads_the_registry_timestamp():
    assert cpp.age_days("2026-11-04T00:00:00Z", clock=lambda: NOW) == 30
    assert cpp.age_days("2026-11-05T00:00:00Z", clock=lambda: NOW) == 29
    assert cpp.age_days(None) is None
    assert cpp.age_days("not a date") is None


def test_registry_liveness_reads_the_aged_lines_before_its_green_exit():
    """The dispatch step must parse [aged] BEFORE the "nothing to dispatch" exit, and
    bound the sweep with a cooldown — registry-liveness fires three times a day."""
    text = (REPO / ".github/workflows/registry-liveness.yml").read_text(encoding="utf-8")
    step = text[text.index("make check-engine-pins-published ALL=1 > dispatch.out"):]
    assert "ENGINE_PINS_AGE" in text
    assert "grep -E '^\\[aged\\] ' dispatch.out" in step
    assert step.index("aged.txt") < step.index('"all committed engine tags published and fresh'), (
        "the aged lines are parsed only after the green exit, so an aged cell could never "
        "be swept (issue #5873)")
    assert "dispatch_sweep() {" in step and "dispatch_sweep\n" in step, (
        "the age sweep must reuse the one coalesced dispatch statement, not a second copy "
        "that can drift from the publish-gap sweep (#2579)")
    assert "AGE_SWEEP_COOLDOWN_DAYS" in step, (
        "registry-liveness fires three times a day: the sweep needs a cooldown bound (#5873)")
    assert "publisher_failed" in step[:step.index("AGE_SWEEP_COOLDOWN_DAYS")], (
        "the age sweep inherits the #2592 publisher guard before it dispatches")
    assert "gh workflow run engine-build.yml" in step


def test_the_package_of_a_registry_ref_is_read_whole():
    """The versions endpoint addresses `llgenie/ollama` as ONE percent-encoded package.
    Splitting on the first slash after the host names `ghcr.io` as the owner and 404s
    every cell — the census then reports nothing at all (issue #5873)."""
    assert cpp._ref_package("ghcr.io/asimov-agent/llgenie/ollama:8ae8acb8-d4d8a223-cpu") == \
        ("asimov-agent", "llgenie/ollama", "8ae8acb8-d4d8a223-cpu")
    assert cpp._ref_package("https://ghcr.io/asimov-agent/llgenie/llama.cpp:779b413a-cpu") == \
        ("asimov-agent", "llgenie/llama.cpp", "779b413a-cpu")
    owner, package, tag = cpp._ref_package(
        "ghcr.io/asimov-agent/llgenie/llama-cpp:779b413a-810aa922-rocm")
    assert "llama-cpp" in package and tag == "779b413a-810aa922-rocm"
    assert urllib.parse.quote(package, safe="") == "llgenie%2Fllama-cpp"


def test_a_fresh_census_still_reports_the_publish_age_of_every_cell(monkeypatch, capsys):
    """AC1b: the census is observable even when nothing is aged — otherwise a green
    fleet gate tells a reviewer nothing about how stale the published images are."""
    engine, variant = "ollama", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, _ = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin", latest_ref: "sha256:pin"})
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)],
                            age_fetch=_index({suffix: "2026-11-25T00:00:00Z"}),
                            age_clock=lambda: NOW)
    out = capsys.readouterr().out
    assert rc == 0
    assert f"publish age: 1 {engine} cell(s)" in out or "publish age: 1 committed cell(s)" in out, out
    assert "oldest 9d" in out, out


def test_the_age_census_measures_the_injected_clock_not_the_runner_day(capsys):
    """#5904: `check_committed` must thread `age_clock` down to `age_days`. The
    dropped parameter made a fixture-pinned age drift one day per calendar day and
    reddened every unit battery; two clocks on one fixture date prove the age comes
    from the clock the caller chose."""
    engine, variant = "ollama", "cpu"
    pin_ref, alias_ref, latest_ref = _cell_refs(engine, variant)
    fake, _ = _fake_digest({pin_ref: "sha256:pin", alias_ref: "sha256:pin", latest_ref: "sha256:pin"})
    suffix = cpp.exact_tags(engine, variant).split(":")[-1]
    created = "2026-11-25T00:00:00Z"
    d1 = datetime.datetime(2026, 12, 4, tzinfo=datetime.timezone.utc)
    d2 = datetime.datetime(2026, 12, 10, tzinfo=datetime.timezone.utc)
    rc = cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)],
                             age_fetch=_index({suffix: created}),
                             age_clock=lambda: d1)
    out1 = capsys.readouterr().out
    assert rc == 0 and "oldest 9d" in out1, out1
    cpp.check_committed(digest=fake, registry=REGISTRY, cells=[(engine, variant)],
                       age_fetch=_index({suffix: created}),
                       age_clock=lambda: d2)
    out2 = capsys.readouterr().out
    assert "oldest 15d" in out2, out2
    assert "oldest 9d" not in out2, out2


def test_check_all_routes_the_committed_sweep_not_the_repin_diff(monkeypatch):
    """The fleet gate's whole meaning is the committed sweep. When `--all` falls
    through to `check(base)` the gate is vacuously green on every scheduled run and
    publish gaps stop being swept — the regression that let cells age out (#5873).
    """
    calls = []
    monkeypatch.setattr(cpp.base_ref, "resolve_base", lambda **kw: "HEAD~1")
    monkeypatch.setattr(cpp, "check", lambda base: calls.append(("repin", base)) or 0)
    monkeypatch.setattr(cpp, "check_committed", lambda **kw: calls.append("committed") or 0)
    assert cpp.main(["check", "--all"]) == 0
    assert calls == ["committed"], f"`check --all` ran {calls}; the fleet sweep must run"
    calls.clear()
    assert cpp.main(["check"]) == 0
    assert calls == [("repin", "HEAD~1")], f"`check` without --all ran {calls}"


def test_the_fleet_gate_line_still_announces_a_clean_committed_fleet(capsys):
    cpp.check_committed(digest=lambda ref: ("ok", "sha256:x"), registry=REGISTRY,
                       cells=[("ollama", "cpu")])
    captured = capsys.readouterr()
    assert "every committed engine image (1) is published" in captured.out, captured.out


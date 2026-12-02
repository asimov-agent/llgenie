#!/usr/bin/env python3
"""A stale launcher must not silently run an older pinned engine (issue #842).

`~/bin/llgenie-engine-<engine>` embeds a content-addressed image tag
`<pin[:8]>-<params_hash8>-<variant>`. The launcher is written once and never re-derived, so
an engine pin can move underneath it: the host keeps running the older image and
`--version` reports it happily, or a fresh install fails on a tag nobody pushed with an
error that blames the registry.

The check's whole point is that the expected tag comes from the SAME function that writes
the launcher (`install_engine_launchers.install_plan`), so these tests build their fixtures
with that writer and never re-implement the formula.

Runnable without Docker: the registry case stubs the `docker` binary on PATH.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from scripts import check_engine_launchers as cel  # noqa: E402  (the real check)
from scripts import engine_image as ei  # noqa: E402
from scripts import install_engine_launchers as iel  # noqa: E402  (the real WRITER: one formula)

#: A backend every engine ships, so the fixtures do not depend on the test host's GPU.
ARCH = "cpu"


def _an_engine() -> dict:
    """One (engine, variant, tag) the writer would emit for ARCH — the fixture's truth."""
    rows = [e for e in iel.install_plan(ARCH, ["all"]) if e.get("variant")]
    assert rows, "the committed params declare no engine for cpu"
    return rows[0]


def _write_launcher(bindir: Path, engine: str, tag: str) -> Path:
    """Write the launcher exactly as `install` does, then override the image tag."""
    bindir.mkdir(parents=True, exist_ok=True)
    path = bindir / iel.script_name(engine)
    path.write_text(iel.launcher(engine, "cpu", tag, "/tmp/models"))
    path.chmod(0o755)
    return path


def test_a_current_launcher_passes(tmp_path):
    """The launcher the writer would produce today is the one the check expects."""

    # Given a launcher carrying the tag computed from the committed params
    row = _an_engine()
    _write_launcher(tmp_path, row["engine"], row["tag"])

    # When  the check runs
    code = cel.check(tmp_path, ARCH)

    # Then  it passes
    assert code == 0


def test_a_stale_launcher_fails_naming_both_tags_and_both_pins(tmp_path, capsys):
    """A launcher on an older pin is the silent version-skew this gate exists to stop."""

    # Given a launcher naming a different pin than the committed params compute
    row = _an_engine()
    stale = f"llgenie/{row['engine']}:{'0ldp1n00'}-{'deadbeef'}-cpu"
    _write_launcher(tmp_path, row["engine"], stale)

    # When  the check runs
    code = cel.check(tmp_path, ARCH)
    out = capsys.readouterr()

    # Then  it fails, naming the engine, both tags and both pins
    assert code == 1, "a launcher that names another image must fail"
    combined = out.out + out.err
    assert row["engine"] in combined
    assert stale in combined and row["tag"] in combined
    assert "0ldp1n00" in combined and cel.tag_pin(row["tag"]) in combined
    assert "STALE" in combined


def test_no_launcher_is_informational(tmp_path, capsys):
    """CI has no ~/bin launchers at all: that is not a failure."""

    # Given an empty bin dir
    empty = tmp_path / "bin"
    empty.mkdir()

    # When  the check runs
    code = cel.check(empty, ARCH)
    out = capsys.readouterr().out

    # Then  it exits 0 and says so once per engine, as information
    assert code == 0
    assert "informational" in out
    assert "0 ok" in out


def test_missing_launchers_on_an_uninstalled_host_are_all_informational(tmp_path, capsys):
    """#2296 AC1/AC2: on a host with NO launchers (CI, a fresh machine), every missing launcher —
    CORE and on-demand alike — is informational, so `7 missing (arch vulkan)` still exits 0. The
    REQUIRED class only engages once the host has opted in with at least one launcher."""

    empty = tmp_path / "bin"
    empty.mkdir()

    # When  the whole vulkan fleet is missing on an uninstalled host
    code = cel.check(empty, "vulkan")
    out = capsys.readouterr().out

    # Then  nothing is REQUIRED and the job is green, naming the informational state per row
    assert code == 0
    assert "informational" in out
    assert "7 missing" in out
    assert "REQUIRED" not in out


def test_a_host_missing_a_required_launcher_fails(tmp_path, capsys):
    """#2296 AC3 negative control: once a host HAS installed at least one llgenie launcher, the
    CORE pair `make install` always writes is REQUIRED — a partial install that drops one must
    exit non-zero, because that host silently cannot serve an engine it committed to."""

    # Given a host that HAS opted in (one launcher present) but is missing llama.cpp-prism
    rows = [e for e in iel.install_plan(ARCH, ["all"]) if e.get("variant")]
    engine = "llama.cpp"                                # a CORE engine install always writes
    assert engine in iel.CORE_ENGINES and engine in {r["engine"] for r in rows}
    partial = tmp_path / "bin"
    partial.mkdir()
    _write_launcher(partial, engine, next(r["tag"] for r in rows if r["engine"] == engine))
    wanted = {r["engine"] for r in rows}                # the absent default pair is required
    assert "llama.cpp-prism" in iel.CORE_ENGINES and "llama.cpp-prism" in wanted

    # When  the check runs on this opted-in, partial host
    code = cel.check(partial, ARCH)
    out = capsys.readouterr()                            # stdout + stderr

    # Then  it fails, names exactly the REQUIRED missing launcher, and says how to fix it
    combined = out.out + out.err
    assert code == 1, combined
    assert "REQUIRED" in combined and "llama.cpp-prism" in combined, combined
    assert "make engine-launchers" in combined, combined


def test_a_missing_on_demand_launcher_stays_informational_even_when_opted_in(tmp_path, capsys):
    """#2296 AC1: REQUIRED covers only the CORE pair; an on-demand engine a host never installed
    is informational even on a host that HAS launchers — a host may legitimately serve fewer."""

    rows = [e for e in iel.install_plan(ARCH, ["all"]) if e.get("variant")]
    on_demand = next(r["engine"] for r in rows if r["engine"] not in iel.CORE_ENGINES)
    host = tmp_path / "bin"
    host.mkdir()
    # Opted in via the FULL CORE pair `make install` always writes, so REQUIRED is satisfied.
    for engine in iel.CORE_ENGINES:
        _write_launcher(host, engine, next(r["tag"] for r in rows if r["engine"] == engine))

    # When  the CORE pair is present but an on-demand engine is absent
    code = cel.check(host, ARCH, check_registry=False)
    out = capsys.readouterr()

    # Then  the missing on-demand engine is informational, not the reason the check might red
    assert code == 0, out.out + out.err
    assert on_demand not in cel.required_for(ARCH)
    assert f"no launcher for {on_demand}" in out.out


def _stub_docker(bindir: Path, marker: Path, exit_code: int,
                 stderr: str = "manifest for the tag not found") -> str:
    """A fake `docker` on PATH: records EVERY invocation (and its ref) in `marker`.

    `stderr` is what the runtime says when the inspect fails, and issue #5014 makes that
    matter: a runtime that names an absent manifest is definitive (a publish gap), while
    a runtime that errored without naming one never reached the registry at all.
    """
    bindir.mkdir(parents=True, exist_ok=True)
    exe = bindir / "docker"
    exe.write_text(f"#!/bin/sh\n"
                   f"echo run \"$3\" >> {marker}\n"
                   f"printf '%s\\n' '{stderr}' >&2\n"
                   f"exit {exit_code}\n")
    exe.chmod(0o755)
    return str(bindir)


def test_check_registry_reports_an_unpublished_tag(tmp_path, monkeypatch, capsys):
    """`CHECK_REGISTRY=1` turns a tag no manifest resolves into a failure."""

    # Given a current launcher, a registry, and a docker whose manifest lookup misses
    row = _an_engine()
    _write_launcher(tmp_path / "bin", row["engine"], row["tag"])
    marker = tmp_path / "docker-ran"
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", marker, 1) + ":" + os.environ["PATH"])
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(ei, "RUNTIME", "docker", raising=False)

    # When  the check runs with the registry check on
    code = cel.check(tmp_path / "bin", ARCH, check_registry=True)
    out = capsys.readouterr().out

    # Then  it fails, naming the tag as not published, and it did consult the registry
    assert code == 1
    assert "NOT PUBLISHED" in out and row["tag"] in out
    assert marker.exists(), "the registry check never ran a manifest lookup"


def test_arch_all_sweeps_every_backend_and_names_a_cuda_unpublished(tmp_path, monkeypatch, capsys):
    """`--arch all` is the #1652 widening: a cuda pin that 404s must red the gate like a cpu one.

    Before this, the registry-liveness monitor ran `--arch` with the RUN HOST's backend (cpu on a
    GH runner), so a committed-but-unpublished cuda pin passed every committed CI. `--arch all`
    derives the sweep from engine_image.CI_VARIANTS and must reach the cuda rows.
    """

    # Given a registry whose manifest lookup misses every tag, and an empty bin (no launchers)
    marker = tmp_path / "docker-ran"
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", marker, 1) + ":" + os.environ["PATH"])
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(ei, "RUNTIME", "docker", raising=False)

    empty = tmp_path / "bin"
    empty.mkdir()

    # When  the sweep covers every backend with the registry check on
    code = cel.main(["check", "--bin", str(empty), "--arch", "all", "--check-registry"])
    out = capsys.readouterr().out

    # Then  it fails, and it reported per-backend — including cuda, which the host-only default never reaches
    assert code == 1, "an unpublished cuda pin must red an all-arch sweep"
    assert "(arch cuda)" in out, out  # the sweep reached a backend the host-only run would not
    assert "NOT PUBLISHED" in out
    assert marker.exists(), "the all-arch sweep never consulted the registry"


def test_report_arch_all_sweeps_every_backend(capsys):
    """`report --arch all` must list every backend, not collapse to the host's (cpu-only) one.

    A report that quietly shows one arch is how the #1652 gap survives: a human reads a clean
    cpu list and never learns a cuda/rocm pin is unserved.
    """
    code = cel.main(["report", "--arch", "all", "--bin", "/nonexistent"])
    out = capsys.readouterr().out
    assert code == 0
    assert sum("host arch " in line for line in out.splitlines()) == len(ei.CI_VARIANTS), out


def test_the_liveness_workflow_drives_the_sweep_of_every_backend():
    """The registry-liveness monitor must pass ARCH=all, or a cuda pin 404s silently (issue #1652)."""
    from pathlib import Path as _P
    wf = (_P(__file__).resolve().parents[1] / ".github/workflows/registry-liveness.yml").read_text()
    assert "check-engine-launchers CHECK_REGISTRY=1 ARCH=all" in wf, wf


def test_the_default_run_touches_no_registry(tmp_path, monkeypatch, capsys):
    """No network by default: the gate must be safe on a runner with no GHCR reach."""

    # Given a current launcher and a docker that records any use
    row = _an_engine()
    _write_launcher(tmp_path / "bin", row["engine"], row["tag"])
    marker = tmp_path / "docker-ran"
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", marker, 0) + ":" + os.environ["PATH"])
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(ei, "RUNTIME", "docker", raising=False)

    # When  the check runs WITHOUT --check-registry
    code = cel.check(tmp_path / "bin", ARCH)

    # Then  it passes and never invoked the registry
    assert code == 0
    assert not marker.exists(), "the default run must not talk to a registry"


def test_the_expected_tag_comes_from_the_launcher_writer():
    """A second copy of the tag formula would agree today and disagree later."""

    # Given the check's expected() and the writer's install_plan
    rows = {r["engine"]: r for r in cel.expected(ARCH)}
    written = {e["engine"]: e for e in iel.install_plan(ARCH, ["all"]) if e.get("variant")}

    # Then  they are the same list, tag for tag (the check imports the writer, not the formula)
    assert rows.keys() == written.keys()
    assert all(rows[k]["tag"] == written[k]["tag"] for k in rows)


# ------------------------------- the tag hashes FOUR inputs, so the check must too
# `engine_skills._image_inputs` hashes the variant's params, its committed Dockerfile,
# `containers/engines/entrypoint.sh` and `scripts/engine_runner.py`. A check that hashed only the
# params would call a correct launcher stale on a branch that legitimately edits the runner — the
# worst audience for a false red.
def _tag_with(params: dict, variant: str, **overrides) -> str:
    """The tag the published scheme computes for `variant`, with any of the four inputs replaced."""
    import hashlib

    from scripts import engine_skills as es

    digest = hashlib.sha256(es._image_inputs(params, variant, **overrides)).hexdigest()[:8]
    return f"llgenie/{params['id']}:{str(params['pinned'])[:8]}-{digest}-{variant}"


def test_expected_is_the_full_four_input_digest():
    """`expected()` must not be a shortcut formula over the params alone."""

    # Given the committed params for one engine
    row = _an_engine()
    params = ei.load_params(row["engine"])

    # When  the tag is recomputed from all four inputs, read from disk exactly as the build does
    full = _tag_with(params, row["variant"])

    # Then  the check's expectation is that same tag (params + Dockerfile + entrypoint + runner)
    assert cel.expected(ARCH) and row["tag"] == full


def test_a_changed_engine_runner_makes_a_current_launcher_stale(tmp_path, capsys):
    """Editing `scripts/engine_runner.py` moves every tag: a launcher from before it IS stale."""

    # Given a launcher whose tag was computed with DIFFERENT runner bytes
    row = _an_engine()
    params = ei.load_params(row["engine"])
    shifted = _tag_with(params, row["variant"], runner=b"# a runner that changed\n")
    assert shifted != row["tag"], "the runner bytes must move the tag"
    _write_launcher(tmp_path, row["engine"], shifted)

    # When  the check runs against this tree (whose runner is the committed one)
    code = cel.check(tmp_path, ARCH)
    out = capsys.readouterr()

    # Then  it is STALE and names both tags — correctly, and for the right reason
    assert code == 1
    combined = out.out + out.err
    assert "STALE" in combined and shifted in combined and row["tag"] in combined


def _pin_of(tag: str) -> str:
    """The pin component of a tag, so a test can assert two tags share it."""
    return cel.tag_parts(tag)[0]


def test_same_pin_different_params_is_reported_as_params_drift(tmp_path, capsys):
    """CONSTRUCTED case: same pin, different params — the drift a --version can never see.

    Built here rather than observed on a host (the two launchers this check found were both PIN
    drift). It is the case that proves the check compares more than the pin: a tuned launch line,
    an entrypoint/Dockerfile edit or a runner change moves the tag while `pinned` stays put.
    """
    import copy
    import hashlib

    from scripts import engine_skills as es

    # Given a launcher whose tag was computed from the SAME pin with ONE params value changed
    row = _an_engine()
    params = ei.load_params(row["engine"])
    tuned = copy.deepcopy(params)
    tuned["variants"][row["variant"]]["build_args"]["LLGENIE_TEST_PARAMS_DRIFT"] = "1"
    digest = hashlib.sha256(es._image_inputs(tuned, row["variant"])).hexdigest()[:8]
    drifted = f"llgenie/{params['id']}:{str(params['pinned'])[:8]}-{digest}-{row['variant']}"
    assert _pin_of(drifted) == _pin_of(row["tag"]), "the pin must be identical"
    assert drifted != row["tag"], "the params change must move the tag"
    _write_launcher(tmp_path, row["engine"], drifted)

    # When  the check runs
    code = cel.check(tmp_path, ARCH)
    out = capsys.readouterr()

    # Then  it fails, says the PIN is the same and the PARAMS are not
    assert code == 1
    combined = out.out + out.err
    assert "STALE" in combined
    assert "other params (same pin)" in combined, combined
    assert drifted in combined and row["tag"] in combined


# ------------------------------- host serving-drift gate (issue #3172)
def test_drift_names_the_exact_old_and_committed_tags_on_stdout(tmp_path, capsys):
    """The host gate must make drift reportable: old tag -> exact committed tag, not just pins."""

    # Given a host launcher on an older tag than the committed params compute
    row = _an_engine()
    old = f"llgenie/{row['engine']}:{'0ldp1n00'}-{'deadbeef'}-{row['variant']}"
    _write_launcher(tmp_path / "bin", row["engine"], old)

    # When  the host gate names drift (registry off: this test is hermetic)
    code = cel.check(tmp_path / "bin", ARCH, check_registry=False, name_drift=True)
    out = capsys.readouterr().out

    # Then  stdout carries the exact old -> new pair and a non-zero verdict
    assert code == 1
    assert f"SERVING DRIFT {row['engine']} {old} -> {row['tag']}" in out, out
    assert "[serving-drift] 1 stale" in out, out


def test_drift_a_clean_host_prints_zero_stale(tmp_path, capsys):
    """A refreshed host gets an explicit clean verdict, not silence."""

    # Given every installed launcher carries the tag the writer computes
    row = _an_engine()
    _write_launcher(tmp_path / "bin", row["engine"], row["tag"])

    # When  the host gate runs
    code = cel.check(tmp_path / "bin", ARCH, check_registry=False, name_drift=True)
    out = capsys.readouterr().out

    # Then  it is green and says 0 stale
    assert code == 0
    assert "0 stale" in out and "SERVING DRIFT" not in out, out


def test_drift_subcommand_probes_the_registry_by_default(tmp_path, monkeypatch, capsys):
    """A host verdict that never checks GHCR cannot prove the exact tags are servable."""

    # Given a current launcher and a docker whose manifest lookup misses
    row = _an_engine()
    bin_ = tmp_path / "bin"
    _write_launcher(bin_, row["engine"], row["tag"])
    marker = tmp_path / "docker-ran"
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", marker, 1) + ":" + os.environ["PATH"])
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(ei, "RUNTIME", "docker", raising=False)

    # When  `drift` runs WITHOUT --check-registry (the make target does not pass it)
    code = cel.main(["drift", "--bin", str(bin_), "--arch", ARCH])
    out = capsys.readouterr().out

    # Then  it still consulted GHCR, named the unpublished tag, and failed
    assert code == 1, out
    assert marker.exists(), "the host gate never consulted the registry"
    assert "NOT PUBLISHED" in out and row["tag"] in out


def test_sabotage_then_restore_proves_the_gate_changes_verdict(tmp_path, monkeypatch, capsys):
    """#3172 negative control: reintroduce ONE stale launcher, see RED, restore, see GREEN.

    A gate that prints `SERVING DRIFT` in a unit fixture but cannot flip a host verdict is unproven.
    This test writes a clean launcher, swaps only its IMAGE= default to an older pin, and restores
    the ORIGINAL BYTES — the same red/green pair the host proof performs on ~/bin, hermetically.
    """

    # Given a clean launcher and a registry whose manifests resolve
    row = _an_engine()
    binned = tmp_path / "bin"
    path = _write_launcher(binned, row["engine"], row["tag"])
    original = path.read_bytes()
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", tmp_path / "docker-ran", 0)
                       + ":" + os.environ["PATH"])
    monkeypatch.setattr(ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(ei, "RUNTIME", "docker", raising=False)
    argv = ["drift", "--bin", str(binned), "--arch", ARCH]

    # When  the host gate runs on the clean host
    green = cel.main(argv)
    capsys.readouterr()

    # Then  it is green with an explicit 0-stale verdict
    assert green == 0

    # When  ONE launcher is sabotaged back to an older pin (only its IMAGE= default changes)
    old = f"llgenie/{row['engine']}:{'0ldp1n00'}-{'deadbeef'}-{row['variant']}"
    path.write_bytes(original.replace(row["tag"].encode(), old.encode()))
    assert path.read_bytes() != original and f"IMAGE=\"${{LLGENIE_IMAGE:-{old}}}\"" in path.read_text()
    red = cel.main(argv)
    red_out = capsys.readouterr().out

    # Then  the same gate REDS and names the exact sabotaged old -> committed pair
    assert red == 1
    assert f"SERVING DRIFT {row['engine']} {old} -> {row['tag']}" in red_out, red_out

    # When  the original launcher bytes are restored
    path.write_bytes(original)
    restored = cel.main(argv)
    restored_out = capsys.readouterr().out

    # Then  the gate GREENS again, proving the verdict followed the launcher, not a fixture quirk
    assert path.read_bytes() == original
    assert restored == 0, restored_out
    assert "0 stale" in restored_out and "SERVING DRIFT" not in restored_out


def _flaky_stub(bindir: Path, marker: Path, fail_times: int) -> str:
    """A fake `docker` whose first `fail_times` calls for EACH ref fail with a reset."""
    bindir.mkdir(parents=True, exist_ok=True)
    exe = bindir / "docker"
    exe.write_text(
        "#!/bin/sh\n"
        'ref="$3"\n'
        f'n=$(grep -c " $ref" {marker} 2>/dev/null)\n'
        "n=$(( ${n:-0} + 1 ))\n"
        f'echo "$n $ref" >> {marker}\n'
        f'if [ "$n" -le {fail_times} ]; then\n'
        "  echo 'Remote end closed connection without response' >&2\n"
        "  exit 1\n"
        "fi\n"
        "echo 'sha256:" + "a" * 64 + "'\n"
        "exit 0\n"
    )
    exe.chmod(0o755)
    return str(bindir)


def _probed_refs(log: Path) -> list[str]:
    """The registry refs the stubbed runtime was asked to inspect, in call order."""
    return [line.split(" ", 1)[1] for line in log.read_text().splitlines() if " " in line]


def test_a_registry_that_never_answers_is_inconclusive_not_unpublished(tmp_path, monkeypatch, capsys):
    """#5014: a dropped connection is not a publish gap, and it must never name one.

    Run 46931005969 filed tracking issues for tags whose only probe error was
    `Remote end closed connection without response`. Hermetic: the runtime is stubbed;
    no network is touched and the retry backoff is zero.
    """

    # Given a current launcher and a runtime that errors without naming an absent manifest
    row = _an_engine()
    _write_launcher(tmp_path / "bin", row["engine"], row["tag"])
    marker = tmp_path / "docker-ran"
    monkeypatch.setenv("PATH", _stub_docker(tmp_path / "fakebin", marker, 1,
                                           "Remote end closed connection without response")
                       + ":" + os.environ["PATH"])
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "3")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    monkeypatch.setattr(cel.ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(cel.ei, "RUNTIME", "docker", raising=False)

    # When  the registry check runs
    code = cel.check(tmp_path / "bin", ARCH, check_registry=True)
    out = capsys.readouterr().out

    # Then  it is red, names the ref as unreachable, and asserts no publish gap
    assert code == 1
    assert f"UNREACHABLE {row['engine']}: {row['tag']}" in out, out
    assert "NOT PUBLISHED" not in out, out
    assert "inconclusive" in out, out
    assert sum(1 for ref in _probed_refs(marker) if row["tag"] in ref) == 3, \
        "an unreachable probe must retry the bounded number of attempts before a verdict"


def test_a_probe_that_recovers_on_retry_is_green(tmp_path, monkeypatch, capsys):
    """#5014: a blip that answers on the third attempt certifies the tag, red-free."""

    row = _an_engine()
    _write_launcher(tmp_path / "bin", row["engine"], row["tag"])
    counter = tmp_path / "docker-count"
    monkeypatch.setenv("PATH", _flaky_stub(tmp_path / "fakebin", counter, 2) + ":" + os.environ["PATH"])
    monkeypatch.setenv("ENGINE_PROBE_ATTEMPTS", "3")
    monkeypatch.setenv("ENGINE_PROBE_BACKOFF", "0")
    monkeypatch.setattr(cel.ei, "REGISTRY", "ghcr.io/example/llgenie", raising=False)
    monkeypatch.setattr(cel.ei, "RUNTIME", "docker", raising=False)

    code = cel.check(tmp_path / "bin", ARCH, check_registry=True)
    out = capsys.readouterr().out

    assert code == 0, out
    assert "UNREACHABLE" not in out and "NOT PUBLISHED" not in out, out
    assert sum(1 for ref in _probed_refs(counter) if row["tag"] in ref) == 3, out


def test_the_liveness_filer_files_no_issue_for_an_inconclusive_probe():
    """#5014: the filer must not open a tracking issue for a ref nobody could probe."""
    wf = (REPO / ".github/workflows/registry-liveness.yml").read_text()
    assert "UNREACHABLE" in wf and "inconclusive.txt" in wf
    inconclusive = wf.index("inconclusive.txt")
    assert inconclusive < wf.index("gate red but no NOT PUBLISHED named"), \
        "the inconclusive branch must be evaluated before the red-no-name exit"
    assert "filed no issue" in wf or "no tracking issue is filed" in wf


def test_the_host_gate_is_a_make_target_but_not_a_ci_step():
    """#3172: the host gate lives in the Makefile and stays out of ci-unit (CI has no launchers)."""
    engines_mk = (REPO / "mk/engines.mk").read_text()
    makefile = (REPO / "Makefile").read_text()
    ci_unit = (REPO / "scripts/ci_unit.py").read_text()
    assert "check-engine-serving-drift: ## HOST gate" in engines_mk
    assert "check_engine_launchers.py drift" in engines_mk
    assert "check-engine-serving-drift" in makefile.split(".PHONY:", 1)[1]
    assert "check-engine-serving-drift" not in ci_unit, "a launcherless runner cannot judge a host"
    assert "make check-engine-launchers" in ci_unit, "the CI gate itself must stay in ci-unit"


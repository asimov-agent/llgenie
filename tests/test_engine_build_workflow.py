#!/usr/bin/env python3
"""The dispatched engine-build sweep (issue #614).

ci.yml builds only the images a PR changed. This workflow is the independent whole-set sweep: one
matrix row per engine x variant from the COMMITTED params, built and verified through the same make
targets CI uses, and never triggered by a pull request, a push or a schedule.

These tests lock the parts that make it safe and useful: it exists, it is dispatch-only, it has the
guard before anything else, its matrix comes from `make engine-build-matrix` (never a hand-written
roster), every row is built AND verified, and it publishes only when asked.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
from conftest import makefiles_text  # noqa: E402  (the include-resolving Makefile reader)
WORKFLOW = REPO / ".github" / "workflows" / "engine-build.yml"
MAKEFILE = makefiles_text(REPO)

from scripts import engine_image as ei


def workflow() -> str:
    assert WORKFLOW.is_file(), "the dispatched engine-build workflow is missing"
    return WORKFLOW.read_text()


def test_it_is_dispatch_only_and_never_runs_on_a_pr_push_or_schedule():
    """A full 27-row sweep belongs to a maintainer asking, not to every pull request."""

    # Given the workflow's trigger block
    text = workflow()
    triggers = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]

    # When  the triggers are read
    # Then  only workflow_dispatch is present
    assert "workflow_dispatch:" in triggers
    # An event key sits at two spaces inside `on:`; the dispatch INPUT named `push` is indented
    # further, so match the event form (`\n  <event>:`) rather than the bare word.
    for forbidden in ("pull_request", "push", "schedule", "cron"):
        assert f"\n  {forbidden}:" not in triggers, f"{forbidden} must not trigger the engine sweep"


def test_it_has_the_guard_before_any_secret_and_documents_itself():
    """Owner/collaborator only, and the header states the contract before you dispatch it."""

    # Given the workflow text
    text = workflow()

    # When  the header, the guard job and the job order are read
    # Then  the contract is stated and the guard is the first job
    for marker in ("# Trigger surface:", "# Flow:", "# Never:"):
        assert marker in text, marker
    jobs = re.findall(r"(?m)^  ([a-z][a-z0-9_-]*):$", text.split("\njobs:", 1)[1])
    assert jobs and jobs[0] == "guard", jobs
    assert "refused" in text.lower() or "Refused:" in text


def test_the_matrix_comes_from_the_committed_params_not_a_roster():
    """`make engine-build-matrix` is the only source of rows; it filters the real params."""

    # Given the workflow's matrix job
    text = workflow()

    # When  its command is read
    # Then  it calls the make target, with the dispatch inputs passed as make variables
    assert "make -s engine-build-matrix" in text
    assert 'ENGINE="$ENGINE"' in text and 'ARCH="$ARCH"' in text

    # And the target itself prints a GitHub matrix from the real matrix() code
    assert "engine-build-matrix:" in MAKEFILE
    out = subprocess.run(["make", "-s", "engine-build-matrix"], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    rows = json.loads(out)["include"]
    assert len(rows) >= 20, f"only {len(rows)} rows: the sweep reads nothing"
    assert ei.matrix(ci=True, engine="llama.cpp"), "the filter is not wired to matrix()"


def test_every_row_is_built_and_then_verified():
    """Building without running the image is not a sweep — the row's own test mode is used."""

    text = workflow()

    # Given the build job
    # When  its steps are read
    # Then  each row is built from its params and then tested in ITS mode (serve|detect)
    assert "make build-engine ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }}" in text
    assert "make test-engine-stage ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }} TEST=${{ matrix.test }}" in text
    # Nothing is published by the build: the push is its own step, AFTER the test
    assert "PUSH=$PUBLISH" not in text, "the build must not publish before the test"
    # The header comments name the same commands, so anchor on the `run:` lines of the steps
    # The build step pipes through tee so a capacity failure is nameable after the fact (#6341),
    # so the anchor is the command itself, not the bare `run:` line.
    build_i = text.index("- name: make build-engine ENGINE=${{ matrix.engine }}")
    test_i = text.index("run: make test-engine-stage")
    push_i = text.index("run: make push-engine")
    assert build_i < test_i < push_i, "order must be build -> verify -> publish"
    assert "matrix.engine != 'none'" in text, "the placeholder row must be skipped, not built"
    assert "max-parallel:" in text, "the sweep must fan out in parallel"


def test_it_publishes_only_when_the_dispatch_asks_for_it():
    """A verification sweep must not overwrite GHCR tags unless a human asked to publish.

    Publishing is its own step AFTER the binary test, gated on `push=true`; the build itself never
    publishes, so a failing binary cannot reach GHCR.
    """

    text = workflow()

    # Given the inputs and the publish wiring
    # When  the default, the step order and the guards are read
    # Then  publishing is off by default, is its own step, and comes after the test
    assert 'default: "false"' in text.split("inputs:", 1)[1].split("permissions:", 1)[0]
    assert "make push-engine" in text
    assert "inputs.push == 'true'" in text
    assert text.index("make test-engine-stage") < text.index("make push-engine")
    assert "PUSH=$PUBLISH" not in text, "the build step must not publish"


def test_cache_write_env_and_ghcr_login_share_one_gate():
    """Issue #1843: `LLGENIE_CACHE_WRITE=1` is set unconditionally on every engine cell, so the
    GHCR-login step must run for the same single condition (engine != none) — not be gated off
    `inputs.push == 'true'`. A login gated off the very condition that arms the cache write reds a
    build-and-verify cell with an unauthenticated `--cache-to` (403), so this test fails if the two
    describe different contracts.
    """

    text = workflow()

    # The cache-write env is unconditional on an owner-guarded dispatch cell — the comment block
    # above it says the run logs in, even a push=false cell, to warm the shared cache (#1694).
    assert 'LLGENIE_CACHE_WRITE: "1"' in text

    # The login step exists, and its if-condition is the single engine!=none gate — NOT push-gated.
    login_block = text.split("Log in to GHCR", 1)[1].split("\n      - name:", 1)[0]
    assert "if: ${{ matrix.engine != 'none' }}" in login_block
    assert "inputs.push == 'true'" not in login_block, \
        "a cache-write cell whose login is gated off inputs.push arms an unauthenticated --cache-to (403, #1843)"

    # The push path is unaffected (no regression): the publish step keeps its push gate, so
    # publishing still happens exactly when the dispatch asks (and only after the test passed).
    push_block = text.split("make push-engine", 1)[1].split("\n      - name:", 1)[0]
    assert "inputs.push == 'true'" in push_block


def test_every_published_row_install_tests_the_image_it_just_published():
    """Issue #1027 (producer-owned install): after a row pushes, it install + dry + uninstalls the
    exact image it published via `make test-engine-install`, so "test the latest engines built"
    lives in the pipeline that owns the build — not a separate consumer surface that can drift.
    """

    text = workflow()

    # Given the row's publish then install-leg steps
    # When  the order and the seam are read
    # Then  the install-leg runs AFTER the push, calling the make seam (producer-owned)
    assert "run: make test-engine-install ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }}" in text
    assert text.index("run: make push-engine") < text.index("run: make test-engine-install")

    # And the make seam is a real target wrapping install + built-engine-check + uninstall,
    # so the producer's install leg reuses the LAUNCHER install path (engine-launchers pulls the
    # just-published image and writes the start script). It is NOT the host `engine-install`
    # (engine_skills.py install): a container-only engine correctly exits 3 there ("installed in
    # its container image, not on the host"), which red the leg for every cuda cell (#1092). The
    # product `llgenie --dry` (ci-install-dry) is deliberately NOT in the seam — the producer is
    # product-LESS (#1027); the product tool + its --dry live in pipeline.yml's ci-install (#1196).
    tail = MAKEFILE.split("\ntest-engine-install:", 1)[1].split("\n\n", 1)[0]
    for marker in ("engine-launchers", "test-built-engine", "ci-install-uninstall"):
        assert marker in tail, f"test-engine-install must wrap {marker}"
    assert "ci-install-dry" not in tail, \
        "the producer install-leg must not call the product-only ci-install-dry (#1196)"


def test_the_workflow_verifies_the_published_binary_and_never_serves_in_ci():
    """Issue #1322 (owner refinement) / issue #2319: after publishing, CI pulls the JUST-published
    image and verifies the engine BINARY answers -h/--version only. The serve conformance test is
    NOT a CI step — host-verify was removed from the workflow; the host-only `make test-engine-host`
    (smallest model that fits) is run manually by the llgenie-engine-improver."""
    text = workflow()

    # The published-binary leg runs after push-engine and before install-leg
    assert "published-binary-leg" in text
    assert "run: make test-published-engine ENGINE=${{ matrix.engine }} ARCH=${{ matrix.variant }}" in text
    assert text.index("run: make test-published-engine") < text.index("run: make test-engine-install")
    # No serve leg and no host-verify matrix run in CI — serving is host-only (issue #2319)
    assert "host-verify MATRIX" not in text
    assert "run: make test-engine-host" not in text
    assert "--serve" not in text

    # The host make target is preserved and passes ENGINE, ARCH and MODEL (the owner-refined parameterization)
    host_tail = MAKEFILE.split("\ntest-engine-host:", 1)[1].split("\n\n", 1)[0]
    for arg in ("--engine", "--arch", "--model"):
        assert arg in host_tail, f"test-engine-host must pass ${arg.upper()=}"
    # The command never builds: it is wired to pull the AS-PUBLISHED image and serve it
    assert "engine_host_test.py" in host_tail


def test_one_make_command_answers_every_build_scope():
    """All engines, one arch, one engine, or one engine x one arch — the same list in each case."""

    # Given the make target the sweep and a maintainer use
    def rows(*args: str) -> list[dict]:
        out = subprocess.run(["make", "-s", "engine-build-matrix", *args], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout
        return json.loads(out)["include"]

    # When  each scope is asked for
    every = rows()
    one_arch = rows("ARCH=cpu")
    one_engine = rows("ENGINE=llama.cpp")
    both = rows("ENGINE=llama.cpp", "ARCH=cpu")

    # Then  each is a subset of the previous, and the narrowest is exactly one row
    assert len(every) >= 20 and len(one_arch) < len(every) and len(one_engine) < len(every)
    assert len(both) == 1
    assert both[0]["engine"] == "llama.cpp" and both[0]["variant"] == "cpu"
    assert {r["variant"] for r in one_arch} == {"cpu"}
    assert {r["engine"] for r in one_engine} == {"llama.cpp"}

    # And the local build target takes the same two filters and fans out in parallel
    recipe = MAKEFILE.split("\nbuild-engines:", 1)[1].split("\ngenerate-build-engine-params:", 1)[0]
    assert "--engine" in recipe and "--arch" in recipe
    assert "xargs -r -P" in recipe, "the local build must fan out, not run one row at a time"
    # And the same rows can be verified as they are built, not only in CI
    assert "VERIFY" in recipe and "test-engine-image" in recipe


def test_a_dispatch_with_no_selection_builds_every_container_cell():
    """The default dispatch is "everything": empty engine AND empty arch = every CI cell, in parallel."""

    # Given the dispatch inputs
    text = workflow()
    inputs = text.split("inputs:", 1)[1].split("permissions:", 1)[0]

    # When  their defaults are read
    # Then  engine and arch both default to empty, so the matrix is unfiltered
    assert 'default: ""' in inputs
    assert inputs.count('default: ""') >= 2, "engine and arch must both default to every/all"

    # And the unfiltered matrix is every CI cell across every engine that ships an image
    rows = json.loads(subprocess.run(["make", "-s", "engine-build-matrix"], cwd=REPO,
                                     capture_output=True, text=True, check=True).stdout)["include"]
    expected = [r for r in ei.matrix(ci=True) if r["engine"] != "none"]
    assert len(rows) == len(expected) >= 20, (len(rows), len(expected))
    assert {r["engine"] for r in rows} == {r["engine"] for r in expected}
    assert len({r["engine"] for r in rows}) >= 10, "the sweep must span the engines, not one of them"


def test_a_serving_cell_still_probes_its_binary_first():
    """TEST=serve must not skip the binary check: a cpu cell is proven by flags THEN by serving."""

    # Given the stage target in the Makefile
    stage = makefiles_text(REPO).split("\ntest-engine-stage:", 1)[1].split("\n\n", 1)[0]

    # When  its serve branch is read
    serve = stage.split("serve)", 1)[1].split(";;", 1)[0]

    # Then  the binary test runs before the serve test, and a failure stops the stage
    assert "test-engine-image" in serve
    assert "test-engine " in serve
    assert serve.index("test-engine-image") < serve.index("test-engine ")
    assert "&&" in serve, "the serve branch must fail closed when the binary test fails"


def test_every_cell_has_a_fail_fast_disk_headroom_gate():
    """An oversized CUDA/ROCm/prebuilt cell must free disk and gate on a free-space floor BEFORE
    the build, so a too-small runner reds with the df line in seconds, not 13 minutes later with
    `no space left on device` mid-export (issue #1893)."""
    text = workflow()
    # Given: the cell's pre-build disk step
    step = text.split("name: Disk headroom")[1].split("- uses:")[0] if "name: Disk headroom" in text else ""
    assert step, "the disk-headroom step is missing from the build job"
    # When: its freeing + guard behaviour is read
    # Then: it frees the docker/buildx layer cache AND the big toolchain dirs,
    # measures free disk, records it, and fails fast below a tunable floor.
    assert "LLGENIE_DISK_FLOOR_GB" in step
    assert "docker builder prune" in step
    assert "df -h /" in step or "df -B1" in step
    assert "FREE_DISK_GB" in step
    assert "exit 1" in step, "the gate must fail closed on an under-disk runner"
    assert "issue #1893" in step + text.split("Disk headroom")[0], "the policy must be self-documented"


def test_disk_gate_frees_the_giant_layer_cache_before_the_build():
    """The docker/buildx cache is the first thing freed: a previous oversized cell's image can be
    tens of GB, and freeing it is what turns a guaranteed ENOSPC into headroom (issue #1893)."""
    text = workflow()
    step = text.split("Disk headroom", 1)[1].split("- uses:", 1)[0]
    assert "docker builder prune -af" in step
    assert "rm -rf" in step





def test_the_dispatch_can_force_a_rebuild():
    """`force` is a dispatch input (default false) wired to FORCE=1 on the build step only (issue #638)."""

    text = workflow()
    inputs = text.split("inputs:", 1)[1].split("permissions:", 1)[0]

    # Given the dispatch inputs
    # When  `force` is read
    assert "force:" in inputs
    assert inputs.count('default: "false"') >= 2, "push and force both default to false"

    # Then  the build step carries FORCE and neither the verification nor the publish step does
    build_step = text.split("- name: make build-engine ENGINE=${{ matrix.engine }}", 1)[1].split("- name:", 1)[0]
    assert "FORCE: ${{ inputs.force == 'true' && '1' || '' }}" in build_step
    assert "FORCE" not in text.split("run: make push-engine", 1)[1]

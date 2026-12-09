# Testing — the no-skip contract, and how a tracked defect is recorded

The test suite is discovered, not enumerated: `make test-unit` runs every `tests/test_*.py` minus the
dated exclusions in `tests/fixtures/unit-suite.json` (each with a reason, an issue and a date), all
inside the `llgenie/test` image so the gate is byte-identical on the host and in CI. `make ci-unit`
runs it with the registry, skill, Strata, engine-param and trend-list gates beside it.

## No skips, ever — and no `xfail` either

A skipped test is a **loud FAILURE**, not a silent skip, and `xfail` is a **skip**. This repository
has no "known failure" bucket in its gate: a green run must mean every test ran and passed, so a
broken prerequisite can never pass CI while the real behaviour is unverified.

The rule is enforced in `tests/conftest.py`, and it is stated once, above the hooks:

- a **SKIP** is any report pytest marks `skipped`, in any phase and from any cause — `pytest.skip()`,
  `@pytest.mark.skipif`, a conditional skip inside a test, or an `xfail` marker whose test failed
  (pytest reports that as `skipped` with `wasxfail` set);
- an **XFAIL** is not an exemption. Both hooks ask the single `_skip_violation()` predicate, so an
  exemption added to one hook alone reds `tests/test_no_skip_guard.py` and names the hook;
- `pytest_runtest_logreport` owns the call-phase verdict (the failure lands on the test that skipped);
  `pytest_report_teststatus` owns every phase, because a setup-, teardown- or module-level skip
  produces no call-phase report at all;
- `pytest_sessionfinish` makes the exit status follow the contract: mutating a report's outcome only
  changes what the terminal prints, so a recorded violation turns a would-be green session red.

A test that takes an `xfail` marker is still a skipped test, so `make test-unit` exits 1 with
`TEST SKIPPED — no skips allowed (AGENTS.md)` and a `NO-SKIP GUARD: … skipped test(s) failed this
run` line naming it.

## A tracked defect: assert its current behaviour — do not skip it

When a defect is known, tracked in an issue, and its fix is not this change, the test stays in the
gate and asserts the defect's **current** behaviour, with a comment naming the issue:

```python
def test_matrix_residue_is_still_wrong_1073():
    """Locks the behaviour #1073 tracks. Fixing #1073 MUST red this test."""

    # Given the matrix the ternary bug still produces
    row = matrix(models, hardware="RTX 4090")

    # When/Then  the residue is asserted, not skipped: the fix turns this red
    assert row["source"] == "fallback"      # #1073: should be "hub"
```

Fixing the defect reds that test, so its deletion is **forced mechanically** rather than remembered,
and nobody has to trust a marker to disappear on its own. If a prerequisite is genuinely absent, the
answer is not a skip either: provision it (`make download-test-model`, `make install`, `LLAMA_SERVER`)
or assert a behaviour that can run — for example the error message the code returns when it is
missing.

## The test tiers: what the unit suite may touch, and what it may not (issue #6569)

Three tiers, one gate. `make check-test-tiers` (census: `make test-tiers-report`) reads the AST of
every unit-tier module and the wiring of the lanes; it exits 1 on any finding named below.

| Tier | Where it runs | What is real | What is stubbed |
|---|---|---|---|
| **UNIT** | `make test-unit` -> `scripts/ci_unit.py` -> `scripts/unit_tests.py`, inside `llgenie/test` | GitHub, GHCR, the vendored registry, Hugging Face cards and downloads, every product code path | the container daemon only |
| **INTEGRATION** | `.github/workflows/engine-build.yml` on `main`: `make build-engine`, `make test-engine-stage`, `make test-engine-install`, `make test-engine` | the built engine image and its real CLI/binary | nothing |
| **LIVE** | the make targets named by each deferral in `tests/fixtures/unit-suite.json` | model downloads, GPU hardware, served inference | nothing |

**Why the daemon is the only stub.** Four product scripts resolve `RUNTIME =
os.environ.get("RUNTIME") or "docker"` and exec it: `scripts/engine_image.py`, `scripts/ci_images.py`,
`scripts/scanner_image.py`, `scripts/security_scan.py`. A unit test that exercises launch code has to
stand in for that binary — and the stand-in is `scripts/container_stub.py`, the one seam:

```python
from scripts.container_stub import stub_runtime, calls

bin_dir, log = stub_runtime(tmp_path, manifests={"trivy": {"tag": "075106faf4ba"}}, build="0")
monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
monkeypatch.setenv("RUNTIME", "docker")
# ... run the product code ...
assert calls(log) == [["build", "-t", "img"]]     # the argv the product actually issued
```

The product code path is unchanged; only PATH decides what the name `docker` points at. Writing a
second hand-made stub binary is the defect #6568 tracks.

**What the gate checks, and the finding each rule produces:**

- `unit-daemon-exec-unstubbed` — a unit-tier module execs `docker`/`nerdctl`/`podman`/`RUNTIME` with no
  stub marker in scope. String literals that merely quote a recipe are not executions.
- `unit-executes-an-engine-build` — a unit-tier module execs `buildx`, `docker build` or
  `make build-engine`. Building an image is the integration tier.
- `integration-target-unwired` — a target the contract names is not driven by the engine lane.
- `integration-target-in-unit-job` — `scripts/ci_unit.py` runs an engine build/serve/test target.
- `integration-smoke-before-its-build` — a `make test-engine*` step precedes every `make build-engine`
  in the lane, so the CLI smoke has no image to run against.
- `live-target-dangling` — a roster deferral names a make target that no Makefile declares: the check
  is dropped, not deferred.
- `stub-seam-missing`, `contract-not-in-agents-md`, `contract-not-in-profile-soul` — the seam or the
  written contract disappeared.

Measured on `origin/main` `2bd3162c3`: the unit selection is 339 modules, the roster defers 19 with a
target each, and the engine lane runs `build-engine` 3 times, `test-engine-stage` 3,
`test-engine-install` 3 and `test-engine` 12. The two unit modules that did reach a real daemon —
`tests/test_health.py:163` and `tests/test_top_tier_serve.py:203` — are live-tier deferrals, not unit
tests.

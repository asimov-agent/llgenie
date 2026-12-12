"""Hermetic tests for scripts/test_tiers.py (issue #6569).

The tier gate reads the AST of every unit-tier module and asks what it EXECUTES. Each scenario in
openspec/changes/test-tier-contract/specs/test-tier-contract/spec.md has a named test below, and each
test builds a fixture repo in tmp_path so the finding it pins is the ONLY difference from a clean
tree. The last tests run the gate against the real repository: the census and the fact that the
contract is currently satisfied.

No mock of the product: `findings()` is the real function, the fixture files are real files, and the
engine lane is parsed from real YAML-shaped text.
"""
from __future__ import annotations

import json
from pathlib import Path

from scripts import test_tiers as tiers

REPO = Path(__file__).resolve().parent.parent

CLEAN_LANE = """
jobs:
  build:
    steps:
      - run: make build-engine ENGINE=llama
      - run: make test-engine-stage ENGINE=llama
      - run: make test-engine-install ENGINE=llama
      - run: make test-engine ENGINE=llama
"""

CLEAN_ROSTER = {
    "excluded": {
        "tests/test_live_thing.py": {
            "reason": "needs a built engine image",
            "issue": "1110",
            "decided": "2026-12-01",
            "target": "lint",
        }
    }
}


def clean_root(tmp_path: Path, lane: str = CLEAN_LANE) -> Path:
    """A fixture tree that satisfies every tier rule; each test breaks exactly one of them."""
    root = tmp_path / "repo"
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "tests" / "fixtures").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "llgenie-tester").mkdir(parents=True, exist_ok=True)
    (root / "agents" / "llgenie-ci-pipelines-maintainer").mkdir(parents=True, exist_ok=True)
    (root / ".github" / "workflows").mkdir(parents=True, exist_ok=True)
    (root / "scripts" / "container_stub.py").write_text("def stub_runtime(root, **kw): ...\n")
    (root / "scripts" / "ci_unit.py").write_text('STEPS = ["make lint", "make check-wiring"]\n')
    (root / ".github" / "workflows" / "engine-build.yml").write_text(lane)
    (root / "tests" / "fixtures" / "unit-suite.json").write_text(json.dumps(CLEAN_ROSTER))
    (root / "Makefile").write_text("lint:\n\tpython3 -m flake8 scripts\n")
    (root / "AGENTS.md").write_text("## The test tiers: unit stubs the daemon\n\n prose.\n")
    for soul in ("agents/llgenie-tester/SOUL.md", "agents/llgenie-ci-pipelines-maintainer/SOUL.md"):
        (root / soul).write_text("- run `make check-test-tiers` before reporting a tier\n")
    return root


def keys(root: Path) -> list[str]:
    return [f["key"] for f in tiers.findings(root)]


def test_a_unit_module_that_execs_the_daemon_without_the_seam_is_red(tmp_path):
    """Scenario: a unit module execs the daemon without the seam."""
    root = clean_root(tmp_path)
    (root / "tests" / "test_real_docker.py").write_text(
        "import subprocess\n\n\ndef test_launch():\n"
        "    subprocess.run([\"docker\", \"run\", \"--rm\", \"img\"], capture_output=True)\n"
    )
    findings = [f for f in tiers.findings(root) if f["key"] == "unit-daemon-exec-unstubbed"]
    assert findings, "an unstubbed docker exec must be a tier violation"
    assert findings[0]["where"] == "tests/test_real_docker.py:5", findings[0]["where"]


def test_the_same_exec_through_the_stub_seam_is_not_a_finding(tmp_path):
    """The seam is the difference: naming scripts/container_stub.py makes the exec legitimate."""
    root = clean_root(tmp_path)
    (root / "tests" / "test_stubbed_launch.py").write_text(
        "import subprocess\nfrom scripts.container_stub import stub_runtime\n\n\n"
        "def test_launch():\n    stub_runtime('/tmp/stub')\n"
        "    subprocess.run([\"docker\", \"run\", \"--rm\", \"img\"], capture_output=True)\n"
    )
    assert not [f for f in tiers.findings(root) if f["key"] == "unit-daemon-exec-unstubbed"]


def test_prose_about_a_recipe_is_not_an_execution(tmp_path):
    """Scenario: prose about a recipe is not an execution."""
    root = clean_root(tmp_path)
    (root / "tests" / "test_recipe_prose.py").write_text(
        "def test_recipe():\n    recipe = \"docker run --rm img\"\n    assert \"docker run\" in recipe\n"
    )
    assert not [f for f in tiers.findings(root) if f["key"] == "unit-daemon-exec-unstubbed"]


def test_a_unit_module_that_builds_an_engine_is_red(tmp_path):
    """Scenario: the unit tier never builds an engine."""
    root = clean_root(tmp_path)
    (root / "tests" / "test_builds_in_unit.py").write_text(
        "import subprocess\n\n\ndef test_build():\n"
        "    subprocess.run([\"make\", \"build-engine\", \"ENGINE=llama\"], check=True)\n"
    )
    assert "unit-executes-an-engine-build" in keys(root)


def test_an_integration_target_the_lane_never_runs_is_red(tmp_path):
    """Scenario: an integration target nothing runs."""
    lane = CLEAN_LANE.replace("make test-engine-install ENGINE=llama", "echo nothing")
    root = clean_root(tmp_path, lane=lane)
    findings = [f for f in tiers.findings(root) if f["key"] == "integration-target-unwired"]
    assert findings and findings[0]["detail"].count("`test-engine-install`"), findings
    assert all(f["where"] == tiers.ENGINE_LANE for f in findings)


def test_the_unit_job_carrying_an_engine_target_is_red(tmp_path):
    """Scenario: the unit job carries an engine target."""
    root = clean_root(tmp_path)
    (root / "scripts" / "ci_unit.py").write_text('STEPS = ["make lint", "make test-engine"]\n')
    assert "integration-target-in-unit-job" in keys(root)


def test_a_smoke_that_precedes_its_build_is_red_and_the_order_that_works_is_not(tmp_path):
    """Scenario: the smoke precedes its build."""
    broken = """
jobs:
  build:
    steps:
      - run: make test-engine ENGINE=llama
      - run: make build-engine ENGINE=llama
"""
    assert "integration-smoke-before-its-build" in keys(clean_root(tmp_path, lane=broken))
    assert "integration-smoke-before-its-build" not in keys(clean_root(tmp_path))


def test_a_deferral_whose_target_no_longer_exists_is_red(tmp_path):
    """Scenario: a deferral whose target no longer exists."""
    root = clean_root(tmp_path)
    roster = json.loads((root / "tests" / "fixtures" / "unit-suite.json").read_text())
    roster["excluded"]["tests/test_live_thing.py"]["target"] = "test-gone"
    (root / "tests" / "fixtures" / "unit-suite.json").write_text(json.dumps(roster))
    assert "live-target-dangling" in keys(root)


def test_the_stub_seam_itself_being_absent_is_red(tmp_path):
    root = clean_root(tmp_path)
    (root / "scripts" / "container_stub.py").write_text("")
    assert "stub-seam-missing" in keys(root)


def test_documentation_drift_is_a_red_gate(tmp_path):
    """Scenario: the rule is written down, and its loss reddens the gate."""
    root = clean_root(tmp_path)
    assert keys(root) == [], "the clean fixture must be green"
    (root / "AGENTS.md").write_text("## Some other rule\n")
    assert "contract-not-in-agents-md" in keys(root)
    (root / "AGENTS.md").write_text("## The test tiers: unit stubs the daemon\n")
    (root / "agents" / "llgenie-tester" / "SOUL.md").write_text("I test things.\n")
    assert "contract-not-in-profile-soul" in keys(root)


def test_the_unit_roster_is_what_the_aggregator_selects():
    """The tier gate reads the same selection `scripts/unit_tests.py` runs, not a hand-kept list."""
    units = tiers.unit_modules(REPO)
    excluded = tiers.live_targets(REPO)
    assert len(units) > 300, f"the hermetic selection is {len(units)} modules"
    assert not (set(units) & set(excluded)), "an excluded module cannot be in the unit tier"
    assert all(p.startswith("tests/") for p in units)


def test_every_unit_tier_daemon_exec_in_the_repo_is_stubbed():
    """The measured claim of the contract: no unit-tier module reaches a real daemon."""
    offenders = [f for f in tiers.unit_findings(REPO, tiers.unit_modules(REPO))
                 if f["key"] == "unit-daemon-exec-unstubbed"]
    assert not offenders, offenders
    live = tiers.live_targets(REPO)
    live_names = {p.rsplit("/", 1)[-1] for p in live}
    assert {"test_health.py", "test_top_tier_serve.py"} <= live_names, (
        "the modules that exec the real daemon are live-tier deferrals, not unit tests"
    )


def test_the_integration_tier_is_wired_in_the_engine_lane():
    """Each named integration target is actually driven by engine-build.yml."""
    wired = tiers.integration_targets(REPO)
    assert set(wired) == set(tiers.INTEGRATION_TARGETS)
    assert all(count > 0 for count in wired.values()), wired
    assert "build-engine" not in tiers.unit_job_steps(REPO)
    assert not [s for s in tiers.unit_job_steps(REPO)
                if s in tiers.INTEGRATION_TARGETS or "build-engine" in s or "serve" in s]


def test_every_live_deferral_names_a_target_that_exists():
    """Every roster deferral points at a make target the Makefile tree declares."""
    live = tiers.live_targets(REPO)
    assert len(live) >= 19, f"the roster defers {len(live)} modules"
    dangling = [f for f in tiers.findings(REPO) if f["key"] == "live-target-dangling"]
    assert not dangling, dangling

#!/usr/bin/env python3
"""Every bot leg must load its contract from a Hermes project skill (issue #577).

The rule these tests lock: a leg's inline prompt is a pointer plus its parameters, and the rules it
runs under are `.hermes/skills/<name>/SKILL.md` — the layout Hermes discovers from a trusted
checkout — preloaded with `hermes -s <name>`. The guard is `scripts/check_agent_skills.py`; these
tests drive the REAL script, both against this tree and against fixture trees that carry each shape
the guard exists to catch (the failure shapes, one per test, never a happy-path-only suite).

The proof that Hermes actually LOADS the skill for a bot is not here: it needs hermes-agent's own
preload path and runs in `tests/test_agent_skills_live.py` (`make test-agent-skills-live`).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
from conftest import ci_unit_expanded, makefiles_text  # noqa: E402  (include-resolving reader + ci-unit seam reader, issue #2675)

from scripts import check_agent_skills as guard

AGENTS = "# AGENTS.md\n\n## A bot's behaviour lives in its project skill\n"

GOOD_SKILL = """---
name: {name}
description: A fixture skill named {name}.
---

# {name}

## Inputs

- a fixture input

## Output

- a fixture output

## Rules

- a fixture rule
"""


def make_tree(tmp_path: Path, makefile: str, skills: dict[str, str] | None = None,
              agents: str | None = AGENTS) -> Path:
    """A minimal tree the guard can read: a Makefile, `.hermes/skills/`, AGENTS.md."""
    root = tmp_path / "tree"
    (root / "scripts").mkdir(parents=True, exist_ok=True)
    (root / "Makefile").write_text(makefile, encoding="utf-8")
    for name, body in (skills or {}).items():
        d = root / ".hermes" / "skills" / name
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(body, encoding="utf-8")
    if agents is not None:
        (root / "AGENTS.md").write_text(agents, encoding="utf-8")
    return root


def leg_line(prompt: str = "Follow the preloaded skill demo.",
             skills: str = "demo,bot-unattended") -> str:
    """A recipe line shaped like the real legs: `hermes -z "<pointer>" -s <names> …`."""
    preload = f" -s {skills}" if skills else ""
    return f'\thermes -z "{prompt}"{preload} $(nous-alias) --reasoning low --yolo\n'


def phony_block(makefile: str) -> str:
    """The `.PHONY:` declarations, with their backslash continuations joined — one block."""
    out: list[str] = []
    inside = False
    for line in makefile.splitlines():
        if line.startswith(".PHONY:"):
            inside = True
        if inside:
            out.append(line)
            if not line.rstrip().endswith("\\"):
                inside = False
    return "\n".join(out)


def keys(root: Path) -> set[str]:
    return {item["key"] for item in guard.findings(root)}


# --------------------------------------------------------------------------- this tree passes


def test_this_tree_passes_the_gate():
    """The repository's own legs and skills satisfy the contract."""

    # Given this repository as it is checked out
    # When  the guard reads it
    # Then  it finds nothing, and it read the legs (a vacuous pass would find no leg at all)
    assert guard.findings(REPO) == [], "\n".join(guard.report(REPO).splitlines())
    legs = guard.iter_legs(REPO)
    assert len(legs) >= 8, f"only {len(legs)} agent leg(s) found: the scan reads nothing"
    assert all(leg["skills"] for leg in legs)


def test_engine_host_skill_states_the_arm_rule():
    """The engine HOST skill agrees with SOUL.md: arm an OWN PR, never a peer's (#3484)."""

    # Given the engine HOST skill as it is checked out
    # When  the semantic arm-rule assertion reads it
    # Then  the abolished "never arm" clause is gone and every required rule is present
    body = (REPO / ".hermes" / "skills" / guard.ARM_RULE_SKILL / "SKILL.md").read_text(encoding="utf-8")
    assert guard.arm_rule_findings(body) == []
    assert guard.ARM_RULE_SKILL in guard.HOST_SKILLS
    for section in guard.REQUIRED_SECTIONS:
        assert section in body, f"{section} missing from the engine host skill"


def test_restoring_the_never_arm_clause_reds_the_gate(tmp_path):
    """Negative control: putting the abolished clause back reds the SAME gate (#3484)."""

    # Given the corrected HOST skill with the old clause restored
    body = (REPO / ".hermes" / "skills" / guard.ARM_RULE_SKILL / "SKILL.md").read_text(encoding="utf-8")
    restored = body + (
        "\n- **Never merge, and never arm auto-merge — everything is the owner's decision.** "
        "This lane holds merge AND arm for the owner — it does not arm the way tester-style lanes "
        "do.\n"
    )
    assert guard.arm_rule_findings(restored), "the negative control must be refused"

    # When  the real guard reads a tree carrying that restored text
    # Then  the semantic finding is raised under the engine HOST skill's own path
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      guard.ARM_RULE_SKILL: restored})
    items = guard.findings(root)
    assert any(i["key"] == "skill-arm-rule" and "llgenie-engine-improver" in i["where"]
               for i in items), items


# --------------------------------------------------------------------------- the failure shapes


def test_a_leg_without_a_preload_is_refused(tmp_path):
    """A leg that preloads no skill is a leg whose rules are inline again."""

    # Given a Makefile whose leg names no skill
    # When  the guard runs
    # Then  the leg is a finding, not a style note
    root = make_tree(tmp_path, leg_line(skills=""),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    assert "leg-no-skill" in keys(root)


def test_a_leg_naming_a_missing_skill_is_refused(tmp_path):
    """`-s issue-triage` with no such directory runs with no contract and reports success."""

    # Given a leg that preloads a skill the tree does not carry
    # When  the guard runs
    # Then  it names the leg and the missing skill
    root = make_tree(tmp_path, leg_line(skills="ghost,bot-unattended"),
                     {"bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    items = guard.findings(root)
    assert "leg-unknown-skill" in {i["key"] for i in items}
    assert any("ghost" in i["detail"] for i in items if i["key"] == "leg-unknown-skill")


def test_a_leg_that_forgets_the_unattended_skill_is_refused(tmp_path):
    """A detached run that asks a question exits 3 and reports "changed nothing"."""

    # Given a leg that preloads only its own skill
    # When  the guard runs
    # Then  the missing unattended preload is a finding
    root = make_tree(tmp_path, leg_line(skills="demo"),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    assert "leg-no-unattended" in keys(root)


def test_a_prompt_over_the_pointer_budget_is_refused(tmp_path):
    """A rulebook creeping back into the recipe is exactly what this change removed."""

    # Given a leg whose prompt is a rulebook again
    # When  the guard runs
    # Then  the over-budget prompt is a finding
    long_prompt = "Load AGENTS.md for rules. " + ("and do this too. " * 40)
    root = make_tree(tmp_path, leg_line(prompt=long_prompt),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    items = guard.findings(root)
    assert "leg-prompt-budget" in {i["key"] for i in items}
    assert any(str(guard.PROMPT_BUDGET) in i["detail"] for i in items
               if i["key"] == "leg-prompt-budget")


def test_the_unattended_contract_is_not_inlined_again(tmp_path):
    """The contract lives once, in the skill; a prompt that repeats it is the duplication."""

    # Given a leg that inlines the unattended rule it also preloads
    # When  the guard runs
    # Then  the inline copy is a finding
    root = make_tree(tmp_path, leg_line(prompt="NEVER ask a question and never wait."),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    assert "leg-inline-unattended" in keys(root)


def test_a_skill_whose_name_disagrees_with_its_directory_is_refused(tmp_path):
    """`-s` resolves by the frontmatter name, so a mismatch preloads nothing."""

    # Given a skill directory whose frontmatter names something else
    # When  the guard runs
    # Then  the mismatch is a finding
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="something-else"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    assert "skill-name" in keys(root)


def test_a_skill_missing_a_section_is_refused(tmp_path):
    """A contract without `Rules` leaves the agent to guess what it must not do."""

    # Given a skill with no Rules section
    # When  the guard runs
    # Then  the missing section is a finding
    body = """---
name: demo
description: A fixture skill.
---

# demo

## Inputs

- a fixture input

## Output

- a fixture output
"""
    root = make_tree(tmp_path, leg_line(),
                     {"demo": body, "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    items = guard.findings(root)
    assert "skill-section" in {i["key"] for i in items}
    assert any("## Rules" in i["detail"] for i in items if i["key"] == "skill-section")


def test_a_decorated_section_heading_is_not_the_section(tmp_path):
    """`## Rules for reviewers` is not `## Rules`: the gate matches the heading, not a substring."""

    # Given a skill whose heading is decorated rather than the contract's own
    # When  the guard runs
    # Then  the section counts as missing (issue #805)
    body = GOOD_SKILL.format(name="demo").replace("## Rules", "## Rules for reviewers")
    root = make_tree(tmp_path, leg_line(),
                     {"demo": body, "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    items = guard.findings(root)
    assert "skill-section" in {i["key"] for i in items}
    assert any("## Rules" in i["detail"] for i in items if i["key"] == "skill-section")


def test_a_skill_nothing_preloads_is_reported(tmp_path):
    """A contract no leg loads is dead weight, not a rule."""

    # Given a skill directory no leg names
    # When  the guard runs
    # Then  it is reported as unused
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      "orphan": GOOD_SKILL.format(name="orphan")})
    assert "skill-unused" in keys(root)


def test_a_named_host_skill_needs_no_leg(tmp_path):
    """A GPU-host operator loop has no CI leg; admission by NAME keeps the exception reviewable."""

    # Given a tree carrying a skill no leg preloads, whose name is in HOST_SKILLS
    # When  the guard runs
    # Then  it is NOT dead weight, because an operator on a host loads it
    assert guard.HOST_SKILLS, "HOST_SKILLS is empty: this test would pass vacuously"
    host = sorted(guard.HOST_SKILLS)[0]
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      host: GOOD_SKILL.format(name=host)})
    assert "skill-unused" not in keys(root)


def test_a_host_skill_still_owes_its_contract_sections(tmp_path):
    """Exemption is from the unused rule ONLY: a host skill without Rules is still a hole."""

    # Given a host skill that lost its Rules section
    # When  the guard runs
    # Then  the missing section is a finding, exactly as for a bot's skill
    host = sorted(guard.HOST_SKILLS)[0]
    body = GOOD_SKILL.format(name=host).replace("## Rules", "## Notes")
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      host: body})
    items = guard.findings(root)
    assert "skill-section" in {i["key"] for i in items}
    assert any(host in i["where"] for i in items if i["key"] == "skill-section")


def test_a_host_skill_is_exempt_from_the_unused_rule(tmp_path, monkeypatch):
    """A skill no leg can preload is a HOST skill, admitted by name — not dead weight (issue #805)."""

    # Given a skill no leg names, admitted by name in HOST_SKILLS
    # When  the guard runs
    # Then  the unused-skill rule does not fire for it
    monkeypatch.setattr(guard, "HOST_SKILLS", frozenset({"operator-loop"}))
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      "operator-loop": GOOD_SKILL.format(name="operator-loop")})
    items = guard.findings(root)
    assert "skill-unused" not in {i["key"] for i in items}
    assert not any("operator-loop" in i["where"] for i in items), items


def test_a_host_skill_admitted_by_name_still_owes_its_contract(tmp_path, monkeypatch):
    """Admission is by NAME, never by shape: a host skill owes Inputs/Output/Rules like any other."""

    # Given an admitted host skill that is missing `Rules`
    # When  the guard runs
    # Then  the hole in the contract is still a finding
    monkeypatch.setattr(guard, "HOST_SKILLS", frozenset({"operator-loop"}))
    body = GOOD_SKILL.format(name="operator-loop").replace("## Rules\n\n- a fixture rule\n", "")
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      "operator-loop": body})
    items = guard.findings(root)
    assert "skill-section" in {i["key"] for i in items}
    assert any("## Rules" in i["detail"] for i in items if i["key"] == "skill-section")


def test_this_tree_admits_the_architecture_pass_host_skill():
    """The architecture pass is in the tree, reported as a host skill, and its rules survive."""

    # Given this repository as it is checked out
    # When  the guard reports
    # Then  the host skill is admitted by name and carries the measurement rule
    assert "llgenie-architecture-pass" in guard.HOST_SKILLS
    report = guard.report(REPO)
    assert "llgenie-architecture-pass: host-skill" in report, report
    body = (REPO / ".hermes" / "skills" / "llgenie-architecture-pass" / "SKILL.md").read_text(encoding="utf-8")
    assert "commits/main" in body, "the sha rule must name the API, not the checkout"
    assert "never the working checkout" in body
    for section in guard.REQUIRED_SECTIONS:
        assert section in body, f"{section} missing from the host skill"


def test_this_tree_admits_the_pr_rebase_host_skill():
    """The PR-rebase skill is admitted by name and reports as a host skill (issue #818)."""

    # Given this repository as it is checked out
    # When  the guard reports
    # Then  the third host skill is admitted by name and carried the split contract
    assert "llgenie-pr-rebase" in guard.HOST_SKILLS
    report = guard.report(REPO)
    assert "llgenie-pr-rebase: host-skill" in report, report
    body = (REPO / ".hermes" / "skills" / "llgenie-pr-rebase" / "SKILL.md").read_text(encoding="utf-8")
    assert "rebase-conflict" in body, "the inner half must be named, not hidden"
    assert "never restate" in body, "the split contract must forbid restating the inner half"
    assert "force-with-lease" in body, "the leading-tuple lease form must be the committed one"
    assert "no checks at all" in body, "the zero-checks-on-a-conflicting-PR fact must survive"
    for section in guard.REQUIRED_SECTIONS:
        assert section in body, f"{section} missing from the PR-rebase host skill"


def test_pr_rebase_name_removal_turns_it_unused():
    """The name in HOST_SKILLS is the admission: deleting it makes the skill dead weight."""

    # Given the PR-rebase skill admitted ONLY by its HOST_SKILLS name
    # When  the name is removed from that frozenset
    # Then  the skill is reported unused (a finding), because no leg preloads it
    pruned = frozenset(n for n in guard.HOST_SKILLS if n != "llgenie-pr-rebase")
    items = _findings_with_hosts(pruned)
    assert any(i["key"] == "skill-unused" and "llgenie-pr-rebase" in i["where"] for i in items), items


def test_pr_rebase_rules_removal_is_a_finding(tmp_path):
    """The host skill still owes ## Rules: deleting it is a contract hole, not a review note."""

    # Given a tree carrying the PR-rebase skill whose ## Rules section was deleted
    # When  the guard runs
    # Then  the missing section is a finding under the skill's own path
    body = (REPO / ".hermes" / "skills" / "llgenie-pr-rebase" / "SKILL.md").read_text(encoding="utf-8")
    stripped = body.replace("\n## Rules\n", "\n## Notes\n")
    assert "## Notes" in stripped, "the replace must land (the section heading is present to strip)"
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended"),
                      "llgenie-pr-rebase": stripped})
    items = guard.findings(root)
    assert any(i["key"] == "skill-section" and "llgenie-pr-rebase" in i["where"]
               and "## Rules" in i["detail"] for i in items), items


def _findings_with_hosts(hosts):
    """Run findings with a substitute HOST_SKILLS without mutating the imported guard."""
    import scripts.check_agent_skills as g2
    saved = g2.HOST_SKILLS
    try:
        g2.HOST_SKILLS = hosts
        return g2.findings(REPO)
    finally:
        g2.HOST_SKILLS = saved


def test_the_retired_rules_file_is_refused(tmp_path):
    """One mechanism: the fix bot's rules are the `pr-fix` skill, not a second file."""

    # Given a tree that carries scripts/fix_bot_rules.md again
    # When  the guard runs
    # Then  it is refused
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")})
    (root / "scripts" / "fix_bot_rules.md").write_text("# rules\n", encoding="utf-8")
    assert "rules-file" in keys(root)


def test_agents_md_must_state_the_rule(tmp_path):
    """Deleting the rule that a bot's behaviour lives in its skill must not be silent."""

    # Given an AGENTS.md without the heading
    # When  the guard runs
    # Then  the rule's disappearance is a finding
    root = make_tree(tmp_path, leg_line(),
                     {"demo": GOOD_SKILL.format(name="demo"),
                      "bot-unattended": GOOD_SKILL.format(name="bot-unattended")},
                     agents="# AGENTS.md\n\nnothing about skills\n")
    assert "agents-md" in keys(root)


# --------------------------------------------------------------------------- wiring and the seam


def test_the_gate_is_wired_into_ci_unit_and_make():
    """A guard no CI job runs is a defect, not a spare part."""

    # Given the Makefile (the top + its mk/*.mk includes — check-agent-skills lives behind the include)
    makefile = makefiles_text()

    # When  the gate's target, its help line, its .PHONY entry and its CI stage are read
    # Then  all four exist and `make -n` prints the real command
    assert "check-agent-skills: ## " in makefile
    assert "check-agent-skills" in phony_block(makefile), "the target must be declared .PHONY"
    assert "\t$(MAKE) check-agent-skills\n" in ci_unit_expanded()
    printed = subprocess.run(["make", "-n", "check-agent-skills"], cwd=REPO,
                             capture_output=True, text=True, check=True).stdout
    assert "python3 scripts/check_agent_skills.py check" in printed


def test_the_agent_image_registers_the_skills_directory():
    """Hermes reads skills from its home + `skills.external_dirs`; the image registers the repo's."""

    # Given the agent image's install script
    script = (REPO / "scripts" / "install_hermes_ci.sh").read_text(encoding="utf-8")

    # When  its skill-registration section is read
    # Then  it points Hermes at the checkout's `.hermes/skills` and proves the value landed
    assert "hermes_skills_register.py" in script
    assert "/repo/.hermes/skills" in script
    assert "--check" in script, "the build must read the value back, not assume it landed"


def test_the_fix_bot_preloads_its_contract_instead_of_inlining_it():
    """The fix loop used to `cat` its rules into the prompt; now it preloads the skill."""

    # Given the fix loop script
    script = (REPO / "scripts" / "fix_loop.sh").read_text(encoding="utf-8")

    # When  its agent command and prompt builder are read
    # Then  the command preloads the skills and the prompt no longer carries the rules
    assert "-s pr-fix,bot-unattended" in script
    assert 'cat "$RULES"' not in script
    assert "Follow the preloaded skills" in script


def test_the_rebase_prompt_no_longer_restates_the_rules():
    """The conflict prompt carries the conflict; the rules are the preloaded skill."""

    # Given the rebase bot's prompt builder
    script = (REPO / "scripts" / "rebase_bot.sh").read_text(encoding="utf-8")

    # When  it is read
    # Then  it points at the preloaded skill instead of restating the hard rules
    assert "preloaded skills rebase-conflict" in script
    assert "HARD RULES: preserve BOTH sides" not in script


# --------------------------------------------------------------------------- the registration


def test_the_register_script_writes_a_yaml_list_any_hermes_reads(tmp_path):
    """`hermes config set` differs across versions; the script writes the shape both read."""

    # Given an empty Hermes home
    home = tmp_path / "home"
    skill_dir = tmp_path / "checkout" / ".hermes" / "skills"

    # When  the registration script runs on it
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_skills_register.py"),
                        "--home", str(home), "--dir", str(skill_dir)],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr

    # Then  config.yaml holds a LIST under skills.external_dirs (not a JSON string)
    text = (home / "config.yaml").read_text()
    assert "external_dirs:" in text
    assert f"- {skill_dir}" in text
    assert '"[\\"' not in text, "a JSON string is what the pinned CLI misreads as ONE directory"

    # And  --check accepts it, and is idempotent (a second run does not duplicate the entry)
    check = subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_skills_register.py"),
                            "--home", str(home), "--dir", str(skill_dir), "--check"])
    assert check.returncode == 0
    subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_skills_register.py"),
                    "--home", str(home), "--dir", str(skill_dir)], check=True,
                   capture_output=True)
    assert (home / "config.yaml").read_text().count(str(skill_dir)) == 1


def test_an_unregistered_home_fails_the_check(tmp_path):
    """A build that trusts a registration that did not land is the silent failure this closes."""

    # Given a Hermes home with no registration
    home = tmp_path / "home"
    home.mkdir()

    # When  --check runs
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_skills_register.py"),
                        "--home", str(home), "--dir", str(tmp_path / "skills"), "--check"],
                       capture_output=True, text=True)

    # Then  it exits 1 and names the consequence
    assert r.returncode == 1
    assert "preload no skill" in r.stderr


def test_a_broken_config_is_refused_not_overwritten(tmp_path):
    """Silently rewriting a config we cannot parse would drop whatever it held."""

    # Given a config.yaml that is not a mapping
    home = tmp_path / "home"
    home.mkdir()
    (home / "config.yaml").write_text("- just\n- a list\n")

    # When  the registration runs
    r = subprocess.run([sys.executable, str(REPO / "scripts" / "hermes_skills_register.py"),
                        "--home", str(home), "--dir", str(tmp_path / "skills")],
                       capture_output=True, text=True)

    # Then  it refuses, exit 2, and leaves the file alone
    assert r.returncode == 2
    assert "not a YAML mapping" in r.stderr
    assert (home / "config.yaml").read_text() == "- just\n- a list\n"


def test_a_skill_list_from_a_make_variable_is_expanded(tmp_path):
    """A leg cannot carry a literal comma inside `$(call scrubbed_run,…)` (issue #641), so its `-s`
    list comes from a Makefile variable — the guard must expand that the way make would."""

    # Given a Makefile that assigns the list, and a leg that references it
    (tmp_path / "Makefile").write_text("LEG_SKILLS := alpha,beta\nleg:\n\thermes -z \"go\" -s $(LEG_SKILLS) --yolo\n")
    legs = guard.iter_legs(tmp_path)

    # When  the legs are read
    # Then  both names are seen, not the literal `$(LEG_SKILLS)`
    assert legs and legs[0]["skills"] == ["alpha", "beta"], legs


def test_the_variable_expansion_is_bounded_and_safe(tmp_path):
    """An unknown or self-referential variable must not loop or invent a name."""

    # Given an assignment that refers to itself and one that does not exist
    values = {"LOOP": "$(LOOP)", "GOOD": "gamma"}

    # When  the text is expanded
    out = guard.expand_make("-s $(LOOP),$(GOOD),$(MISSING)", values)

    # Then  the known one is replaced and the others are left alone
    assert "$(GOOD)" not in out and ",gamma," in out
    assert "$(MISSING)" in out


def test_the_planner_carries_the_engine_domain_ownership_reference():
    """The planner's delegation walk routes `component:engine` work by label (#2270)."""

    # Given the shipped routing reference under the planner's orchestration skill
    ref = (REPO / "agents" / "llgenie-planner" / "skills" / "llgenie-bot-orchestration"
           / "references" / "engine-domain-ownership.md").read_text(encoding="utf-8")

    # Then it states the two-job split and names the targets that prove it
    assert "make engine-bump-plan" in ref and "make render-engine-skill-gap" in ref
    assert "spawn-engine-skill-issues" in ref
    # …the routing key and the owner lane it dispatches to
    assert "component:engine" in ref and "llgenie-engine-improver" in ref
    # …the spawned-issue label triple the writer in scripts/engine_skill_gap.py produces
    soul_gap = (REPO / "scripts" / "engine_skill_gap.py").read_text(encoding="utf-8")
    assert 'ENGINE_DOMAIN_LABEL = "component:engine"' in soul_gap
    # …and the negative control beside the table: the gate SCRIPT is not the engine lane's
    assert "llgenie-ci-pipelines-maintainer" in ref and "GATE SCRIPT" in ref

    # And the skill links the reference from its delegation walk
    skill = (REPO / "agents" / "llgenie-planner" / "skills" / "llgenie-bot-orchestration"
             / "SKILL.md").read_text(encoding="utf-8")
    assert "references/engine-domain-ownership.md" in skill

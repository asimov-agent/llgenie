## ADDED Requirements

### Requirement: checkout skills are part of the agent image

The agent image build MUST hash `.hermes/skills`, copy it to `/repo/.hermes`, and register it in every provisioned lane profile after provisioning.

#### Scenario: a bot skill is added or changed

- GIVEN a changed `.hermes/skills/<name>/SKILL.md`
- WHEN the agent image tag is computed
- THEN the tag changes and the built image carries that skill at `/repo/.hermes/skills/<name>/SKILL.md`

### Requirement: the build asserts the exact leg resolution shape

The build MUST run `hermes -p llgenie-planner skills list` with no `--source local` filter and fail when any skill preloaded by a bot leg is missing.

#### Scenario: a checkout skill is not registered

- GIVEN a profile config without `/repo/.hermes/skills` in `skills.external_dirs`
- WHEN the agent image is built
- THEN the unfiltered skills-list assertion fails the build
- AND no `unknown_skill` has to be discovered in a bot run

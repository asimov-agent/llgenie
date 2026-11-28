# Agent image resolves checkout skills for bot legs (#3132)

The agent image registered `/repo/.hermes/skills` in `install_hermes_ci.sh` before `provision_agent_profiles.py` had created any `profiles/<lane>/config.yaml`. The glob matched nothing, so plain `hermes -p <lane> -s issue-triage,bot-unattended` died with `unknown_skill` in issue-bot, fix-bot and rebase-bot legs.

The checkout skill tree is now a hashed image input (`scripts/ci_images.py`), copied to `/repo/.hermes`, and registration runs in its own step after provisioning. That step checks every profile config and asserts, with the exact unfiltered invocation `hermes -p llgenie-planner skills list`, that every skill a bot leg preloads with `-s` is present.

Proof: three new regressions fail on the old tree (`ValueError: substring not found` / two assertion failures) and pass on the fixed tree (`51 passed`); a real `docker build` of the agent image succeeded at the new step; a runtime leg in that built image lists `issue-triage` and `bot-unattended` as `external` skills with `external_dirs: [/repo/.hermes/skills]`. No gate weakened, no live run cancelled, no hand merge.

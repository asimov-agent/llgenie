# Bot credentials

## ADDED Requirements

### Requirement: A make step that reaches `gh` declares its credential

A workflow step that runs a make target whose recipe — transitively, through the scripts that recipe
runs — invokes the GitHub CLI MUST declare a credential (`GH_TOKEN` or `GITHUB_TOKEN`) at step, job
or workflow level. The judgement is derived from the tree, never from a literal roster (issue #5884).

#### Scenario: A make step that reaches gh names its credential

Given every workflow in this repository,
when each step's make targets are walked into the recipes and scripts those recipes run,
then no step that reaches `gh` relies on an ambient token.

Then: `tests/test_bot_write_tokens.py::test_a_make_step_that_reaches_gh_declares_a_credential`.

#### Scenario: The scan is derived, so a new step is named automatically

Given a fixture step that runs `make probe-gh` whose recipe shells out to `gh` with no env block,
when the derived scan runs on that tree,
then the step is named, and declaring the token greens it.

Then: `tests/test_bot_write_tokens.py::test_negative_control_a_tokenless_make_step_reaching_gh_is_named`.

#### Scenario: A pushing step keeps the owner PAT

Given a step whose recipe pushes a branch,
when its credential is read,
then the push credential is the owner PAT (a `GITHUB_TOKEN` push starts no workflows, #493), while
the added `GH_TOKEN` covers only the CLI calls.

Then: `tests/test_bot_write_tokens.py::test_a_push_still_uses_the_owner_pat`.

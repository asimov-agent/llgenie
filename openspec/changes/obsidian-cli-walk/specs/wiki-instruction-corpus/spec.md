## ADDED Requirements

### Requirement: The agent-wiki is traversable through the Obsidian CLI

The repository SHALL provide make targets that install, report and walk the `agent-wiki/` vault
with the official Obsidian CLI, so a lane can answer a wiki question with one command instead of a
grep sweep. Targets that need a GUI are host-only and no CI job SHALL invoke them; the ones that
need only a hash or a file (verify, skill) SHALL run in `ci-unit`.

#### Scenario: A host with Obsidian installed reports its CLI state

- **Given** a host where an Obsidian binary exists and the CLI flag is off in the app config
- **When** `make obsidian-cli-report` runs
- **Then** the report names the binary, the version it answered with, `cli: off`, and the vaults
  registered, and exits 0

#### Scenario: Install is idempotent

- **Given** a host where `make obsidian-cli-install` has already run once
- **When** it runs a second time
- **Then** the config is unchanged, `cli` is on, and `agent-wiki/` is still registered as a vault,
  with exit code 0

#### Scenario: Install succeeds while the app is closed

- **Given** a launcher that answers `Unable to connect to the Obsidian main process`
- **When** `make obsidian-cli-install` runs
- **Then** the launcher is written, `cli` is on, `agent-wiki/` is registered, the target exits 0
  and names `make obsidian-cli-start` as the step that opens the app for a walk

#### Scenario: A missing binary fails with a named reason

- **Given** a host with no Obsidian binary on PATH and no `/usr/lib/obsidian/app.asar`
- **When** `make obsidian-cli-report` runs
- **Then** the script exits non-zero and names the paths it searched

### Requirement: A walk never presents an Obsidian error as data

The script SHALL classify every way the CLI cannot answer (no binary, CLI disabled, app not
running, unknown command, Electron's GPU process unusable) and exit non-zero with that reason,
rather than printing the Obsidian error text as if it were a result.

#### Scenario: The host's Electron cannot boot

- **Given** a launcher that answers `GPU process isn't usable. Goodbye.`
- **When** `obsidian_cli.py walk query=orphan` runs against it
- **Then** the exit code is non-zero and the reason is `gpu-unusable`, not a timeout

#### Scenario: The CLI is disabled

- **Given** a stub binary that answers `Command line interface is not enabled. Please turn it on in
  Settings > General > Advanced.`
- **When** `obsidian_cli.py walk query=orphan` runs against it
- **Then** the exit code is non-zero and the reason is `cli-disabled`

#### Scenario: The app is not running

- **Given** a stub binary that answers `Vault not found.` with no registered vault
- **When** `obsidian_cli.py walk query=orphan` runs against it
- **Then** the exit code is non-zero and the reason names the vault that is not registered

### Requirement: The lane is documented where the corpus is maintained

`make check-wiring` SHALL pass with the walk script reached by CI through its own tests, and the
documentation-maintainer skill SHALL name the targets and the app-running precondition.

#### Scenario: The wiring gate sees the script reached by CI

- **Given** a tree that contains `scripts/obsidian_cli.py` and `tests/test_obsidian_cli.py`
- **When** `make check-wiring` runs
- **Then** it exits 0, because the script is CI-reachable through its test and no target help line
  claims CI coverage that no job delivers

### Requirement: Every binary the walk executes is pinned and hash-verified

The repository SHALL record, in `data/vendor/obsidian/manifest.json`, the release, url, ref and
sha256 of every Obsidian artefact the lane runs, and SHALL verify those hashes before executing
them. `make check-obsidian-pin` SHALL exit non-zero on any mismatch.

#### Scenario: A tampered artefact is refused

- **Given** a vendored `app.asar` whose bytes differ from the sha256 the manifest records
- **When** `make check-obsidian-pin` runs
- **Then** it exits non-zero and names the artefact and the hash it expected

#### Scenario: A tree that never fetched the core still passes the pin gate

- **Given** a CI checkout with no `build/obsidian/` (the core is marked `committed: false`,
  issue #2484) and every committed artefact intact
- **When** `make check-obsidian-pin` runs
- **Then** it exits 0: the gate is hash-vs-pin, and a core the tree cannot carry is not a mismatch

#### Scenario: The installed command re-checks its own pin

- **Given** `make obsidian-cli-install` has written `~/.local/bin/obsidian-cli`
- **When** that command is invoked with an asar whose hash no longer matches the manifest
- **Then** it exits 1 and prints that it refuses to run an unverified binary

### Requirement: The agent's obsidian skill matches the connector and is proven to load

The `llgenie-planner` obsidian skill SHALL name every verb the connector offers and only make
targets the Makefile defines, and its live profile copy SHALL equal the tree copy. `make
check-obsidian-skill` SHALL fail RED on either drift, and a CI job SHALL feed the skill to Hermes'
own preload seam rather than reading the file.

#### Scenario: A verb the code offers but the skill never names

- **Given** a connector verb that the obsidian skill does not mention
- **When** `make check-obsidian-skill` runs
- **Then** it exits non-zero and names the verb

#### Scenario: Hermes loads the skill before the model's first turn

- **Given** the checkout's `agents/llgenie-planner/skills/note-taking/obsidian` registered with
  Hermes the way the agent image registers it
- **When** `agent.skill_commands.build_preloaded_skills_prompt` is called with the skill name in the
  `agents-read` job
- **Then** the prompt the model receives contains every connector verb and the `obsidian-cli-walk`
  target, and the test exits 0

# 2026-12-06 — the agent-wiki is walked with the pinned Obsidian CLI

Issue #6345. The corpus is 1,240 dated notes; `grep` forces a full-body scan for every question
about it. Obsidian ships a command-line interface inside the app that reads the vault through its
own link graph, so this lane pins that binary in the repo, wraps it in Make targets, and makes the
planner's `obsidian` skill speak it. There is no MCP server: the CLI is the app's own binary.

## What was measured on the host

Obsidian 1.15.1, Arch wrapper `/usr/bin/obsidian` (344 bytes, `exec electron43
/usr/lib/obsidian/app.asar $OBSIDIAN_USER_FLAGS "$@"`):

- the CLI is **off by default**: the first call answers `Command line interface is not enabled.
  Please turn it on in Settings > General > Advanced.`
- the wrapper's own flags reach argv and the CLI reads them as commands:
  `Error: Command "-disable-gpu" not found.` The working spelling is
  `electron43 /usr/lib/obsidian/app.asar <command>`.
- errors exit 0: `Error: File "…" not found.` returns rc 0, so every verdict is read from text,
  never from the return code.
- `app.asar` is 73,443 bytes and is only a **loader**: it picks `obsidian.asar` next to itself or the
  newest `obsidian-<version>.asar` in the data dir. The engine is the 24,715,194-byte core asar, so
  that is the file the supply chain must pin.
- the official core `obsidian-1.15.1.asar.gz` hashes to `3f6808c14204063349d5a7a59b9f2f637958063fa85eeebe767e13e06d314c0f`;
  gunzipped it is 24,715,194 bytes and hashes to `42bf7f34782752f159d63c17ac6bac4ad01dd55709578f9879f76f8295abb2eb`,
  byte-identical to `/usr/lib/obsidian/obsidian.asar` — the installed copy is the upstream core.
- a cold launch dumps the GPU process; `--disable-gpu --enable-wayland-ime` keeps it alive, and a
  warm call answers in 0.19 s.
- `vault=<name>` matches the registered vault **key**, not the display name, and two checkouts both
  register a vault called `agent-wiki`. The connector therefore derives its own key from the vault
  path, so a walk can never read another corpus (measured: 9,602 notes in an unrelated vault).

## The pin and the targets

`data/vendor/obsidian/manifest.json` is the record: it names the release, the ref and the sha256 of
every artefact this lane executes. `app.asar` (73 KB) is committed; the 8.5 MB core is fetched into
`build/obsidian/` by `make obsidian-cli-vendor` — the repo never carries a large binary (issue #2484),
the same shape as `data/vendor/strata/manifest.json`. `make obsidian-cli-verify` re-hashes each
artefact and exits RED on a mismatch, and it runs inside `ci-unit` as `make check-obsidian-pin`
(hashing needs no GUI).

| target | behaviour |
|---|---|
| `make obsidian-cli-install` | verify the pin, then put the CLI on the host: the pinned core into `~/.local/share/obsidian-cli`, a `~/.local/bin/obsidian-cli` launcher that re-hashes both asars before exec, and the vault registered |
| `make obsidian-cli-verify` | hash every artefact against the manifest; RED on a mismatch (CI) |
| `make obsidian-cli-vendor` | fetch the pinned core into `build/obsidian/` and prove the hash (host) |
| `make obsidian-cli-daemon` | run the pinned, verified app as a background process so walks answer in ~0.2 s (host) |
| `make obsidian-cli-daemon-stop` / `-daemon-status` | stop it, or report pin + pid + hash state (host) |
| `make obsidian-cli-walk VERB=<verb> [NOTE=…] [QUERY=…]` | one connector verb: `read`, `search`, `links`, `backlinks`, `graph`, `files`, `tags`, `orphans`, `deadends`, `unresolved`, `properties`, `outline`, `vault` |
| `make obsidian-cli-census` | notes, orphans, dead ends, unresolved links |
| `make obsidian-cli-skill` | prove the skill and the connector have not drifted (CI) |

## Three test layers, no mocks

- `tests/test_obsidian_cli.py` (14 tests) exercises launcher selection and error classification
  against a stub binary — the stub exists only to make a *state* testable in a container without
  Obsidian, not to fake an answer.
- `tests/test_obsidian_cli_pins.py` hashes the real vendored bytes: the manifest shape, every
  committed artefact against its pin, the launcher really being the loader, and a tampered artefact
  caught before anything runs.
- `tests/test_obsidian_cli_live.py` (8 tests) is the real walk: it starts the pinned daemon, checks
  the CLI answers the pinned release, that the vault it answers from is this checkout's, that the
  note count matches the corpus on disk, that `read`/`outline`/`backlinks`/`search` return the real
  note, and that the link graph the CLI reports equals the `[[…]]` links in the note files. It is
  recorded in `tests/fixtures/unit-suite.json` as a host-only lane (`make test-obsidian-cli-live`),
  because a CI runner has no GUI (issue #239).
- `tests/test_obsidian_skill_cli.py` runs in the `agents-read` CI job. It registers the checkout's
  skill directory the way the agent image does (`scripts/hermes_skills_register.py`) and feeds the
  skill name to `agent.skill_commands.build_preloaded_skills_prompt` — the function
  `hermes -s obsidian` calls before the model's first turn. The test then reads what the model
  actually receives and fails if a verb the connector offers is missing from it. That is the
  same no-mock pattern as `tests/test_agent_skills_live.py` (issue #577).

The measured census from the CLI: 1,240 notes in this checkout's vault, 1,239 notes and 10 edges in
the graph gate, 3 unresolved links — issues #6343 and #6344.

## Sources

Issue #6345, PR #6346, `data/vendor/obsidian/manifest.json`, `scripts/obsidian_cli.py`,
`mk/install.mk`, `mk/gates.mk`, `mk/tests.mk`, Obsidian 1.15.1 release assets
(https://github.com/obsidianmd/obsidian-releases/releases/tag/v1.15.1).

Graph neighbours: [[2026-12-06-wiki-schema-contract-6193]] and [[2026-12-06-wiki-index-render]].

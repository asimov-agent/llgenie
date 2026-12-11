# Change: read the agent-wiki with the official Obsidian CLI instead of grep

## Why

`agent-wiki/` is 1,239 dated notes and the only way any lane reads them is `grep` plus
`read_file`, one file at a time. Obsidian 1.12.7+ ships a command-line interface that answers the
questions a wiki reader actually asks - search with context, backlinks, orphans, dead ends,
unresolved links, tags, an outline - and this host already has Obsidian 1.15.1 installed
(`/usr/bin/obsidian`, `electron43 /usr/lib/obsidian/app.asar`). Measured on the host:
`files` lists 1191 notes, `search query=orphan` returns hits, `orphans` returns 1191 lines and
`unresolved` returns 3. Nothing in the repo knows how to reach it: the CLI is off by default
(the app replies `Command line interface is not enabled. Please turn it on in Settings > General >
Advanced.`), the vault is not registered, and the Arch wrapper passes its own flags
(`-disable-gpu`, `--enable-wayland-ime`) into the argument list, so a bare call fails with
`Error: Command "-disable-gpu" not found.`

No MCP server is needed: the CLI is the app's own binary, so Hermes can traverse the corpus with
one shell call and a reviewer can reproduce it by hand. Issue #6345.

## What Changes

- `scripts/obsidian_cli.py` (stdlib only) locates the Obsidian CLI, enables it in the app config,
  registers `agent-wiki/` as a vault, and runs the wiki-shaped queries.
- Make targets: `obsidian-cli-install`, `obsidian-cli-report`, `obsidian-cli-walk`
  (`QUERY=<term>` / `NOTE=<note>`), `obsidian-cli-census`.
- A walk never reports an Obsidian error as data: the script classifies the four failure states
  (no binary, CLI disabled, no app running, unknown command) and exits non-zero with the reason.
- The targets are host-only by design (CI has no GUI): no help line claims CI coverage, so no
  entry in `tests/fixtures/host-only-wiring.json` is needed, and the script's tests run offline
  with a stub binary.
- The documentation-maintainer skill names the targets and the app-running precondition.

## Impact

- Affected specs: `wiki-instruction-corpus` (ADDED: the corpus is traversable through the
  Obsidian CLI and its install state is a checked, idempotent contract).
- Affected code: `scripts/obsidian_cli.py`, `mk/install.mk`, `tests/test_obsidian_cli.py`,
  `tests/fixtures/host-only-wiring.json`, `README.md`, `docs/ARCHITECTURE.md`,
  `agent-wiki/` note, `docs/changes.d/` fragment,
  `agents/llgenie-documentation-maintainer/skills/llgenie-docs-maintainer/SKILL.md`.

# Walking the wiki with the Obsidian CLI (issue #6345)

The corpus is 1,240 dated notes. Grep finds a string; it cannot answer "what links to
this decision, and is anything about it now dead?". Obsidian ships a CLI for exactly
that, and this host has it (1.15.1). Every invocation goes through the Makefile.

| Target | What it does |
| --- | --- |
| `make obsidian-cli-install` | finds the launcher, sets `"cli": true` in the app config, registers `agent-wiki/` as a vault; idempotent |
| `make obsidian-cli-start` | opens the app and waits until the CLI answers |
| `make obsidian-cli-report` | prints the launcher, the version, the CLI toggle and the registered vault |
| `make obsidian-cli-walk QUERY=<term>` | `search:context` over the vault |
| `make obsidian-cli-walk NOTE=<stem>` | that note's outline and its backlinks |
| `make obsidian-cli-census` | notes, orphans, dead ends, unresolved links |

## The precondition the lane forgets

The CLI is not a standalone binary: it is the app. The first call takes the single-instance
lock; a later call connects to the running app and forwards its argv. So a walk needs the
app open - run `make obsidian-cli-start` first. CI has no GUI, which is why no CI job calls
these targets and no `tests/fixtures/host-only-wiring.json` entry is needed: none of the
help lines claims CI coverage. The contract is gated offline instead, by
`tests/test_obsidian_cli.py` against a stub binary.

Two host-specific traps the wrapper names for you:

- the Arch wrapper (`/usr/bin/obsidian`) appends its own user flags (`-disable-gpu`,
  `--enable-wayland-ime`) to argv, and the CLI reads them as commands: `Error: Command
  "-disable-gpu" not found`. The script prefers the electron launcher behind it.
- the CLI toggle is off by default, and the vault is only known once `agent-wiki/` is
  registered in `~/.config/obsidian/obsidian.json`.

A failure prints the reason and the target that fixes it (`cli-disabled`,
`vault-not-registered`, `unknown-command`, `app-not-running`, `no-binary`) - never an
Obsidian error presented as data.

## What the census showed (measured 2026-12-06)

1,191 notes, 1,191 orphans, 1,191 dead ends, 3 unresolved links. That flatness is the
corpus's problem, not the reader's: issues https://github.com/asimov-agent/llgenie/issues/6343
and https://github.com/asimov-agent/llgenie/issues/6344. Until the graph has edges, the
walk can only search text.

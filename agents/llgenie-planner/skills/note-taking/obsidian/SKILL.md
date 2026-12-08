---
name: obsidian
description: Read, search, create, and edit notes in the Obsidian vault, walking the agent-wiki through the pinned Obsidian CLI.
version: 2.0.0
author: Teknium (teknium1), Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [Obsidian, Notes, Markdown, Vault]
    related_skills: []
---

# Obsidian vault work

Two paths, and the split is deliberate: **index-backed questions go through the Obsidian CLI**, the
**file system does the bulk editing**. The CLI answers from Obsidian's own index, so it knows the
link graph, the tags, the orphans and the unresolved links — things ripgrep cannot see. Editing a
thousand notes through a shell one at a time is the wrong tool; that stays with `read_file`, `patch`
and `write_file`. Measured on this host, a CLI call against a loaded vault answers in ~0.2 s.

This repo pins the binary it walks the wiki with (issue #6345). The CLI IS the Obsidian app — there
is no separate `obsidian-cli` package — so `data/vendor/obsidian/manifest.json` names the release,
the launcher hash and the core hash, and `make obsidian-cli-verify` fails RED if a binary this lane
runs does not match them. Never run an Obsidian binary that this manifest cannot name.

## Inputs

- The vault: this checkout's `agent-wiki/` directory. The vault root IS `agent-wiki/`, so a note is
  vault-relative: `SCHEMA.md`, not `agent-wiki/SCHEMA.md`. A bare stem gets `.md` appended.
- A live process: the CLI is a client of the running app. `make obsidian-cli-daemon` starts the
  pinned, hash-verified process; `make obsidian-cli-daemon-status` reports its pid and whether every
  binary matches its pin.
- `OBSIDIAN_VAULT_PATH` is only the fallback convention for vaults outside this repo; inside llgenie,
  use `make obsidian-cli-*` targets, which register and open the right vault themselves.

## Output

Every connector verb is one deterministic CLI call, and each one asks for `format=json` where the
CLI supports it, so the answer is machine-readable rather than prose:

| Verb | What it answers | Make line |
|---|---|---|
| `files` | every note in the vault | `make obsidian-cli-walk VERB=files` |
| `search` | term with line context | `make obsidian-cli-walk VERB=search QUERY=toctou` |
| `read` | a note's full text | `make obsidian-cli-walk VERB=read NOTE=SCHEMA` |
| `outline` | a note's headings | `make obsidian-cli-walk VERB=outline NOTE=SCHEMA` |
| `links` | what a note links to | `make obsidian-cli-walk VERB=links NOTE=<note>` |
| `backlinks` | what links to a note | `make obsidian-cli-walk VERB=backlinks NOTE=<note>` |
| `graph` | the whole corpus link graph | `make obsidian-cli-walk VERB=graph` |
| `tags` | tag counts | `make obsidian-cli-walk VERB=tags` |
| `orphans` | notes nothing links to | `make obsidian-cli-walk VERB=orphans` |
| `deadends` | notes that link to nothing | `make obsidian-cli-walk VERB=deadends` |
| `unresolved` | links pointing at a note that does not exist | `make obsidian-cli-walk VERB=unresolved` |
| `properties` | a note's frontmatter properties | `make obsidian-cli-walk VERB=properties NOTE=<note>` |
| `vault` | which vault the CLI is actually answering from (name, path, file count) | `make obsidian-cli-walk VERB=vault` |

`make obsidian-cli-census` is the aggregate: note count, orphans, dead ends, unresolved links.

## Rules

- **Verify the pin before you run anything.** `make obsidian-cli-verify` first; a hash that does not
  match is a supply-chain finding, not a detail.
- **Classify by text, never by exit code.** Measured: the CLI returns `Error: File "…" not found.`
  and `Error: Command "graph" not found.` with **exit code 0**. A zero rc is not a verdict.
- **The CLI is off by default.** It answers `Command line interface is not enabled. Please turn it on
  in Settings > General > Advanced.` until `cli: true` is set in the app config — `make
  obsidian-cli-install` does that.
- **Note paths are vault-relative.** `file=agent-wiki/SCHEMA.md` fails, `file=SCHEMA.md` answers.
- **Do not put Electron flags in the command list.** The Arch wrapper's `-disable-gpu` reaches the CLI
  as a command and the CLI answers `Error: Command "-disable-gpu" not found.` Flags belong on the
  Electron argv, which `make obsidian-cli-daemon` does.
- **Open the vault you mean.** The CLI answers against whichever vault the app has open; the
  connector registers and opens this checkout's `agent-wiki/` before every verb, so a walk never
  reports another vault's numbers.
- **Bulk edits stay on the file system.** CLI for queries and graph facts, `read_file`/`patch`/
  `write_file` for creating, appending and editing notes. File tools do not expand shell variables:
  never pass a path containing `$OBSIDIAN_VAULT_PATH` to them — resolve it first.
- **Wikilinks are the corpus topology.** When creating a note, add at least two `[[wikilinks]]` and a
  `## Sources` section naming the record (`agent-wiki/SCHEMA.md`), or the graph gate counts it as an
  island (issues #6186, #6343).

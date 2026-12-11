## Tasks

- [x] Write `scripts/obsidian_cli.py`: locate the CLI (PATH, then the Arch wrapper's electron
  launcher), read/write the app config, register the vault, run and classify the wiki queries,
  and place the module in a layer of `scripts/package-layers.json`.
- [x] Wire the targets in `mk/install.mk` (`obsidian-cli-install`, `obsidian-cli-start`,
  `obsidian-cli-report`, `obsidian-cli-walk`, `obsidian-cli-census`) with `##` help lines and
  `.PHONY`.
- [x] Add `tests/test_obsidian_cli.py` covering detection, idempotent enable, vault registration,
  start, and each failure classification, using stub binaries and a temp config (no Obsidian
  required).
- [x] Prove the targets need no host-only entry: none of their help lines claim CI coverage, so
  `make check-wiring` passes without one in `tests/fixtures/host-only-wiring.json`.
- [x] Document the lane: a `docs/BOTS.md` section plus its generated target table, an
  `agent-wiki/` note and its `docs/changes.d/` fragment.
- [x] Prove it before pushing: `make -s check-wiring`, `make -s check-docs`, `make -s lint`,
  `make -s check-proc-gate`, `make -s check-package-layers`,
  `pytest tests/test_obsidian_cli.py -q`, `make obsidian-cli-report` on this host, and
  `NAME=obsidian-cli-walk make -s lane-preflight`.
- [x] Pin the binary the walk runs: `data/vendor/obsidian/manifest.json` records the sha256 and
  byte count of every artefact, the launcher is committed, the 8.5 MB core is fetched into
  `build/obsidian/` and re-hashed before anything executes, and `make obsidian-cli-install` writes
  a `~/.local/bin/obsidian-cli` that re-hashes both asars and refuses an unverified binary.
- [x] Make the verb surface explicit: 13 connector verbs, each cross-checked against the CLI's own
  captured `help` output in `data/vendor/obsidian/cli-commands.txt`.
- [x] Sync the skill the agent uses: rewrite `agents/llgenie-planner/skills/note-taking/obsidian/SKILL.md`
  CLI-first, carry it into the live planner profile, and gate the drift with
  `make check-obsidian-skill`.
- [x] Put the tests where CI can actually run them: `check-obsidian-pin` and `check-obsidian-skill`
  in `ci-unit` (classified in `scripts/issue_bot_gates.py`), the Hermes preload proof
  `tests/test_obsidian_skill_cli.py` in the `agents-read` job, and the live walk
  `make test-obsidian-cli-live` recorded as a host-only lane in `tests/fixtures/unit-suite.json`.
- [x] Keep install honest with a closed app and a host whose Electron cannot boot: `install_verdict`
  exits 0 for `app-not-running`
  and names `make obsidian-cli-start`, while every other reason stays a failure; the walk against a
  closed app still exits 1 with its reason, proven by `pytest tests/test_obsidian_cli.py -q`.

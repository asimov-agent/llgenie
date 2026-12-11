# 2026-12-08 - install does not need the app open

Issue #6345, PR #6346.

`make obsidian-cli-install` reddened on this host with `the CLI did not answer within 20s`.
Install probes `version` after configuring the app, and it treated every non-answer as a
failure - so a closed Obsidian, the normal state of a host where nobody has the GUI open, made
the target exit 1 even though the launcher had been written and both asars had hashed to the
pin in `data/vendor/obsidian/manifest.json`. Measured at head `212ab2543`:
`make -s obsidian-cli-install` rc=1, `make -s check-obsidian-pin` rc=0.

Decision: install's deliverable is a hash-verified launcher and a registered vault, neither of
which needs a live app. `install_verdict(reason, rc)` returns 0 for `app-not-running` with the
named next step, and 1 for every other reason (no binary, CLI disabled, vault unregistered, the
wrapper's flags read as a command, an Electron whose GPU process is unusable). A walk against a closed app still exits 1 with its reason, so
the rule that an Obsidian error never travels as data is untouched.

Status: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_obsidian_cli.py
tests/test_obsidian_cli_pins.py -q` rc=0 (29 passed); `make -s obsidian-cli-install` rc=0
printing `app closed: run make obsidian-cli-start, then make obsidian-cli-walk`.

The live walk lane is blocked on this host and is now a named reason rather than a timeout: every
CLI invocation of the pinned Electron dies with `FATAL:content/browser/gpu/... GPU process isn't
usable. Goodbye.` before it reaches the socket at `/run/user/1000/.obsidian-cli.sock`, so
`make -s test-obsidian-cli-live` rc=2 (1 passed, 8 errors) was reported as "started but never
answered". `classify` returns `gpu-unusable` for that line. The deferred work - a walk that works
on a GPU-blocked host - is its own issue, https://github.com/asimov-agent/llgenie/issues/6517.

## Links

- [[2026-12-07-obsidian-hermetic-pin]]
- [[2026-12-06-obsidian-cli-walk-6345]]
- [[2026-12-07-fleet-docs-freshness-6217]]

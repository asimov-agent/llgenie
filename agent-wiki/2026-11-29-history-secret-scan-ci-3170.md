# History credential scan is wired into CI (#3170)

`make secret-scan-history` was built and digest-pinned but never invoked by a workflow. Its help text claimed CI clones shallowly, which is false for the `lint` job: that checkout uses `fetch-depth: 0` and has a real `.git` directory. A credential committed and then removed from HEAD therefore escaped every automated check — the working-tree scan saw a clean final tree and no history scan ran.

The `lint` job now runs the history scan immediately after `make secret-scan`, Linux only, on the same full-history checkout. The pinned gitleaks digest, `--redact`, and `.gitleaks.toml` are unchanged; no allowlist was added and no gate was weakened.

The self-test now proves the half a working-tree scan cannot see. In a temporary real git repository it commits a fake credential-shaped value, commits its removal so HEAD is clean, and then requires the working-tree scan to pass (exit 0) while the history scan fails (exit 1), with the value never printed. Measured locally at head `3fa17a670` with the pinned image: `planted credential caught (exit 1)`, `clean tree is green`, and `history: value in an earlier commit reds the history scan (exit 1) while HEAD is clean and green (exit 0)`.

The `secret-scan-history` help text now names the real constraint — a CI step on full-history jobs, and a host-side refusal when `.git` is a file in a worktree. Wiring and help-text regressions were added to `tests/test_secret_scan.py`; the pin, secret-output, workflow, wiring, docs, lint and OpenSpec gates pass, and the focused suite is 10/10 green. The CI run id and the history step's `commits scanned` line are recorded in issue #3170.

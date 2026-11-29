# Wire the history credential scan into CI (#3170)

## Why

`make secret-scan-history` is built, digest-pinned and fast (~30 s), but no workflow invokes it. Its
`host-only by design` help text claims CI clones shallowly, which is false for the `lint` job whose
checkout already uses `fetch-depth: 0` and a real `.git` directory. A credential committed and then
removed from HEAD therefore escapes every automated check: the working-tree scan sees a clean final
tree and the history scan never runs.

## What changes

- The `lint` job runs `make secret-scan-history` immediately after `make secret-scan`, Linux only,
  using the same checkout with full history.
- `make secret-scan-self-test` additionally proves the two-part control on a real temporary git
  repository with the same pinned image: a value in an earlier commit (absent from HEAD) reds the
  history scan while the working tree at HEAD stays clean and green; the value is never printed.
- The `secret-scan-history` help text states the real constraint (a worktree has `.git` as a file);
  it no longer claims CI clones shallowly.
- Tests assert the new wiring and the corrected rationale. No `.gitleaks.toml` rule, allowlist,
  scanner digest or gate is changed.

## Capabilities

- Full-history credential scanning on every PR that has the full-history checkout.
- A CI-visible negative control for the history path, not just the working-tree path.

## Impact

A committed-then-removed credential is caught automatically and with `--redact`; the board no longer
carries a control that exists but is unreachable from CI. No new dependency and no gate weakening.

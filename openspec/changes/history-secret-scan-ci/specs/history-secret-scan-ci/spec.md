## ADDED Requirements

### Requirement: CI runs the history credential scan on a full-history checkout

The `lint` job MUST run `make secret-scan-history` on Linux immediately after `make secret-scan`,
on the checkout whose `fetch-depth: 0` gives full history and a real `.git` directory. The step
MUST NOT change the pinned gitleaks digest, the `--redact` flag, or `.gitleaks.toml`.

#### Scenario: a PR is scanned

- GIVEN a Linux `lint` job with `fetch-depth: 0`
- WHEN the job reaches the credential-scan steps
- THEN `make secret-scan` runs, followed by `make secret-scan-history`
- AND the history step reads the full commit history and fails on a finding

### Requirement: the self-test proves the history path is not a false green

`make secret-scan-self-test` MUST plant a fake credential in an earlier commit of a temporary real
git repository, remove it from HEAD, and then require the working-tree scan to be green while the
history scan fails. The value MUST NOT appear in any output.

#### Scenario: a credential was committed and later removed

- GIVEN a temporary git repo whose HEAD contains no credential and whose history contains one
- WHEN the pinned image scans the working tree and then the full history
- THEN the working-tree scan exits 0 and the history scan exits non-zero
- AND the fake value is redacted from both scanner outputs

### Requirement: the help text names the real constraint

The `secret-scan-history` help line MUST NOT claim CI clones shallowly; it MUST name the genuine
host-side constraint (a git worktree has `.git` as a file) and the full-history CI job.

#### Scenario: a reader checks why the target is a CI step

- GIVEN the resolved makefile set
- WHEN the reader reads the `secret-scan-history` help text
- THEN it describes a CI step on full-history jobs and a host worktree refusal, with no stale
  shallow-clone rationale

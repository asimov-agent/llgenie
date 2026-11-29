# 2026-11-29 — the architecture map names the CI-wired history scan (#3255)

Measured at freshly fetched `origin/main` `6e7300d7b50b11ac9650b5266d3970bdd9a6f31e`:
`docs/ARCHITECTURE.md:1142` still read "(`make secret-scan-history` is the same scanner over git
history, host-only by design)". That wording predated #3170 / PR #3186 (the line is blamed to
`930900b72`, 2026-10-27, by `git blame -L 1141,1142 -- docs/ARCHITECTURE.md`) and contradicted the
tree at the same sha:

```text
.github/workflows/pipeline.yml:78-80  checkout fetch-depth: 0
.github/workflows/pipeline.yml:93-97  Linux-only `make secret-scan-history` step in `lint`
mk/security.mk:46                    help text: a CI step on full-history jobs; on a host it refuses a worktree where .git is a file
```

`grep -c 'host-only by design' docs/ARCHITECTURE.md` returned 1 at the baseline sha and 0 at this
fix head. The corrected paragraph now states the actual contract: the same digest-pinned gitleaks
scanner over git history, running as a Linux-only step in `lint` on the full-history checkout,
while the genuine host constraint remains — a worktree is refused when `.git` is a file.

This is a follow-up to #3170 and PR #3186, which wired and proved the scan but left the governing
prose at its 2026-10-27 wording. No workflow, gate, script, test, `mk/`, `agents/` or openspec
file changed; the sentence was wrong, not the scanner or its wiring. The PR closes #3255.

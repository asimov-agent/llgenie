# Fix: every make step whose recipe reaches `gh` names its credential

## Why

Issue #5883 proved the ambient Actions token is not a guarantee: the auto-merge closure step called
`gh` with no declared credential and exited 4 with "To use GitHub CLI in a GitHub Actions workflow,
set the GH_TOKEN environment variable", reddening a run whose merge had succeeded (run 47309031061,
job `merge`, step 10). The same class lives in steps that never call `gh` themselves but run a make
target whose recipe — transitively, through the scripts it runs — does.

Measured on `origin/main` `cd7ab9dff22dd4107e5f72296a3c0f279374158e` by the recipe walk: 7 steps,
8 invocation sites. Re-measured on the current tip `99d11dc77f86aa73cd1bac881af05abdd47ee8d0` with
the derived scan added here: 12 steps across `ci.yml` (guard), `scope.yml` (scope),
`ci-frozen-reaper.yml` (reap), `engine-build.yml` (build), `rebase-bot.yml` (rebase),
`registry-liveness.yml` (liveness) and `run-failure-reactor.yml` (react). The number grew because
the scan is derived from the tree rather than a hand-written list, and it reaches scripts, not only
literal `gh` text in a recipe.

## What changes

1. Every job that contains such a step declares `GH_TOKEN: ${{ github.token }}` at job level.
2. `tests/test_bot_write_tokens.py` gains `gh_roster_findings()`: a derived scan that walks each step's
   `make <target>` into the recipes and scripts those recipes run, and names any step that reaches
   `gh` with no declared credential. A new leg is judged automatically; no roster can go stale.
3. A pushing step keeps the owner PAT for the push itself (a `GITHUB_TOKEN` push starts no
   workflows, #493) — the added token only covers the `gh` calls.

## Impact

- **Positive**: the class that reddened auto-merge cannot reappear in another lane, and a reviewer
  reads the credential a step uses straight from the workflow file.
- **Negative**: none intended. `github.token` is repository-scoped; nothing gains a wider permission.

## Who

Owner: the bot-credential seam. Issue: #5884.

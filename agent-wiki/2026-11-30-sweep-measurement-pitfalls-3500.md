# Rebase lane: version three sweep-script measurement pitfalls (#3500)

Measured at canonical `origin/main@bbdbec243fa84140aa8808597a7170a5d62d0bc7`, fetched in this run with
`git fetch origin main`; `AGENTS.md` is 109563 b / 1602 l there. The three pitfalls were measured in
the board-wide BEHIND/CONFLICT sweep at `main@9879e68cc5d68a00b693bf4aabc84555eaee7259` (28 heads
lease-pushed once each), and each produced a wrong verdict about a branch that was actually correct.

## The three rules

1. **Run `git ls-remote` from the canonical clone, never from a scratch cwd.** From a non-repo cwd the
   scoped ref is empty and the `fatal: not a git repository` is hidden by `2>/dev/null`, which produced
   28 false `lsremote-mismatch` verdicts immediately after 28 successful pushes; API `head.sha`
   matched all 28. Use `git -C <canonical-clone> ls-remote <remote> refs/heads/<branch>`, retry with the
   full listing on an empty ref, and cross-check with `gh api …/pulls/<n> --jq .head.sha`.
2. **Prove a rebased branch by CONTENT, not by `git cherry`/patch-id.** The replay amended the tip to
   regenerate generated `CHANGES.md`, so `git cherry HEAD <old-remote-tip>` printed a false `+` while
   every branch-owned file was byte-identical. Compare the content of each file in
   `git diff --name-only <merge-base(main,old)> <old>` at old head vs rebased head, allowing only
   generated `CHANGES.md` to differ.
3. **Normalise case before the state-first guard.** `gh api …/pulls/<n> --jq '.state'` is lowercase
   `open`/`closed`; GraphQL / `gh pr view --json state` is `OPEN`/`CLOSED`/`MERGED`. Comparing REST case
   against GraphQL spelling skips every PR and makes the sweep report a false empty queue.

## Propagation direction

Each rule is an imperative statement with its measured why. The full text lands in the tree reference
`agents/llgenie-pr-merge-conflict/skills/llgenie-pr-rebase/references/pitfalls.md`; the push-proof forms
land in `references/sweep-mechanics.md`. This is an issue + PR versioning change — no private live-skill
edit, no other lane's profile touched, no branch re-pushed, no merge, no push to main.

## Verification

- All three rules present in `pitfalls.md` under "Sweep-script measurement pitfalls"; the push-proof
  and state-case forms present in `sweep-mechanics.md` under "Sweep push-proof and state-guard mechanics".
- `make changes-index` adds exactly one row and `make check-docs` is green.
- The 28 heads from the parent sweep stay frozen; canonical `main` is left to the next sweep vehicle.

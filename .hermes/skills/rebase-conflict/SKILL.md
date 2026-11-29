---
name: rebase-conflict
description: Use when an llgenie rebase-bot run has stopped on a git conflict and the agent must resolve it, stage the files, and leave the rebase to the caller.
version: 1.0.0
author: Asimov Agent
license: CC-BY-4.0
metadata:
  hermes:
    tags: [llgenie, bots, rebase-bot, conflict]
---

# Rebase conflict resolution

The host rebased a pull request's branch onto `main`, hit a conflict, and stopped. The prompt you
received names the conflicted files. Resolve them; the caller continues the rebase.

## Inputs

- The conflict prompt on STDIN: the conflicted file list and what each side means.
- `HEAD` is `main` — it may carry a sibling PR that touched the same lines.
- The replayed commit is the PR's own work.
- The files themselves: read both sides in the working tree before choosing.

## Output

- The conflicted files **resolved and staged** (`git add`), with no conflict markers anywhere.
- If `/repo` is not writable, publish each resolved file as
  `.rebase-resolution/<repo-relative-path>` (create that directory), leave the tree unmerged and
  name the paths you published in your final message. The caller verifies and installs them.
- Then stop. `git rebase --continue` is the caller's step, and so is the push.

## Rules

- **The checkout is writable for this leg only.** The caller grants the image's runtime uid write
  access before the leg and takes it back afterwards; do not `sudo`, `setpriv`, `chown` or remount
  to write files, and do not ask for a root image (issue #3258).
- **A published copy must be a full file, not a diff.** No conflict markers; for `CHANGES.md` it
  must equal `python3 scripts/changes_index.py render` byte for byte. The caller refuses anything
  else, and a still-unmerged path with no artifact is a genuine abort — not an instruction to
  guess.
- **Preserve BOTH sides' intent.** A token-level union that drops one side's change is wrong even
  when it compiles and the suite passes.
- **Never weaken, delete or xfail a test to make the rebase apply.** If the two sides genuinely
  contradict each other, say so in your final message and leave the tree as it was.
- **Keep a Makefile recipe's leading TAB.** `make -n ci-unit` must still parse — a conflict in the
  `Makefile` is common, and a space-indented recipe is a broken tree.
- **Do not rewrite the PR's history beyond resolving this conflict**: no extra commits, no revert, no
  squash.
- **Leave no `<<<<<<<` / `>>>>>>>` marker in any file.** The host greps for them and refuses to push
  if one survives — including in a file it did not list.

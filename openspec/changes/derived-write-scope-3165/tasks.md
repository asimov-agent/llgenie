## 1. Derive the roster

- [x] 1.1 Replaced the literal `ISSUE_WRITE_STEPS` with `discover_issue_writers()` over workflow
      steps, make recipes (including nested targets) and the scripts recipes run.
- [x] 1.2 Direct shell writes are detected with a comment-stripping regex; Python writes with `ast`
      over call arguments and prebuilt argv lists, so docstrings are not false positives.
- [x] 1.3 Every discovered writer is judged for `issues: write` at job/workflow level with a subset
      guard over the known green legs; new writers need no roster edit.

## 2. Prove the class

- [x] 2.1 Negative control for a direct writer without the scope; positive control with it.
- [x] 2.2 Negative control built from rebase-bot's `make rebase-sweep-record` recorder: strip the
      scope -> red naming workflow/job/step/target, restore -> green.
- [x] 2.3 Pre-fix measurement at base `12d4f1ce`: that one live check reds with
      `rebase-bot.yml:rebase ... via rebase-sweep-record needs 'issues: write', has 'none'`; the
      other six tests pass.

## 3. Verify and land

- [x] 3.1 `make check-workflows`, `make check-docs CHECK_DOCS_BASE=12d4f1ce`,
      `make openspec-validate NAME=derived-write-scope-3165` and the target test module all ran at
      the fix head; the pre-fix red and both controls are recorded in the PR body and note.
- [x] 3.2 The head is pushed once and the PR body cites the CI run id when the run completes; no
      second push is made while the verdict is pending.
- [x] 3.3 One atomic commit and one ready-for-review PR closing #3165 with AGENTS/BASE stamps;
      auto-merge is armed after green, read back, and never hand-merged from this lane.

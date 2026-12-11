# Tasks

- [x]Make `lane_derived.rebase` resolve conflicts in a loop: re-read `git diff --name-only --diff-filter=U` after resolving the detected set, resolve every remaining path in `DERIVED_FILES`, and loop until the list is empty.
- [x]Exit non-zero only for a non-derived unmerged path, naming it.
- [x]Carry `git rebase --continue`'s stderr into the failure message instead of the bare 'did not finish'.
- [x]Add/extend a unit test that drives a rebase stopping with several derived unmerged paths and asserts the loop resolves them and completes.
- [x]`make test-unit` green on the lane; `make lane-preflight` green.

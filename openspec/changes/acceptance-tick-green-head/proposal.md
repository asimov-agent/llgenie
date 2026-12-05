## Why

Issue #3528: an acceptance tick says "done", but the vehicle that closes the issue can be red. Measured shape (issue #3528, dispatch pin `222e346f`): issue #3422 carried 4/4 `- [x]` criteria with `(proven: …)` markers while its sole open closing PR #3434 had a **completed** run `46440659548` whose `linux / lint` job `142145688869` failed (`make lint` → `_secret-scan-history`, gitleaks exit 1). The write-back seam (`scripts/acceptance_writeback.py`) proves every `run=<id>` a verdict-ref cites (#2288), but it never looks at the PR that will actually carry the tick: a done box can therefore be stamped over a red closing vehicle, and a board reader reads `- [x]` as "the PR is green at the head".

## What Changes

- The live `writeback` command gains a **vehicle guard**: before a tick is computed or PATCHed, it reads the issue's open closing PRs (bodies carrying an adjacent `closes|fixes|resolves #<issue>`), takes each PR's current head, and refuses the write-back when that head has a **completed** check-run concluding `failure`, `cancelled` or `timed_out`. The refusal names the PR, the head sha, and every red check-run (name + id).
- In-flight states are NOT red: a run that is `queued` or `in_progress` does not fire the guard — missing a verdict is not evidence of failure (the negative control the issue demands).
- When an issue has no open closing PR, the guard has nothing to check and passes through: the tick still needs its own proof under #2288.
- The guard lives in the seam, not in a caller, so every producer that writes a tick inherits it (`review_finalize.py`, the reviewer lanes, and any future leg).

## Out of scope

- The `secret-scan-history` red itself stays the security lane's business (issue #3528 says so explicitly).
- Annotating an already-written tick after the fact (retro-editing bodies) is not part of this change: the guard prevents the bad tick at write time.

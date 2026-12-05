# Proposal: acceptance write-back verifies its own stamp by reading the body back (issue #3503)

## Why

The write-back seam (`scripts/acceptance_writeback.py`) proves every cited run is GREEN before
PATCHing (issue #2288), but never re-reads what it wrote. Issue #3503 measured a durable record
that lost its evidence: issue #3316's five acceptance ticks carry only local `rc=0` claims while
reviewer comments claimed `run=46279136031` was "preserved" — the live body contains no run token
at all. A write-back that cannot see its own stamp is a claim, not a record.

## What changes

1. After the issue PATCH, the `writeback` command re-fetches the body and asserts every
   `run=<id>` and head sha from the verdict-ref is present in the acceptance section; a missing
   token raises `BodyError` naming the body and the token.
2. `writeback` gains `--pr M`: the same verdict-ref ticks the PR mirror body, and the PR body is
   read back under the same assertion — issue and PR are one acceptance record (issue #3503).
3. Hermetic fake-`gh` controls prove both sides: a PATCH that drops the run token reds naming the
   criterion body; the un-dropped write greens with a `read-back OK` line.
4. The seam is then dogfooded to re-anchor the five criteria of issue #3316 (and PR #3329's
   mirrors) to a completed/success run at the merge head `de07b1287d…`.

## Benefit

A reviewer comment can only claim a run was preserved when the durable body actually carries it;
the corpus audit and every later rebase have a citable green run at a merge-head-reachable sha.

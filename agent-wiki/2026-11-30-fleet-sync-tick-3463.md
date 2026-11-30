# Fleet-sync-tick OpenSpec fallback now names the resolved canonical remote — 2026-11-30

## What changed

Measured on freshly fetched canonical `origin/main=955695d032b54083d6c95a8742cbfbe91f41d449`
(the OpenSpec commit in PR #3464 was rebased onto that sha with its author preserved, head
`cc0287e6c`). The active change `openspec/changes/fleet-sync-tick/specs/fleet-sync-tick/spec.md`
described the host-script fallback as the literal ref `origin/ci/fleet-sync-tick`. The implementation
in `scripts/fleet_sync_tick.py::script_bytes()` (PR #3462, issue #3452) instead resolves the
canonical remote with `canonical_remote(clone)` — the remote whose fetch URL contains
`asimov-agent/llgenie`, whatever name the clone gives it — fetches `ci/fleet-sync-tick` from that
remote, and labels the source `f"{remote}/{branch}"`. The spec and the code asserted different
behaviour (issue #3463).

The PR's spec now requires that resolved-remote fetch and label; its scenarios cover both the case
where `origin` IS canonical (label `origin/ci/fleet-sync-tick`) and the negative control where a fork
is named `origin` and the canonical remote is `upstream`: the installed bytes must be the canonical
branch blob, never the fork's. `tasks.md` describes the same fallback and keeps all five tasks
checked. No script, test, workflow or gate was changed by that PR, and this note/fragment pass
changes no OpenSpec content either — it closes the change→note gap the OpenSpec edit created
(issue #1123).

## Why

AGENTS.md makes the active OpenSpec change the source of truth for the tick. An implementer following
the old literal-ref text could reintroduce the supply-chain boundary that #3452 fixed: a clone whose
`origin` points at the `andyholst` fork would install fork-controlled bytes into the `$HOME` host
copies. The negative control used to live only in a test; it is now versioned in the spec that the
next implementer reads.

## What was verified

- Rebase at worktree start: `git rebase origin/main` on `wt/t_3b3d2971-3463` applied with no
  conflicts; `git log origin/main..HEAD` shows one commit, authored `Asimov Agent
  <support@docondee.com>`; `git diff --stat origin/main...HEAD` touched only the two OpenSpec files.
- `grep -c 'origin/ci/fleet-sync-tick' openspec/changes/fleet-sync-tick/specs/fleet-sync-tick/spec.md`
  = 0 (rc=1 from grep = no matches); `tasks.md` has 5 `- [x]` and 0 unchecked boxes.
- `make -s openspec-validate-all` — `Totals: 698 passed, 0 failed (698 items)`, rc=0, including
  `✓ change/fleet-sync-tick`.
- Before this note, `make -s check-docs` reproduced the change→note red with rc=2 at the freshly
  rebased head; the note plus its one-row `docs/changes.d/` fragment and the regenerated index are
  the fix for exactly that error.

## Related

Issue #3463 (spec/canon alignment) · PR #3464 (the vehicle) · PR #3462 / issue #3452 (the
canonical-remote implementation and supply-chain fix) · issue #1123 (change → note → fragment) ·
issue #934 (one fragment per change).

# Reviewer: version two live-only settled-wire rules into the tree (#3135)

PR on branch `agents/3135-reviewer-skill-live-ahead`, cut from freshly fetched
`origin/main@91c4b1c94ad4d2620c325675bd63deb2b2a399c0`.

## What changed

The reviewer lane's own instruction reference was live-ahead of the versioned tree at
freshly fetched `origin/main@91c4b1c94`: `check_agent_profiles.py check` reported 2 findings
(`live-longer`, `live-edited-not-tree`) on
`agents/llgenie-pr-reviever/skills/software-development/llgenie-pr-review/references/settled-wire-and-guard.md`
(tree 2624 b, live 4894 b, live snapshot `0975cc331c07`). `diff -u` showed 23 added lines,
0 removed, 0 changed: a strict prefix-plus-append.

The 23 live-only lines were reviewed and all are durable rules learned this session; they are
versioned into the tree as a strict append, leaving the original 2624-byte prefix unchanged.
Two paragraphs:

1. **The reflex can re-fire AFTER the disposition record is written and `verified:true`.** It is
   still the stale loop: external `gh` writes and scratch/evidence files are not session-observable
   mutations, so no number of them clears it; a re-fire is never a licence for a second verdict,
   re-tick, or self-selected review. The one legitimate in-lane mutation is a single strengthening
   patch to this skill; it fires even after a real in-lane branch mutation (force-push with
   `--force-with-lease`, commit `--amend`, PR-body/issue edits).
2. **Terminal rule — the reflex is permanently unsatisfiable; audit once, then stop.** No external
   mutation clears it. On each re-fire do exactly one genuine completeness audit of the live task;
   if it finds a real gap fix it and report, if not state plainly the task is complete and stop —
   with no further patch, comment, re-tick or verdict. This is the last patch for that loop.

Nothing else in the file changed. No `/home/<user>` literal (#2145) — both copies use `$HOME`.
The tree copy is byte-identical to live at 4894 b; the live file was never re-taken wholesale into
the tree — it was reviewed line by line and the durable lines versioned.

## Why it is versioned

The tree is canonical and `~/.hermes/profiles/<profile>/` is a one-way projection
(`agents/README.md`). A live-only rule is unreviewable, and a one-way sync would silently erase it
(issue #791). Both findings now clear: the tree carries every live line (`live-longer`) and is the
newer committed copy (`live-edited-not-tree`).

## Verification

- `cmp` tree vs live: byte-identical, rc=0 (4894 b each).
- `HERMES_PROFILES_HOME="$HOME/.hermes/profiles" python3 scripts/check_agent_profiles.py check`
  → rc=0, 0 findings, 1405 live/tree pairs compared, run stamped 2026-11-28T14:52:11Z.
- `make -s sync-agent-profile PROFILE=llgenie-pr-reviever CHECK=1` → rc=0, 65 files byte-identical.
- `make -s check-docs` and `make -s skills-validate` at the PR head (recorded in the PR comments
  with their run ids).

No merge, no arm, no other lane's file edited. Author: Andy Holst <andy.holst@protonmail.com>.

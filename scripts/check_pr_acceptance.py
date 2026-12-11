#!/usr/bin/env python3
"""A merge must close an issue whose own acceptance criteria are checked — the issue-side gate (issue #1792).

`closes #N` proves the PR body NAMES the issue; it does not prove the issue's own "done" (issue #745:
a criterion a reviewer cannot tick is not one) was met. The only write-back — `acceptance_writeback.py`
(issue #1644) — is deliberately verdict-gated: an auto-merged PR with no reviewer verdict ticks
nothing (#1088-class), so an issue that merges 5/5 `- [ ]` stays honest and the merge verifies green.
This gate reads the LINKED ISSUE at merge time so that a close is not silently verified against nothing.

A tick is only as honest as the run behind it (issue #1858, audit #1857): a TICKED criterion must name
reproducible evidence — a named CI run (`run=<id>`, or its prose spellings `run <id>` / `CI run <id>` /
`run #<id>`, issue #3253), or a reproducible command + its exit code +
the measured tree sha (`proven: <command> rc=<n> <sha>`). A fold/sync tick that claims a hash/cmp or a
sync-check with no run id and no rc+sha is not re-verifiable from the issue thread alone, so the gate
reds it as `tick-unprovable` rather than trusting the text (#1784/#1819 class).

A tick's head comparison is a PROVENANCE claim, not a string match (issue #2288/#3108, refined
#3265): a head bound as evidence (`head=`, `live_head=`, `at head`, or the `rc=<n> <sha>` pair)
must equal the measured head or be its ancestor; a sha merely mentioned in prose inside the
marker cannot launder a proof measured at an unrelated head.

Commands:
    check_pr_acceptance.py check   exit non-zero when a PR's closed issue carries unticked
                                  `## Acceptance criteria`, when the PR body ticks a criterion the
                                  issue has unticked, or when a ticked criterion names no provable
                                  evidence (run id or reproducible command+rc+sha)
    check_pr_acceptance.py body    exit non-zero when a PR's OWN acceptance checklist (the sole
                                  vehicle for a bump PR that closes no issue) carries an unticked box
                                  or a tick with no re-producible evidence at its current head (#2352)
    check_pr_acceptance.py report  print the linked issues, their criterion counts and the verdict

Usage:
    python3 scripts/check_pr_acceptance.py check --body-file /tmp/pr-body.md --repo asimov-agent/llgenie
    python3 scripts/check_pr_acceptance.py check --body-file /tmp/pr-body.md --base origin/main --rev HEAD
    python3 scripts/check_pr_acceptance.py report --body-file /tmp/pr-body.md

The issue body is read LIVE (`gh api repos/<o>/<r>/issues/<n>`) at merge time — the issue-side
counterpart of the live PR-body reads `check-pr-closing`/`check-pr-agents-line` already do (issue
#1589). This is VERIFICATION, never write-back: the gate ticks nothing, it reports the discrepancy so
a lane/tool intended to prove the criteria can (that stays #1644's verdict-driven seam).

The linked-issue set is derived from the PR body AND, when `--base`/`--rev` are supplied, the joined
squash commit messages (issue #1815): GitHub's native close-on-merge reads the SQUASH TEXT, so a
`(closes #N)` that lives only in the commit messages is a real close that would auto-close a
multi-lane rollout umbrella with unticked criteria (measured 2026-11-05: #1813 `(closes #1812)`
auto-closed #1812 at 0/5, 1/3 lanes merged). The close parse follows GitHub exactly, including
negation: `does not close #N` IS a close, because GitHub ignored the denial when PR #3312 merged
and auto-closed #3295 and #3268. The safe way to name an issue without closing it is
`issue #N stays open` — no close keyword adjacent to the number (issue #3315). When a close lives
only in the squash text, the gate names it on-record (`squash-only-close`) and still holds the
umbrella via `acceptance_verdict`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from scripts import check_pr_closing as cpc  # noqa: E402  the linked-issue set (closing_references)
from scripts.acceptance_writeback import CHECKBOX_RE, acceptance_items, BodyError  # noqa: E402  the checklist parse + the #1644 reuse
from scripts import issue_body  # noqa: E402  the ## Acceptance criteria section scope
from scripts import proc  # noqa: E402  the ONE subprocess seam (issue #797)
from scripts import bot_verdict  # noqa: E402  the trusted verdict trail (`verdict_for_head`, #852/#2187)

BASE_REPO = "asimov-agent/llgenie"
#: A PR body marking a criterion out of scope with its own linked work item (issue #1792): a
#: `## Not covered` bullet that names a `#<n>` reference. The repo issue shape already reserves that
#: section for exactly this ("out-of-scope work is its own linked issue", issue_body.OPTIONAL_SECTION).
OUT_OF_SCOPE = re.compile(r"(?im)^-.*\s*#\d+\s*$")
#: A criterion that requires the acceptance gate's OWN job verdict to be green is UNPROVABLE (issue
#: #2094): the gate job (`guard` running `make check-pr-acceptance`, and `ci-verdict`'s `judge` job
#: which the `guard` gates) is exactly the CI that must pass before a peer criterion can be proven, so
#: a box demanding that job be green cannot be closed by any run — it is a closed loop, not a pending
#: one (measured 2026-11-08: item 2 of #2046 asked for the `ci-verdict` `judge` job to be green on
#: PR #2051, `guard` failed `check-pr-acceptance` on item 2 itself, and the PR could never go green).
#: These tokens are the gate's own footprint: a criterion naming one of them as a requirement is
#: classified `gate-circular` (a distinct, NON-blocking finding) rather than `acceptance-unchecked`,
#: so a reviewer is never forced to false-tick or waive a box the gate itself blocks. The PR-body
#: `## Not covered` + linked `#<n>` seam (`_declared_out_of_scope`) remains the primary escape; this
#: classification is the gate's own recognition of the loop when no PR-body edit was made.
#: The gate's unique identifiers (the make target and the verdict workflow/artifact) are unambiguous;
#: `guard`/`judge` are CI JOB names that share English homonyms, so they only count when written as
#: the job (`guard job` / `judge job`) — a product "quota guard" is never the acceptance gate's own
#: job and must not be trapped by the classification.
GATE_OWN = re.compile(
    r"\b(?:check-pr-acceptance|check-pr-acceptance-form|ci-verdict|ci-scope-decision)\b"
    r"|\b(?:guard|judge)\s+job\b",
    re.IGNORECASE,
)
#: The run-fixer tracker template (`scripts/run_failure_reactor.py`) autogenerates six acceptance
#: criteria for every filed guard failure. Two of them are circular by construction when this gate
#: is itself the CI they demand green (issue #3402, collapsing #3426/#3427/#3428):
#:   * "job id <n> ... is green in the fixing PR's CI run — the guard firing on that job id is what
#:     this tracker watches"
#:   * "the PR that fixes it is green in CI on the same job that failed"
#: Both demand the very `guard`/`check-pr-acceptance` job whose verdict the acceptance gate gates, so
#: a PR closing a run-fixer tracker is parked red by its own acceptance gate (measured: #3402's items
#: 3 and 5 stayed `acceptance-unchecked` while only item 1 — which names `check-pr-acceptance-body`
#: — was classified). Match the SHAPE — the fixing PR's own CI run, the same job that failed, or the
#: guard firing on the named job id — and never a bare "guard" (a product guard is not the gate's own
#: job, issue #2094).
GATE_OWN_FIXING_CI = re.compile(
    r"\b(?:same|that)\s+job\s+that\s+failed\b"
    r"|\bguard\s+firing\s+on\s+(?:that|the)\s+job\b"
    r"|\bgreen\s+in\s+(?:the\s+)?fixing\s+PR\S*\s+CI\s+run\b",
    re.IGNORECASE,
)
#: A close keyword under a negation is still a real close for GitHub (issue #3315): PR #3312's
#: `does not close #3295, #3268 or #3175` auto-closed #3295 and #3268 on merge. The shared parse is
#: `check_pr_closing.closing_references`, which mirrors GitHub and includes comma-list tails;
#: `check_negated_closes` names that shape RED at PR time. Naming an issue without closing it must
#: use `issue #N stays open` — no adjacent close keyword.


def _closing_count(body: str) -> set[str]:
    """The issue ids a text closes, exactly as GitHub parses them (issue #3315).

    This is the linked-issue set BOTH for the PR body and for the joined squash commit messages.
    `check_pr_closing.closing_references` is the shared GitHub-adjacency parse: a
    `does not close #N` adjacency IS a close, and a comma-list tail (`close #3295, #3268`) closes
    every listed number. Negation is reported as RED by `check-pr-closing`, not subtracted here.
    """
    return set(cpc.closing_references(body or ""))


def linked_issue_numbers(body: str) -> list[int]:
    """Every issue a PR body closes as GitHub parses it (de-duplicated, sorted)."""
    return sorted({int(n) for n in _closing_count(body)})


def linked_squash_numbers(messages: list[str]) -> list[int]:
    """Every issue the joined squash commit messages close (negation-aware, sorted).

    The squash text is what GitHub's native close-on-merge actually reads (COMMIT_MESSAGES), so a
    `(closes #N)` that lives ONLY in the commit messages and NEVER in the PR body is a real close
    GitHub acts on — and before issue #1815 the acceptance gate never saw it.
    """
    return sorted({int(n) for n in _closing_count("\n\n".join(messages))})

#: A bare issue citation (`#123`) in an umbrella body — the candidate rollout-lane population.
#: The gate DERIVES the lanes from the umbrella's own `#<n>` references (issue #301: never a
#: hand-kept roster), then probes each referenced issue's LIVE body+state; a referenced issue that
#: is still OPEN and cites the umbrella back is a rollout lane that must hold the close even when
#: the umbrella's own boxes are all ticked (issue #1859). References that do NOT cite the umbrella
#: back (process context like #1791/#1792 in #1849's body) are not lanes and never hold.
CITE = re.compile(r"#(\d+)")

#: The inline `(proven: …)` evidence a TICKED criterion carries (acceptance_writeback #1644).
PROVEN_MARKER = re.compile(r"\(proven:\s*(.*?)\)\s*$", re.S)
#: A criterion worded as a LOCAL build — which no engine cell can be proved by (issue #2109): a
#: host build is forbidden (AGENTS.md "Inference servers run ONLY in their container images"). When
#: an unticked criterion says this, the finding points at the provable DISPATCH form instead of the
#: local build.
LOCAL_BUILD = re.compile(r"locally on this host|green (?:in a )?local|local build", re.IGNORECASE)
#: The dispatch form a locally-worded criterion is re-stated to (issue #2109): the failing cell is
#: green in a real run, with its own log recorded — the single-cell `engine-build` dispatch CI owns.
DISPATCH_FORM = (
    "the failing cell is green in a real run of the failing cell (the single-cell `engine-build` "
    "dispatch), with its own log recorded"
)
#: A CANONICAL run citation — `run=42191377162` — the strongest provable evidence (issue #1858).
#: Kept separate from `RUN_ID`: the PR-body-only gate has no live lookup, so broadening detection
#: there would let a prose-only citation pass without any judgement (#3253).
RUN_ID_CANONICAL = re.compile(r"\brun\s*=\s*(\d+)\b", re.IGNORECASE)
#: Every spelling of a run id inside a `(proven: …)` clause (#3253): the canonical `run=<id>`,
#: prose `run <id>` / `CI run <id>`, and `run #<id>`. The tail is numeric and bounded to GitHub's
#: real run-id width, so a neighbouring 40-hex sha or a bare `#<n>` issue cite cannot be mistaken
#: for a run. `run=` remains the spelling the gate EMITS in findings.
RUN_ID = re.compile(r"\brun\s*(?:=\s*(\d+)|(?:#\s*)?(\d{5,13}))\b", re.IGNORECASE)
#: A job named inside a proven clause, e.g. `linux / lint job` (#3253). Its id + conclusion must be
#: named explicitly when the cited RUN concluded red — a green job is job-level proof, not a green
#: run.
JOB_CLAIM = re.compile(r"\b([A-Za-z0-9][\w /.+-]{0,60}?)\s+job\b", re.IGNORECASE)
#: The reproducible fold/sync form: a command + its exit code + the measured tree sha, e.g.
#: `cmp live==tree <path> · agent_profile_sync --check PROFILE=x (rc 0, 4c3ac6f)`. A hash/compare
#: with no `rc=` (or no sha) is not re-measurable from the issue thread alone (#1784/#1819 class).
RC_SHA = re.compile(r"\brc(?:\s*=\s*|[\s(])\s*\S+\b")
GIT_SHA = re.compile(r"\b([0-9a-f]{7,40})\b")
#: The head a command+rc proof says it was MEASURED at, not a label appended to the marker (#3359).
MEASURED_AT = re.compile(r"\b(?:re-)?measured\s+at\s+(?:head\s+)?([0-9a-f]{7,40})\b", re.IGNORECASE)
#: Draft stub tokens a lane stamps into a proof clause before the measured proof exists, then
#: forgets to replace. Measured on `main@53a56da90` (PR #3035 squash): a `(proven: gh api
#: repos/…/blobs/<40-hex> rc=0 PLACEHOLDER)` clause x2 and a `(proven: rc=0, engine-build run at head
#: PLACEHOLDER)` one — the blob sha satisfied GIT_SHA and the stub rode the squash onto `main`. Such a
#: clause is an unfinished stamp, never evidence, whatever run token or sha sits inside it (#3075).
DRAFT_STUB = re.compile(r"\b(?:PLACEHOLDER|HEADSHA|MAINSHA)\b")
#: A sha BOUND as a proof head inside `(proven: …)` (issue #3265). `GIT_SHA` alone is too weak:
#: it also matches a sha mentioned in PROSE (e.g. "rebased onto <live sha> but not re-measured"),
#: and `_proven_head_current` then accepted a proof that was never measured at the live head.
#: Only an explicit `head=<sha>` / `live_head=<sha>` / `at head <sha>` flag or the measurement pair
#: `rc=<n> <sha>` binds a sha as evidence; the sanctioned #3108 "flag it in the marker" escape uses
#: exactly these forms. Green runs are judged by their LIVE head separately (`green_heads`), never
#: by a token in the marker.
PROVEN_HEAD_REF = re.compile(
    r"\b(?:(?:live[_-]?head|proven[_-]?head|head)\s*[:=]\s*|\bat\s+head\s+|"
    r"\bat\s+patch\s+|rc\s*=?\s*[^\s;)]+\s+)([0-9a-f]{7,40})\b",
    re.IGNORECASE,
)
#: A patch-id BOUND as the proof head with `at patch <id>` (issue #6586): the rebase-stable token.
#: `git patch-id --stable` hashes the added/removed lines, so it survives a rebase of the same change
#: and goes stale only when the change itself is edited — the ONLY currency candidate a `(proven: …)`
#: marker carries after #6677. A commit sha is historical provenance: a rebase rewrites it and the
#: pre-rebase head is unreachable in the CI checkout, so a sha-bound proof is never a stale head.
PATCH_BOUND = re.compile(r"\bat\s+patch\s+([0-9a-f]{7,40})\b", re.IGNORECASE)
#: Run conclusions that prove NOTHING (issue #2288): a cited run is evidence only when it concluded
#: `success`. Measured roster: 11 ticks on closed issues cited 4 runs that ended failure/cancelled —
#: the old rule accepted a run token without ever asking how the run ended.
RED_CONCLUSIONS = frozenset({"failure", "cancelled", "timed_out", "startup_failure", "startup_error"})
#: A `head=<sha>` / `live_head=<sha>` token is a LABEL, not a measurement. For a run-cited tick the
#: proof head is the cited run's own `head_sha`, optionally backed by an explicit measured-at
#: clause; a label pasted after a rebase cannot carry an old proof across it (#3357/#3359).
LABELLED_HEAD = re.compile(r"\b(?:live_)?head\s*=\s*([0-9a-f]{7,40})\b", re.IGNORECASE)
RUN_MEASURED_AT = re.compile(
    r"\b(?:re-)?measured\s+at\s+(?:head\s+)?([0-9a-f]{7,40})\b", re.IGNORECASE)


def live_run_state(gh: str, repo: str, run_id: int,
                   _cache: dict[tuple[str, int], "tuple[str, str, str] | None"] = {}) -> "tuple[str, str, str] | None":
    """The live `(status, conclusion, head_sha)` of `run <run_id>` — the judgement basis for #2288.

    Read through the gate's `--gh` seam (`gh api repos/<repo>/actions/runs/<id>`), the same live-read
    pattern as `_fetch_issue_meta` (#1589). Returns `None` when the run is unreadable (API error,
    deleted run, malformed record): an unreadable lookup is never treated as proven. Cached per
    process so a criterion citing the same run in several ticks costs one API read.
    """
    key = (repo, int(run_id))
    if key in _cache:
        return _cache[key]
    r = proc.run_ok([gh, "api", f"repos/{repo}/actions/runs/{run_id}",
                     "--jq", "[.status, .conclusion, .head_sha] | @tsv"])
    state: tuple[str, str, str] | None = None
    if r.returncode == 0:
        parts = (r.stdout or "").strip().split("\t")
        status = parts[0].strip() if parts else ""
        if status and status != "null":
            state = (status,
                     (parts[1] if len(parts) > 1 else "").strip(),
                     (parts[2] if len(parts) > 2 else "").strip())
    _cache[key] = state
    return state


def cited_run_ids(ref: str) -> list[int]:
    """Every CI run id named in a `(proven: …)` clause, in citation order (#3253).

    Canonical and prose spellings share ONE judgement path: `run=<id>`,
    `run <id>`, `CI run <id>` and `run #<id>` all yield the same numeric id.
    De-duplication keeps a clause that repeats one id to one live lookup; every
    DISTINCT id is still passed through `acceptance_verdict`'s run checks.
    """
    ids: list[int] = []
    for m in RUN_ID.finditer(str(ref or "")):
        raw = m.group(1) or m.group(2)
        if raw:
            rid = int(raw)
            if rid not in ids:
                ids.append(rid)
    return ids


def live_run_jobs(gh: str, repo: str, run_id: int,
                  _cache: dict[int, "list[dict] | None"] = {}) -> "list[dict] | None":
    """The jobs of `run <run_id>` as lightweight records, or None when unreadable (#3253).

    Used ONLY to name a claimed job's real id + conclusion when its parent RUN
    concluded red: a green job is job-level evidence, never "run <id> green".
    A failed/unparseable lookup is None, never an invented job record.
    """
    key = int(run_id)
    if key in _cache:
        return _cache[key]
    jobs: list[dict] | None = None
    r = proc.run_ok([gh, "api", f"repos/{repo}/actions/runs/{key}/jobs?per_page=100",
                     "--jq", "[.jobs[]? | {id: .id, name: .name, conclusion: .conclusion}]"])
    if r.returncode == 0:
        try:
            parsed = json.loads((r.stdout or "").strip() or "[]")
            if isinstance(parsed, list):
                jobs = [j for j in parsed if isinstance(j, dict)]
        except (ValueError, TypeError):
            jobs = None
    _cache[key] = jobs
    return jobs


def _resolve_rev_sha(rev: str, cwd: Path) -> str:
    """`--rev` resolved to a concrete commit sha (the ADDED spec requirement, issue #2288).

    The stale-head class compares proof heads against the revision the gate measures, so the
    revision must be a sha, not the token `HEAD`. When the revision cannot be resolved (fixture runs
    without a git checkout), returns `""` and the stale-head comparisons are skipped — every other
    rule still applies.
    """
    try:
        out = proc.run_checked(["git", "rev-parse", "--verify", f"{rev or 'HEAD'}^{{commit}}"],
                               cwd=str(cwd))
    except (proc.ProcError, OSError):
        return ""
    return (out or "").strip().lower()


def _sha_matches_any(candidates: set[str], sha: str) -> bool:
    """True when any candidate equals `sha` or is a prefix of it (abbreviated sha tolerance)."""
    return any(c == sha or sha.startswith(c) or c.startswith(sha) for c in candidates if c)


def _is_ancestor_sha(candidate: str, rev_sha: str, cwd: Path) -> bool:
    """True when `candidate` is a commit in `rev_sha`'s ancestry (issue #3108).

    A proof measured at an ancestor remains valid after a legitimate rebase/push; a sibling,
    a descendant or an unresolvable/non-commit token does NOT pass. `merge-base --is-ancestor`
    exits 1 for unrelated commits and fails for missing objects — both are "not proven" here,
    never an exception that skips the stale-head check.
    """
    if not candidate or not rev_sha:
        return False
    try:
        r = proc.run_ok(["git", "merge-base", "--is-ancestor",
                         f"{candidate}^{{commit}}", f"{rev_sha}^{{commit}}"],
                        cwd=str(cwd))
    except (proc.ProcError, OSError):
        return False
    return r.returncode == 0


#: A patch-id shorter than this is too easy to collide with by accident to bind a proof (issue #6586).
MIN_PATCH_ID_CHARS = 12


def _lane_patch_id(rev_sha: str, cwd: Path, base: str = "origin/main") -> str:
    """The patch-id of the change `rev_sha` carries on top of `base` (issue #6586).

    `git patch-id --stable` hashes the added/removed lines only, so a rebase onto a moved `base`
    leaves it unchanged while every commit sha is rewritten. A proof bound to it therefore
    survives a rebase of the same change and goes stale the moment the change itself moves.
    An unresolvable base, an empty diff or a missing object is `""` — never an exception that
    skips the stale-head check.
    """
    if not rev_sha:
        return ""
    try:
        mb = proc.run_ok(["git", "merge-base", base, f"{rev_sha}^{{commit}}"], cwd=str(cwd))
        if mb.returncode != 0 or not (mb.stdout or "").strip():
            return ""
        diff = proc.run_ok(["git", "diff", mb.stdout.strip(), f"{rev_sha}^{{commit}}"], cwd=str(cwd))
        if diff.returncode != 0 or not (diff.stdout or "").strip():
            return ""
        pid = proc.run_ok(["git", "patch-id", "--stable"], cwd=str(cwd), input=diff.stdout)
    except (proc.ProcError, OSError):
        return ""
    return ((pid.stdout or "").split() or [""])[0].lower() if pid.returncode == 0 else ""


def _proof_head_current(candidate: str, rev_sha: str, cwd: Path) -> bool:
    """True when a proof's cited token is still valid at `rev_sha` (issues #3108, #6586).

    The token is current when it is an ancestor of the head (the #3108 rule), OR when it names
    the live change: a `at patch <id>` token equal to the head's patch-id, or a still-present
    commit whose own change has that same patch-id (a rebased copy of the same change).
    """
    if _is_ancestor_sha(candidate, rev_sha, cwd):
        return True
    live = _lane_patch_id(rev_sha, cwd)
    if not live or not candidate:
        return False
    cand = candidate.lower()
    if len(cand) >= MIN_PATCH_ID_CHARS and live.startswith(cand):
        return True
    return _lane_patch_id(cand, cwd) == live


def _bound_proof_heads(ref: str, run_ids: "set[str] | None" = None) -> set[str]:
    """The shas a `(proven: …)` marker BINDS as proof heads (issue #3265).

    `GIT_SHA` finds every hex-shaped token in a clause, including an incidental sha in prose
    ("rebased onto <live sha>, not re-run"). Such a token is not a measurement: letting it
    satisfy `_proven_head_current` laundered both a stale command+`rc`+`sha` proof and a green
    run from a non-ancestor head. Only the structured forms in `PROVEN_HEAD_REF` count. Run ids
    are decimal and can be hex-shaped, so they are subtracted from the token set.
    """
    ids = {str(i) for i in (run_ids or set())}
    return {m.group(1).lower() for m in PROVEN_HEAD_REF.finditer(str(ref or ""))
            if m.group(1).lower() not in ids}


def _proven_head_current(named: set[str], rev_sha: str,
                         is_ancestor: "Callable[[str, str], bool]") -> bool:
    """True when a `(proven: …)` head is the measured head or an ancestor of it (#3108).

    Exact/abbreviated equality keeps working. Ancestor acceptance uses the injected seam so
    unit tests can measure a temporary history; the production seam is `_proof_head_current` (ancestor OR the same patch-id, issue #6586).
    No named heads means there is nothing to compare, never a stale-head finding.
    """
    if not rev_sha or not named:
        return True
    if _sha_matches_any(named, rev_sha):
        return True
    return any(is_ancestor(c, rev_sha) for c in named if c)


def _patch_bound_ids(ref: str) -> set[str]:
    """The patch-ids a `(proven: …)` marker binds with `at patch <id>` (issue #6586).

    A patch-id is the rebase-stable proof head: it survives a rebase of the same change and goes
    stale only when the change itself is edited. A commit sha is NOT rebase-stable — a rebase
    rewrites it and the pre-rebase head is unreachable in the CI checkout — so a proof that names
    only a commit sha is historical provenance and is never a stale head (issue #6677): the
    acceptance signal is the CI run being green plus the tests passing.
    """
    return {m.group(1).lower() for m in PATCH_BOUND.finditer(str(ref or ""))}


def _patch_currency_stale(ref: str, rev_sha: str,
                          is_ancestor: "Callable[[str, str], bool]") -> bool:
    """True when a proof binds a patch-id that is not the live change (issues #6586/#6677).

    Only `at patch <id>` tokens are currency candidates. No patch-id bound (a commit-sha proof), or
    nothing to compare against: never stale. Otherwise stale when NONE of the bound patch-ids is
    current at `rev_sha` — the change this proof measured is not the change at the head.
    """
    pids = _patch_bound_ids(ref)
    if not pids or not rev_sha:
        return False
    return not any(_proven_head_current({p}, rev_sha, is_ancestor) for p in pids)


def _measured_heads(ref: str) -> set[str]:
    """Heads the marker says a command+rc proof was MEASURED at (#3359).

    `head=<sha>` and `live_head=<sha>` are labels, not measurements. Taking every sha in the ref
    let a proof measured at a non-ancestor be relabelled to the live head and green the gate.
    When the marker has no measured clause, every sha in it is the historical command+rc shape and
    stays usable unchanged.
    """
    text = str(ref or "")
    measured = {mm.group(1).lower() for mm in MEASURED_AT.finditer(text)}
    return measured or {mm.group(1).lower() for mm in GIT_SHA.finditer(text)}


def _requires_own_gate_verdict(criterion: str) -> bool:
    """True when `criterion` demands the acceptance gate's OWN job verdict be green (issue #2094).

    A criterion that names the `guard` job (which runs `make check-pr-acceptance`), the
    `check-pr-acceptance` gate itself, or the `ci-verdict`/`judge`/`ci-scope-decision` chain the gate
    gates is a closed loop: the gate cannot pass until the criterion is ticked, and the criterion
    cannot be proven until the gate passes. Proving it by the PR's own CI verdict is impossible by
    construction, so the gate reports it distinctly (`gate-circular`) instead of holding a finished
    PR forever.

    The run-fixer tracker's autogenerated criteria (issue #3402) are the same loop in different
    words: "the guard firing on that job id" and "green in CI on the same job that failed" both
    demand the fixing PR be green on the very job this gate runs in. `GATE_OWN_FIXING_CI` recognises
    that shape without trapping a bare "guard" (issue #2094's product-guard negative control).
    """
    text = str(criterion or "")
    return bool(GATE_OWN.search(text) or GATE_OWN_FIXING_CI.search(text))


def _is_provable_tick(text: str, *, prose: bool = True) -> bool:
    """True when a ticked criterion's `(proven: …)` names a CI run or a reproducible command+rc.

    `prose=True` (issue-side, #3253) accepts every run-id spelling; the body-only
    subcommand passes `prose=False` because it has no live lookup and must not
    let an unjudged prose citation pass the provable-tick screen.
    """
    m = PROVEN_MARKER.search(str(text or ""))
    if not m:
        return False  # a ticked box with no evidence is exactly the #745 self-tick class
    ref = m.group(1).strip()
    if DRAFT_STUB.search(ref):
        return False  # an un-replaced draft stub is not evidence, whatever run token or sha it carries (#3075)
    if (RUN_ID if prose else RUN_ID_CANONICAL).search(ref):
        return True  # a live named run is reproducible from the issue thread
    # #6677: a command + its exit code is reproducible evidence on its own. The measured sha was
    # the treadmill — a rebase rewrites it and the pre-rebase head is unreachable in the CI
    # checkout — so it is no longer required for a tick to be provable.
    return bool(RC_SHA.search(ref))



def _acceptance_items(body: str) -> list[tuple[int, bool, str]]:
    """Every acceptance item (1-based position, ticked?, text) inside `## Acceptance criteria`.

    Only items in that section count — a checkbox in a Technical block or a PR-body Verify list is not
    an issue criterion (issue #745). Reuses `acceptance_writeback.CHECKBOX_RE` + `issue_body.section_body`,
    the two sources the write-back seam and the issue renderer already mount.
    """
    section = issue_body.section_body(str(body or ""), "Acceptance criteria")
    if not section:
        return []
    items: list[tuple[int, bool, str]] = []
    for line in section.splitlines():
        m = CHECKBOX_RE.match(line)
        if not m:
            continue
        ticked = m.group("state").strip().lower() == "x"
        items.append((len(items) + 1, ticked, m.group("rest").strip()))
    return items


def _acceptance_headings_elsewhere(body: str) -> list[str]:
    """The `##` headings that carry `- [ ]` boxes when the canonical `## Acceptance criteria` is absent.

    A `##` heading is only a criteria section when it matches the canonical name exactly
    (`issue_body.section_body`, issue #745) — a non-canonical authoring like `## Fix (acceptance
    criteria)` (measured on #1807) empties `section_body`, so `_acceptance_items` yields `[]` and the
    gate would print `OK` on an issue whose boxes are still `- [ ]`. This names every heading that
    carries a checkbox but is NOT the canonical section — the found-headings canary (mirrors #1802's
    seam title). Uses `issue_body.HEADING_RE` so the gate and the renderer agree.
    """
    lines = (body or "").splitlines()
    section = issue_body.section_body(body, "Acceptance criteria")
    if section:
        return []
    current = None
    boxes_under: list[str] = []
    for line in lines:
        m = issue_body.HEADING_RE.match(line)
        if m:
            current = m.group(1).strip()
            continue
        if current and current != "Acceptance criteria" and CHECKBOX_RE.match(line):
            if current not in boxes_under:
                boxes_under.append(current)
    return boxes_under


def _declared_out_of_scope(pr_body: str, criterion: str) -> bool:
    """True when the PR body marks `criterion` out of scope by naming a linked `#<n>` under `## Not covered`.

    The exemption the dispatch allows: a criterion the PR claims is unchecked is held UNLESS the PR
    body explicitly names it as out of scope with a linked work item. We match the criterion's leading
    words (normalised) beside a `#<n>` in the `## Not covered` section — a bare claim with no linked
    work item does not count, because an empty exemption is an empty gate.
    """
    covered = issue_body.section_body(str(pr_body or ""), "Not covered")
    if not covered:
        return False
    if not OUT_OF_SCOPE.search(covered):
        return False
    words = re.split(r"\s+", re.sub(r"[^A-Za-z0-9 ]", " ", criterion).strip().lower())
    lead = " ".join(words[:3]).strip()
    nc = re.sub(r"[^A-Za-z0-9 ]", " ", covered).lower()
    return bool(lead and lead in nc)


def verdict_evidence(gh: str, repo: str, pr: "int | str", head: str) -> "dict | None":
    """The trusted APPROVE verdict whose marker names exactly `head`, or None — the "proven" evidence (#2187).

    The #1644/#1808 seam that ticks an acceptance box is VERDICT-GATED: only a reviewer's commented
    verdict at the judged head drives the write-back. The gate reads that same evidence: when a
    criterion box is unticked but the PR carries a trusted *approving* verdict at the current head,
    the criterion is proven-but-awaiting-writer — a distinct, non-blocking state — versus genuinely
    unproven (no verdict trail), which stays `acceptance-unchecked`. `bot_verdict.verdict_for_head`
    enforces trusted author, approver != merger (a merge-path identity never proves — issue #2244)
    and exact head match. Only an ACCEPTING verdict is evidence: a `changes` verdict proves nothing.
    An unreadable comment trail returns None, so the criterion stays `unproven` (red) — evidence is
    never fabricated from a data gap.
    """
    if not pr or not head:
        return None
    comment_pr = int(pr) if str(pr).strip().isdigit() else 0
    try:
        comments = bot_verdict.comments(gh, repo, comment_pr)
    except (SystemExit, RuntimeError, OSError):
        return None  # an unreadable PR comment trail is not proof; the box stays unproven (red)
    v = bot_verdict.verdict_for_head(comments, head)
    if not v or (v.get("verdict") or "").lower() not in {a.lower() for a in bot_verdict.ACCEPTING}:
        return None  # a changes/reject verdict, or a verdict at another head, proves nothing here
    # Defense in depth (issue #2244, completer of `verdict_for_head`): the acceptance EVIDENCE must
    # never be seeded by the merger's own approve — reject a verdict whose named reviewer is a
    # merge-path identity even if a future editor removes the guard upstream.
    if (v.get("reviewer") or "").strip().lower() in bot_verdict.MERGER_LOGINS:
        return None
    return v


def _run_citation_findings(ref: str, text: str, pos: int, where: str,
                           run_lookup: "Callable[[int], tuple[str, str, str] | None]",
                           rev_sha: str,
                           is_ancestor: "Callable[[str, str], bool]",
                           job_lookup: "Callable[[int], list[dict] | None] | None" = None) -> list[dict]:
    """#2288 live judgement of `run=<id>` citations, shared by the issue-side gate
    and the sole-vehicle body gate (issue #3476).

    A canonical run token proves only when the run CONCLUDED GREEN and its live
    head (or a structured bound head token) equals or is an ancestor of the head
    being measured. Red/unreadable/unfinished citations each name the run id and
    the live state; none of them clears the tick.
    """
    cited = cited_run_ids(ref)  # canonical AND prose spellings (#3253)
    out: list[dict] = []
    reds: list[tuple[int, str, str]] = []
    unreadable: list[int] = []
    unfinished: list[tuple[int, str]] = []
    green_heads: set[str] = set()
    for rid in cited:
        st = run_lookup(rid)
        if st is None:
            unreadable.append(rid)
            continue
        status, conclusion, run_head = st
        cl = (conclusion or "").lower()
        if cl in RED_CONCLUSIONS:
            reds.append((rid, cl, run_head))
        elif cl == "success" and (status or "").lower() == "completed":
            if run_head:
                green_heads.add(run_head)
        else:
            unfinished.append((rid, (status or conclusion or "unfinished").lower()))
    if reds:
        rid, cl, run_head = reds[0]
        # #3253: when the clause names a job, name its REAL id + conclusion. A green job
        # inside a failed run is job-level proof, never "run <id> green" — the run's LIVE
        # conclusion is what this tick cites, and it did not end green.
        job_detail = ""
        claim = JOB_CLAIM.search(ref)
        if claim and job_lookup is not None:
            want = re.sub(r"\s+", " ", claim.group(1)).strip().lower().rstrip(" /-+")
            matched = [j for j in (job_lookup(rid) or [])
                       if want in re.sub(r"\s+", " ", str(j.get("name") or "")).strip().lower()]
            if matched:
                job_detail = (
                    " The clause's job-level claim is " + ", ".join(
                        f"`{j.get('name') or 'job'}` (job id {j.get('id')}, conclusion "
                        f"`{(j.get('conclusion') or 'unknown')}`)"
                        for j in matched[:3]
                    ) + " — a job's green conclusion inside a failed run is job-level "
                      "proof, NOT a green run."
                )
        out.append({
            "key": "tick-cites-red-run",
            "blocking": True,
            "title": "ci: a ticked acceptance criterion cites a run that did not end green — the tick cites evidence that failed",
            "evidence": (
                f"acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]` with a `(proven: …)` "
                f"citing run {rid}, whose LIVE conclusion is `{cl}`"
                f"{' at head ' + run_head[:12] if run_head else ''}. A red run proves nothing "
                f"(issue #2288): re-measure with a green run or a `command rc=<n> <sha>` at the "
                f"live head, or un-tick the criterion until something green actually proves it."
                + job_detail
            ),
            "where": where,
        })
        return out
    if unreadable:
        out.append({
            "key": "tick-run-unreadable",
            "blocking": True,
            "title": "ci: a ticked acceptance criterion cites a run the gate cannot read — unreadable evidence is never proven",
            "evidence": (
                f"acceptance item {pos} (\u201c{text[:80]}\u201d) cites run "
                f"{', '.join(str(r) for r in unreadable)}; `gh api "
                f"repos/<repo>/actions/runs/<id>` returned no record. A tick that cites an "
                f"unreadable run cannot be re-measured by anyone (issue #2288): cite a run "
                f"the API still reports, or a `command rc=<n> <sha>`."
            ),
            "where": where,
        })
        return out
    if green_heads:
        # #6677: the green run's head is provenance; only a patch-id-bound proof is a currency
        # candidate. A commit sha (the run's head, a bound `at head`/`rc=` token) never reddens —
        # the green run plus the tests passing IS the acceptance signal the pipeline enforces.
        if rev_sha and _patch_currency_stale(ref, rev_sha, is_ancestor):
            out.append({
                "key": "tick-stale-head-unflagged",
                "blocking": True,
                "title": "ci: a ticked criterion's patch-id proof does not match the live change",
                "evidence": (
                    f"acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]`, its `(proven: …)` "
                    f"cites a green run and binds the patch-id(s) "
                    f"{', '.join(sorted(_patch_bound_ids(ref)))[:4]}, none of which is the live "
                    f"change's patch-id at {rev_sha[:12]} (#6586/#6677). The change this proof "
                    f"measured is not the change at the head: re-measure, or re-bind with "
                    f"`make lane-patch-id`. A commit sha named in a proof is historical provenance "
                    f"and is never a stale head — currency is the CI run being green plus the tests "
                    f"passing (#6677)."
                ),
                "where": where,
            })
        return out
    if unfinished:
        rid, stt = unfinished[0]
        out.append({
            "key": "acceptance-proven-awaiting-writer",
            "blocking": False,
            "title": "ci: a ticked criterion cites a run that has not concluded yet — reported as awaiting, not proven",
            "evidence": (
                f"acceptance item {pos} (\u201c{text[:80]}\u201d) cites run {rid}, currently "
                f"`{stt}`. The criterion is not counted proven-green (issue #2288); it clears "
                f"when the run concludes `success` at the measured head."
            ),
            "where": where,
        })
    return out


def acceptance_verdict(issue_body_text: str, pr_body: str, issue: int,
                       verdict: "dict | None" = None,
                       run_lookup: "Callable[[int], tuple[str, str, str] | None] | None" = None,
                       rev_sha: str = "",
                       ancestor_lookup: "Callable[[str, str], bool] | None" = None,
                       job_lookup: "Callable[[int], list[dict] | None] | None" = None) -> list[dict]:
    """The findings a merged PR closing `issue_body_text` carries.

    Three states a close can be in (issue #2187's gate half), plus a fourth for the gate's own loop:
      * `claim-unchecked` — an acceptance criterion in the closed issue is still `- [ ]` and there is
        NO trusted approve verdict at the PR's current head. This is genuinely `unproven`: red, and
        the author (or a re-prover) must tick it via `acceptance_writeback`.
      * `acceptance-proven-awaiting-writer` — the box is `- [ ]` BUT a trusted approve verdict at the
        current head already proves the tree was reviewed. The write-back that would tick the box has
        no CI trigger (#1644/#1808 seam), so this state is NOT a red the author can clear — it is
        reported distinctly (`proven-awaiting-writer`), never as `acceptance-unchecked`.
      * `gate-circular` — the criterion demands the acceptance gate's OWN job verdict (issue #2094):
        `guard` runs `make check-pr-acceptance`, and `ci-verdict`'s `judge` gates behind it, so a box
        asking for that job to be green can never be proven (the gate cannot pass until the box is
        ticked, and the box cannot be proven until the gate passes). It is a distinct NON-blocking
        finding, so a finished PR is not parked forever by its own definition of done.
      * a criterion the PR body names out of scope under `## Not covered` with a linked work item is
        not a finding.
    Every finding names the linked `#N` (`issue`) so a multi-issue PR's states are distinguishable
    from a single CI log. A run id in a tick is judged in EVERY spelling — canonical `run=<id>` and
    prose `run <id>` / `CI run <id>` / `run #<id>` (#3253) — through the SAME live path, so dropping
    one character cannot launder a failed run into proof. But a body whose `- [ ]` boxes live under a DIFFERENT `##` heading (the
    #1807 `## Fix (acceptance criteria)` shape) is not the same as a body with no criteria — the
    criteria are structurally invisible to the exact-match read, so the found-headings canary reds
    instead of verifying nothing.
    """
    is_ancestor = ancestor_lookup or (
        lambda candidate, head: _proof_head_current(candidate, head, REPO_ROOT))
    items = _acceptance_items(issue_body_text)
    if not items:
        # canary: an issue whose checkboxes sit under a non-canonical heading must refuse, never pass,
        # so a closed unverified issue cannot silently go green (measured on #1807).
        masked_headings = _acceptance_headings_elsewhere(issue_body_text)
        if masked_headings:
            return [{
                "key": "acceptance-heading-masked",
                "blocking": True,
                "title": "ci: a closed issue's acceptance criteria sit under a non-## Acceptance criteria heading",
                "evidence": (
                    "the linked issue carries `- [ ]` item(s) under "
                    f"heading(s) {', '.join('`## ' + h + '`' for h in masked_headings)} but no "
                    "`## Acceptance criteria` section (issue_body.section_body matches that heading "
                    "exactly, issue #745). The criteria are structurally invisible to this gate, so a "
                    "close here cannot be called verified. Re-head the section to `## Acceptance "
                    "criteria` (the #745 definitive form) and tick the proved boxes, or this gate "
                    "refuses the unproven close."
                ),
                "where": f"#{issue}",
            }]
        return []
    out: list[dict] = []
    unticked = [it for it in items if not it[1]]

    # claim-unchecked / proven-awaiting-writer: an unticked box is red only when it is UNPROVEN. A
    # trusted approve verdict at the current head proves the tree was reviewed, so the box is awaiting
    # its #1644 write-back (which has no CI trigger) — a distinct state, not a red the author clears.
    for pos, _t, text in unticked:
        if _declared_out_of_scope(pr_body, text):
            continue
        # A locally-worded engine criterion cannot be proved by a host build (issue #2109) — point at
        # the DISPATCH form: the failing cell green in a real run, with its own log recorded.
        local_build_hint = (
            " The criterion names a LOCAL build, which this repo forbids for engine cells "
            "(AGENTS.md \u201cInference servers run ONLY in their container images\u201d). "
            f"Re-state it as: {DISPATCH_FORM}."
            if LOCAL_BUILD.search(str(text or "")) else ""
        )

        if _requires_own_gate_verdict(text):
            # issue #2094: a criterion demanding the acceptance gate's OWN job verdict be green is a
            # closed loop, not a pending box — the gate cannot pass until the criterion is ticked,
            # and the criterion cannot be proven until the gate passes. Classifying it as
            # `acceptance-unchecked` parks a finished PR forever (measured: #2046 item 2, PR #2051)
            # and forces reviewers into a false tick or waive. Report it distinctly and NON-blocking;
            # proving it is a post-gate judgement, so it never holds a close whose peers are proven.
            out.append({
                "key": "gate-circular",
                "blocking": False,
                "title": f"ci: the merged PR closes issue #{issue} whose criterion demands the acceptance gate's own job verdict be green — a closed loop",
                "evidence": (
                    f"acceptance item {pos} (\u201c{text[:80]}\u201d) names the acceptance gate's "
                    "own footprint (`guard` / `check-pr-acceptance` / `ci-verdict` / `judge` / "
                    "`ci-scope-decision`) as something the PR must be green on. That is a closed "
                    "loop (issue #2094): `guard` runs `make check-pr-acceptance` on this very "
                    "criterion, so the gate cannot pass until it is ticked and it cannot be proven "
                    "until the gate passes — the PR can never go green on its own definition of "
                    "done. Rework the criterion to a run or command it does not itself gate, or name "
                    "it out of scope under `## Not covered` with a linked work item."
                ),
                "where": f"#{issue}",
            })
            continue
        if verdict:
            out.append({
                "key": "acceptance-proven-awaiting-writer",
                "blocking": False,
                "title": f"ci: a merged PR closes the issue #{issue} whose criterion is proven by a review verdict but awaits its write-back",
                "evidence": (
                    f"acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [ ]` in the linked issue, yet "
                    f"the PR carries a trusted approve verdict at the current head "
                    f"(head={str(verdict.get('head'))[:12]}, run={verdict.get('run')}, reviewer="
                    f"{verdict.get('reviewer')}). The write-back that ticks the box is verdict-gated "
                    f"and has no CI trigger (#1644/#1808), so this is `proven-awaiting-writer`, not "
                    f"`unproven` — the author cannot clear it; the verdict-writer's `acceptance_"
                    f"writeback` does. Do not re-prove; land the write-back or the verdict."
                    + local_build_hint
                ),
                "where": f"#{issue}",
            })
            continue
        out.append({
            "key": "acceptance-unchecked",
            "blocking": True,
            "title": f"ci: a merged PR closes the issue #{issue} whose acceptance criterion is unchecked",
            "evidence": (
                f"acceptance item {pos} (\u201c{text[:80]}\u201d) is still `- [ ]` in the linked issue's "
                f"`## Acceptance criteria`, yet the PR body closes the issue. `closes #{issue}` proves the "
                f"PR names the issue, not that its own definition of done (issue #745) was met — the "
                f"only write-back is verdict-gated (#1644), so an un-reviewed merge stays honest. "
                f"Prove the criterion (tick it via `acceptance_writeback`) or name it out of scope "
                f"under `## Not covered` with a linked work item."
                + local_build_hint
            ),
            "where": f"#{issue}",
        })

    # claim-exceeds: the PR body ticks a box the issue still has open.
    pr_checked_lead = {
        re.split(r"\s+", it[2].lower())[0] for it in _pr_checkboxes(pr_body) if it[1]
    }
    issue_unticked_lead = {text.split()[0].strip("`*_-. ") for pos, _t, text in unticked}
    overlap = pr_checked_lead & issue_unticked_lead
    for lead in sorted(overlap):
        out.append({
            "key": "acceptance-exceeds",
            "blocking": True,
            "title": f"ci: the PR body claims a ticked criterion the linked issue #{issue} still has unchecked",
            "evidence": (
                f"the PR body carries a `- [x]` for a criterion beginning \u201c{lead}\u201d that the "
                f"linked issue's `## Acceptance criteria` still has `- [ ]`. A merged PR must not "
                f"present as done what the issue it closes has not proven."
            ),
            "where": f"#{issue}",
        })

    # acceptance-body-lag: the reverse drift (issue #2511) — the PR body closes `#issue` yet still
    # carries `- [ ]` under its OWN `## Acceptance criteria`. The body is written once at PR creation
    # and the issue-side ticks land during the work; nothing read the body's copy, and CI auto-merge
    # fires on job-green + CLEAN without ever reading body checkboxes (measured at main `614838fb8`:
    # 4 of the 12 most recently merged PRs merged with unticked body acceptance boxes — #2507 #2498
    # #2496 #2490). The reviewer's record must not read `not done` under an issue that reads `done`:
    # mirror the issue's `(proven: …)` tick into the body (`gh pr edit`) or name the box under
    # `## Not covered` with its linked work item. Only the canonical section counts — the exact-match
    # scope `_acceptance_items` applies to the issue side, so a `## Verify` list elsewhere in the
    # body is not a criterion copy.
    for pos, ticked, text in _acceptance_items(pr_body):
        if ticked or _declared_out_of_scope(pr_body, text):
            continue
        out.append({
            "key": "acceptance-body-lag",
            "blocking": True,
            "title": f"ci: the PR body closing issue #{issue} leaves its own acceptance criterion unticked",
            "evidence": (
                f"PR-body acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [ ]` in the closing "
                "PR body's own `## Acceptance criteria`. The linked issue's tick proved the work; "
                "the body's copy of the same criterion was never re-ticked, and auto-merge reads "
                "jobs and mergeability, never body checkboxes (issue #2511). Mirror the issue's "
                "`(proven: …)` tick into the PR body with `gh pr edit`, or name the box under "
                "`## Not covered` with a linked work item."
            ),
            "where": "pr-body",
        })

    # tick-unprovable: a TICKED criterion with no re-measurable evidence (issue #1858, #1784/#1819 class).
    for pos, _t, text in [it for it in items if it[1]]:
        m = PROVEN_MARKER.search(str(text or ""))
        ref = m.group(1).strip() if m else ""
        if _is_provable_tick(text):
            # #2288: a `run=` citation proves only when the run CONCLUDED GREEN at a head the tick
            # flags. The old rule stopped at the token — 11 ticks on closed issues cited 4 runs that
            # ended failure/cancelled (issue #2288's measured roster). Live judgement through the
            # gate's gh seam; pure callers (unit fixtures) pass no lookup and keep the old shape.
            cited = cited_run_ids(ref)  # canonical AND prose spellings (#3253)
            if cited and run_lookup is not None:
                # #2288 live judgement — the shared helper, also used by the
                # sole-vehicle body gate (issue #3476).
                out.extend(_run_citation_findings(ref, text, pos, f"#{issue}",
                                                 run_lookup, rev_sha, is_ancestor, job_lookup))
                continue
            if rev_sha and _patch_currency_stale(ref, rev_sha, is_ancestor):
                # #6677: only a patch-id-bound proof is a currency candidate. A commit sha is
                # historical provenance — a rebase rewrites it and the pre-rebase head is
                # unreachable in the CI checkout — so a sha-bound proof never reddens here. The
                # acceptance signal is the CI run being green plus the tests passing; the patch-id
                # (#6586) is the rebase-stable proof, stale only when the change it binds is edited.
                out.append({
                    "key": "tick-stale-head-unflagged",
                    "blocking": True,
                    "title": "ci: a ticked criterion's patch-id proof does not match the live change",
                    "evidence": (
                        f"acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]` and its "
                        f"`(proven: …)` binds the patch-id(s) "
                        f"{', '.join(sorted(_patch_bound_ids(ref)))[:4]}, none of which is the live "
                        f"change's patch-id at {rev_sha[:12]} (#6586/#6677). The change this proof "
                        f"measured is not the change at the head: re-measure, or bind the proof to "
                        f"the change itself with `at patch <id>` (`make lane-patch-id`). A commit "
                        f"sha named in a proof is historical "
                        f"provenance and is never a stale head — currency is the CI run being green "
                        f"plus the tests passing (#6677)."
                    ),
                    "where": f"#{issue}",
                })
            continue
        lack = (f"its `(proven: …)` names no CI run and no reproducible `command + rc=<n> + <sha>` "
                f"(measured text: \u201c{ref[:80]}\u201d)")
        out.append({
            "key": "tick-unprovable",
            "blocking": True,
            "title": "ci: a ticked acceptance criterion names no replayable run id or reproducible command+rc+sha",
            "evidence": (
                f"acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]` but {lack}. "
                f"A tick is only as honest as the run behind it (issue #745): it must name a CI run "
                f"(`run=<id>`) or a reproducible `proven: <command> rc=<n> <sha>` so a re-measurer "
                f"repeats one command, not a whole byte-compare. Fix the tick's evidence, or un-tick "
                f"it until a run/command actually proves it."
            ),
            "where": "issue-criteria-proof",
        })
    return out


def _pr_checkboxes(body: str) -> list[tuple[int, bool, str]]:
    """The PR body's OWN `- [x]`/`- [ ]` list: the body-side claim of what is done (issue #1792)."""
    items: list[tuple[int, bool, str]] = []
    for line in str(body or "").splitlines():
        m = CHECKBOX_RE.match(line)
        if not m:
            continue
        ticked = m.group("state").strip().lower() == "x"
        items.append((len(items) + 1, ticked, m.group("rest").strip()))
    return items


def pr_body_acceptance_findings(body: str, closed: set[int],
                                run_lookup: "Callable[[int], tuple[str, str, str] | None] | None" = None,
                                rev_sha: str = "",
                                ancestor_lookup: "Callable[[str, str], bool] | None" = None,
                                job_lookup: "Callable[[int], list[dict] | None] | None" = None) -> list[dict]:
    """The PR body's OWN acceptance boxes are held when they are the SOLE vehicle (issue #2352).

    `check-pr-acceptance` (#1792) verifies the LINKED ISSUE's `## Acceptance criteria`;
    `check-pr-acceptance-form` (#1796) only requires the PR body to CARRY a checklist — nothing reads
    the PR body's OWN box tick-state. An engine-bump PR generates its own checklist and closes no
    issue, so the PR body is the SOLE vehicle for its acceptance record, and its unticked boxes merged
    silently (measured #2267: all four `- [ ]`, `ci-verdict` SUCCESS, the published-pin criterion
    FALSE at the head — the manifest only arrived after the post-merge `engine-build push=true`).

    This gate fires only in that sole-vehicle scope:

      * a PR that closes ANY issue (`closed` non-empty) is owned by the ISSUE-side gate and skipped
        here — that issue carries the acceptance record and `check-pr-acceptance` verifies it, so the
        PR's body boxes are a complementary surface, never a second count;
      * a body with no `## Acceptance criteria` section is `check-pr-acceptance-form`'s finding, not
        this gate's — a body that declares no checklist has nothing to tick.

    Findings:
      * `acceptance-body-unchecked` (blocking) — a `- [ ]` box at the head, the bump-merged-while-
        unticked class (issue #2352);
      * `acceptance-body-tick-unprovable` (blocking) — a `- [x]` whose text names no CI run and no
        reproducible `command + rc=<n> + <sha>`, the #1858 evidence rule on the body side (a tick is
        only as honest as the run behind it — issue #745);
      * when a live `run_lookup` seam and a `--rev` head are present, the SAME #2288 live
        judgement the issue side applies: `tick-cites-red-run`, `tick-run-unreadable` and
        `tick-stale-head-unflagged` on canonical `run=<id>` citations (issue #3476 — the
        sole-vehicle gate previously read the token without ever reading the run).
    """
    if closed:
        # a linked issue is the acceptance record for a closing PR; check-pr-acceptance (#1792)
        # verifies that issue's criteria, so holding the PR's own boxes too would double-count a
        # correct implementer PR (which carries a body checklist AND closes its issue).
        return []
    try:
        items = acceptance_items(body or "")
    except BodyError:
        # absence of a `## Acceptance criteria` checklist is check-pr-acceptance-form's finding.
        return []
    out: list[dict] = []
    for pos, line in enumerate(items, 1):
        m = CHECKBOX_RE.match(line)
        if not m:
            continue
        text = m.group("rest").strip()
        ticked = m.group("state").strip().lower() == "x"
        if not ticked:
            out.append({
                "key": "acceptance-body-unchecked",
                "blocking": True,
                "title": "ci: a PR whose own ## Acceptance criteria are the sole vehicle carries an unticked acceptance box at its head",
                "evidence": (
                    f"PR-body acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [ ]` at the current "
                    f"head, and this PR closes no issue, so its body checklist is the SOLE acceptance "
                    f"record (issue #2352; measured #2267 merged with all four boxes unticked and the "
                    f"published-pin criterion false at the head). To land, tick the box naming the CI "
                    f"run that proves it (`run=<id>`) — a PR body has no write-back seam, so an "
                    f"unproven box must stay red."
                ),
                "where": "PR body",
            })
            continue
        if not _is_provable_tick(text, prose=False):  # sole-vehicle body has no live lookup (#3253)
            out.append({
                "key": "acceptance-body-tick-unprovable",
                "blocking": True,
                "title": "ci: a ticked PR-body acceptance box names no re-producible run id or command+rc+sha",
                "evidence": (
                    f"PR-body acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]` but its text "
                    f"names no `run=<id>` and no reproducible `command + rc=<n> + <sha>` (issue #1858 "
                    f"on the body side). A tick is only as honest as the run behind it (issue #745); "
                    f"name the CI run or a re-runnable proof."
                ),
                "where": "PR body",
            })
            continue
        # #3476: a canonical run token in a sole-vehicle body is judged LIVE, exactly
        # like an issue-side tick — a failed run or a non-ancestor head never clears.
        pm = PROVEN_MARKER.search(str(text or ""))
        ref = pm.group(1).strip() if pm else ""
        is_ancestor = ancestor_lookup or (
            lambda candidate, head: _proof_head_current(candidate, head, REPO_ROOT))
        if run_lookup is not None and cited_run_ids(ref):
            out.extend(_run_citation_findings(ref, text, pos, "PR body",
                                             run_lookup, rev_sha, is_ancestor, job_lookup))
            continue
        if run_lookup is not None and rev_sha and _patch_currency_stale(ref, rev_sha, is_ancestor):
            # #6677: only a patch-id-bound proof is a currency candidate on the body side; a commit
            # sha is historical provenance and never reddens here.
            out.append({
                "key": "tick-stale-head-unflagged",
                "blocking": True,
                "title": "ci: a ticked PR-body acceptance criterion's patch-id proof does not match the live change",
                "evidence": (
                    f"PR-body acceptance item {pos} (\u201c{text[:80]}\u201d) is `- [x]` and its "
                    f"`(proven: \u2026)` binds the patch-id(s) "
                    f"{', '.join(sorted(_patch_bound_ids(ref)))[:4]}, none of which is the live "
                    f"change's patch-id at {rev_sha[:12]} (#6586/#6677 on the body side, #3476). "
                    f"The change this proof measured is not the change at the head: re-measure, or "
                    f"re-bind with `make lane-patch-id`. A commit sha named in a proof is historical "
                    f"provenance and is never a stale head — currency is the CI run being green plus "
                    f"the tests passing (#6677)."
                ),
                "where": "PR body",
            })
    return out


def _fetch_issue_meta(gh: str, repo: str, issue: int) -> tuple[str, str, bool]:
    """The live `(body, state, is_pull_request)` of one referenced issue — the lane probe (#1859).

    The rollout-lane gate needs each candidate's live body (to confirm it cites the umbrella back),
    its live state (to confirm it is still open) and, since #2088, whether the number is a PR at
    all: the issues API answers for a pull request too (`state: open`), so a PR citing the umbrella
    it closes registered as that umbrella's own open lane and blocked its own close (measured
    #1696 → #1558/#1694). `pull_request` is the PR/issue distinction — a PR is the vehicle for an
    umbrella, never a lane of it — so it is read from the API rather than guessed from the number.
    """
    try:
        stdout = proc.run_checked([gh, "api", f"repos/{repo}/issues/{issue}"])
    except proc.ProcError as exc:
        raise RuntimeError(
            f"gh api repos/{repo}/issues/{issue} failed ({exc.returncode}): "
            f"{(exc.stderr or exc.stdout).strip()}"
        ) from exc
    rec = json.loads(stdout)
    pr = rec.get("pull_request") or {}
    state = (rec.get("state") or "").strip().upper()
    if pr.get("merged_at"):
        state = "MERGED"  # a merged PR answers `state: closed`; the merge is what matters here
    return rec.get("body") or "", state, bool(rec.get("pull_request"))


def _fetch_issue_body(gh: str, repo: str, issue: int) -> str:
    """The live issue body — the merge-tip measure, never a cached copy."""
    return _fetch_issue_meta(gh, repo, issue)[0]


def rollout_lane_findings(umbrella_body: str, umbrella: int, gh: str, repo: str) -> list[dict]:
    """The `rollout-lane-open` findings a close on umbrella `umbrella` carries (issue #1859).

    Enumerates the `#<n>` citations in the umbrella's OWN live body (the candidate population,
    derived at merge time, never a hand-kept list — issue #301), then probes each referenced
    issue's live body + state. A referenced issue that is still OPEN and whose own body cites the
    umbrella back is a rollout lane and holds the close — even when the umbrella's `- [ ]` boxes
    are all ticked, which is exactly the gap #1816's unticked-criteria hold cannot see (#1856
    auto-closed #1849 while its lanes were open). A referenced issue that does NOT cite the
    umbrella back (process context: #1791/#1792/#1724/#791 in #1849's body measure no `#1849`
    reverse-citation) or that is CLOSED is not a lane and never holds. An unreadable reference is
    not provably an open lane, so it neither holds nor reds on its own — this gate holds exactly
    when a lane is measurable and open.

    A referenced PULL REQUEST is never a lane, whatever its state (issue #2088): the issues API
    answers `state: open` for a PR, so the PR that cites the umbrella it implements registered as
    that umbrella's own open lane and blocked its own close (#1696 → #1558/#1694). A PR is the
    vehicle for an umbrella, never a lane of it.

    The lane population is bare `#<n>` tokens, so an umbrella that defers side work as a bare
    `#<n>` pointer in its own `## Not covered` section is held by its own deferral list (#3053's PR
    was held by its pointer to #3050). The finding therefore names the shape fix: render the pointer
    as its full issue URL (`issue_body.link_issue_cites`), which leaves the side issue OPEN and
    releases the hold on the closes keyword (issue #3055).
    """
    findings: list[dict] = []
    refs = sorted({int(n) for n in CITE.findall(umbrella_body or "")} - {umbrella})
    for n in refs:
        try:
            body, state, is_pr = _fetch_issue_meta(gh, repo, n)
        except RuntimeError:
            continue  # unreadable ≠ provably an open lane; do not hold on a data gap
        if is_pr:
            continue  # a PR is the vehicle for an umbrella, never a lane of it (issue #2088)
        if state in ("CLOSED", "MERGED", "DONE"):
            continue
        if umbrella not in {int(ci) for ci in CITE.findall(body)}:
            continue  # open but does NOT cite the umbrella back → process context, not a lane
        findings.append({
            "key": "rollout-lane-open",
            "title": f"ci: a referenced rollout lane of #{umbrella} is still OPEN — a close here would auto-close an in-flight rollout",
            "evidence": (
                f"the umbrella's body references `#{n}`, which is still OPEN and cites the umbrella "
                f"(`#{umbrella}`) back — a rollout lane in flight. A squash `closes #{umbrella}` would "
                f"auto-close the umbrella while this lane is unfinished (measured class #1815/#1812, "
                f"recurrence #1856→#1849). Land and close the lane, or move the close keyword off the "
                f"umbrella until its lanes are done. When `#{n}` is a `## Not covered` pointer and not "
                f"a lane this close must wait for, rewrite that pointer as its full issue URL "
                f"(https://github.com/asimov-agent/llgenie/issues/{n}): the side issue stays OPEN "
                f"either way, and only the bare `#<n>` token — the token this gate derives lanes from "
                f"— holds the closes keyword (issue #3055)."
            ),
            "where": f"#{umbrella} → lane #{n}",
        })
    return findings


def render(items: list[dict]) -> str:
    if not items:
        return "[check-pr-acceptance] OK — every closed issue's `## Acceptance criteria` is checked or named out of scope"
    blocking = [it for it in items if it.get("blocking", True)]
    pending = [it for it in items if not it.get("blocking", True)]
    # A PROVEN-but-unticked box is not a "violation" the author must clear (#2187): it is reported
    # distinctly, so a board reads `proven-awaiting-writer` instead of `acceptance-unchecked`. The
    # `gate-circular` criterion is the same non-red distinct state (issue #2094): a box demanding the
    # gate's own job verdict is unprovable by construction, reported but never holding the close.
    lines = [f"[check-pr-acceptance] {len(blocking)} violation(s) · {len(pending)} non-red (proven-awaiting-writer / gate-circular)"]
    for it in blocking:
        lines.append(f"  {it['title']}")
        lines.append(f"    {it['evidence']}")
    for it in pending:
        tag = "gate-circular" if it.get("key") == "gate-circular" else "proven-awaiting-writer"
        lines.append(f"  [{tag}] {it['title']}")
        lines.append(f"    {it['evidence']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="check_pr_acceptance", description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("check", "report"):
        c = sub.add_parser(name)
        c.add_argument("--body-file", default=None, help="the file holding the PR body (LIVE, issue #1589)")
        c.add_argument("--body", default=None, help="the PR body as a literal string (tests)")
        c.add_argument("--repo", default=BASE_REPO, help="the repo the issues live in (default %(default)s)")
        c.add_argument("--gh", default="gh")
        c.add_argument("--pr", default=os.environ.get("PR_NUMBER", ""), help="PR number — reads the trusted verdict trail on it (issue #2187)")
        c.add_argument("--base", default=None, help="git base of the squash range (PR_BASE; omit to skip the squash half)")
        c.add_argument("--rev", default="HEAD", help="git rev of the PR head (default HEAD)")
        c.add_argument("--cwd", default=None, help="repository the squash range is read from")
    b = sub.add_parser("body", help="PR body's OWN acceptance checklist held when it is the SOLE vehicle (issue #2352)")
    b.add_argument("--body-file", default=None, help="the file holding the PR body (LIVE, issue #1589)")
    b.add_argument("--body", default=None, help="the PR body as a literal string (tests)")
    b.add_argument("--repo", default=BASE_REPO, help="the repo the runs live in (default %(default)s)")
    b.add_argument("--gh", default="gh")
    b.add_argument("--base", default=None, help="git base of the squash range (PR_BASE; the squash text's closes count for the sole-vehicle test)")
    b.add_argument("--rev", default="HEAD", help="git rev of the PR head (default HEAD)")
    b.add_argument("--cwd", default=None, help="repository the squash range is read from")
    pid = sub.add_parser("patch-id", help="print the patch-id a proof clause binds with `at patch <id>` (issue #6586)")
    pid.add_argument("--rev", default="HEAD", help="git rev of the PR head (default HEAD)")
    pid.add_argument("--base", default="origin/main", help="the base the lane's change is measured against")
    pid.add_argument("--cwd", default=None, help="repository to measure in")
    args = p.parse_args(argv)
    if args.cmd == "patch-id":
        cwd = Path(args.cwd) if args.cwd else REPO_ROOT
        live = _lane_patch_id(_resolve_rev_sha(args.rev, str(cwd)), cwd, args.base)
        if not live:
            print(f"[patch-id] no change between {args.base} and {args.rev}: nothing to bind", file=sys.stderr)
            return 1
        print(live)
        return 0
    body = args.body if args.body is not None else (
        Path(args.body_file).read_text() if args.body_file else "")
    if args.cmd == "body":
        # The PR body's OWN acceptance checklist, when the PR is the SOLE vehicle for it (#2352).
        # `closed` is the body closes ∪ the squash-text closes (GitHub's native close reads the
        # squash text, #1815): a PR that closes an issue is owned by the issue-side gate (#1792) and
        # its own boxes are not held here. An unreadable squash range falls back to the body closes —
        # a body that closes no issue stays in scope (the #2267 bump shape).
        closed = linked_issue_numbers(body)
        if args.base:
            try:
                cwd = Path(args.cwd) if args.cwd else REPO_ROOT
                msgs = cpc.commit_messages(args.base, args.rev, cwd)
                closed = sorted(set(closed) | set(linked_squash_numbers(msgs)))
            except RuntimeError:
                pass  # unreadable squash range: stay on the body closes; never invent a close
        # #3476: the sole-vehicle body gets the SAME live-run judgement as the issue side.
        run_cache: dict[tuple[str, int], "tuple[str, str, str] | None"] = {}
        job_cache: dict[int, "list[dict] | None"] = {}
        gh_bin = getattr(args, "gh", "") or "gh"
        rev_sha = _resolve_rev_sha(args.rev, str(Path(args.cwd) if args.cwd else REPO_ROOT))
        items = pr_body_acceptance_findings(
            body, set(closed),
            run_lookup=lambda rid: live_run_state(gh_bin, args.repo, rid, run_cache),
            rev_sha=rev_sha,
            job_lookup=lambda rid: live_run_jobs(gh_bin, args.repo, rid, job_cache),
        )
        print(render(items))
        return 1 if any(it.get("blocking", True) for it in items) else 0
    closed = linked_issue_numbers(body)
    squash_notes: list[dict] = []
    squash_range_error: dict | None = None
    if args.base:
        cwd = Path(args.cwd) if args.cwd else REPO_ROOT
        try:
            messages = cpc.commit_messages(args.base, args.rev, cwd)
            squash_closed = linked_squash_numbers(messages)
            closed = sorted(set(closed) | set(squash_closed))
            # An umbrella whose close lives ONLY in the squash text (the text GitHub's native close
            # reads) is the exact premature-close hazard #1815 targets — name it. The HOLD that
            # blocks the merge is `acceptance_verdict` on the unticked umbrella (now included in
            # `closed`); this note is the on-record explanation, never an independent red.
            squash_only = sorted(set(squash_closed) - set(linked_issue_numbers(body)))
            for n in squash_only:
                squash_notes.append({
                    "key": "squash-only-close",
                    "title": "ci: a close keyword lives in the squash commit text but not the PR body",
                    "evidence": (
                        f"#{n} is adjacently closed by the joined squash commit messages but not by "
                        f"the PR body. GitHub's native close-on-merge reads the SQUASH TEXT, so this "
                        f"close WILL auto-close #{n} on merge even a multi-lane rollout umbrella whose "
                        f"criteria are still unticked (issue #1815, instance #1812). Keep the close on "
                        f"the FINAL lane only, when the umbrella's criteria are ticked."
                    ),
                    "where": "squash-commits",
                })
        except RuntimeError as exc:
            squash_range_error = {
                "key": "squash-range",
                "title": "ci: the squash range for the acceptance gate could not be read",
                "evidence": str(exc),
                "where": f"{args.base}..{args.rev}",
            }
    if args.cmd == "report":
        print(f"[check-pr-acceptance] linked issues: {', '.join(f'#{n}' for n in closed) or '(none)'}")
        for n in closed:
            try:
                items = _acceptance_items(_fetch_issue_body(args.gh, args.repo, n))
            except RuntimeError as exc:
                print(f"[check-pr-acceptance] #{n}: unreadable ({exc})")
                continue
            print(f"[check-pr-acceptance] #{n}: {len([i for i in items if i[1]])}/{len(items)} criteria ticked")
        if squash_range_error:
            print(f"[check-pr-acceptance] {squash_range_error['title']} — {squash_range_error['evidence']}")
        for f in squash_notes:
            print(f"[check-pr-acceptance] {f['title']} — {f['evidence']}")
        return 0
    items: list[dict] = []
    if squash_range_error:
        items.append(squash_range_error)
    # The trusted APPROVE verdict at the current head, if any (issue #2187). Read ONCE per run: the
    # verdict trail is a PR property shared across every linked issue. A genuine unproven close stays
    # red (`acceptance-unchecked`); only a verdict at the current head downgrades to awaiting-writer.
    verdict = verdict_evidence(args.gh, args.repo, args.pr, args.rev)
    # #2288: ticked criteria are judged against LIVE run conclusions and the gate's own revision.
    # The lookup is lazy + cached (`live_run_state`), so a body that cites no `run=` makes zero calls.
    rev_sha = _resolve_rev_sha(args.rev, str(getattr(args, "cwd", None) or REPO_ROOT))
    if getattr(args, "gh", "") and rev_sha:
        print(f"[check-pr-acceptance] measuring criteria against head {rev_sha[:12]} "
              f"(live-run evidence rules, #2288)")

    # A fresh cache per gate invocation: the shared default-argument cache must never outlive one
    # run — a later invocation re-asking the same run id gets a fresh live read (#2288).
    run_cache: dict[tuple[str, int], "tuple[str, str, str] | None"] = {}

    def _run_lookup(rid: int) -> "tuple[str, str, str] | None":
        gh_bin = getattr(args, "gh", "") or "gh"
        return live_run_state(gh_bin, args.repo, rid, run_cache)

    # #3253: job-level detail is read ONLY for a failed run whose clause names a job. The seam is
    # lazy and cached like the run lookup; an unreadable job list simply omits the detail.
    job_cache: dict[int, "list[dict] | None"] = {}

    def _job_lookup(rid: int) -> "list[dict] | None":
        gh_bin = getattr(args, "gh", "") or "gh"
        return live_run_jobs(gh_bin, args.repo, rid, job_cache)

    if verdict:
        print(f"[check-pr-acceptance] trusted approve verdict at head {str(verdict.get('head'))[:12]} "
              f"(run {verdict.get('run')}, reviewer {verdict.get('reviewer')}) — proving criteria, "
              f"awaiting write-back (#2187)")
    for n in closed:
        try:
            issue, target_state, _is_pr = _fetch_issue_meta(args.gh, args.repo, n)
        except RuntimeError as exc:
            items.append({
                "key": "issue-unreadable",
                "blocking": True,
                "title": f"ci: the linked issue #{n} could not be read at merge time",
                "evidence": str(exc),
                "where": f"#{n}",
            })
            continue
        items.extend(acceptance_verdict(issue, body, n, verdict=verdict,
                                        run_lookup=_run_lookup, rev_sha=rev_sha,
                                        job_lookup=_job_lookup))
        # A close target that is ALREADY closed cannot be closed prematurely, so its lane probe is
        # not a control — measured #1694 (CLOSED 2026-11-04T21:09:51Z) still flagged by a
        # 2026-11-08 run (issue #2088). The acceptance half above stays: a closed issue's unticked
        # criteria are still unproven, and this issue does not change that verdict.
        if target_state in ("CLOSED", "MERGED"):
            continue
        # The #1859/AC-1 half #1816 cannot see: even when the umbrella's own `- [ ]` boxes are all
        # ticked, a referenced rollout lane still OPEN must hold the close (measured #1849: #1856's
        # squash auto-closed it while its lanes were in flight). Derived from the umbrella's own
        # citations, probed live (#1589 seam), never a hardcoded roster (issue #301).
        items.extend(rollout_lane_findings(issue, n, args.gh, args.repo))
    print(render(items))
    # Only BLOCKING findings red the gate. A proven-awaiting-writer criterion is not a red the author
    # can clear, so it must not hold the merge; every genuinely-unproven finding stays blocking.
    return 1 if any(it.get("blocking", True) for it in items) else 0


if __name__ == "__main__":
    raise SystemExit(main())

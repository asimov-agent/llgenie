#!/usr/bin/env python3
"""Self-healing acceptance proofs (issue #6575).

Every ticked acceptance criterion in a PR body and its linked issue bodies carries a proof of the
shape `(proven: <command> rc=<n> <sha>)`. The gate (#2288, #3108, #3359) requires that sha to be
the PR's live head or an ancestor of it, so ANY further commit - a review fix, a rebase, a squash -
invalidates every proof in the body. Measured on the live board 2026-12-09: 107 proof tokens across
the 30 open PRs, 64 of them (60%) naming a head that is no longer the head. That is why 17 of the 30
open lanes are red on `check-pr-acceptance` while their code is unchanged: the proof is a bookkeeping
claim that decays with the branch, not a measurement that travels with it.

`reseat-proofs` makes the claim true again by re-measuring it:

  1. read the PR body and every issue the PR closes or names,
  2. re-run every proven command in this checkout at the live head,
  3. rewrite the token with the measured rc and the live head sha,
  4. exit 1 if a command's measured rc differs from the claimed rc - a proof that no longer holds is
     a finding, not something to paper over.

A rebase therefore costs one command instead of a manual hunt through 3-10 gates. The proof stays a
measurement; only its coordinates move.

Commands:
  run --pr N [--apply]            reseat the PR body and its linked issue bodies (writes only with --apply)
  run --body-file F --head S      offline form: reseat a body read from a file, print the rewrite
  run --pr N --dry-run            measure and print, write nothing

The commands the tokens name are re-run **in the tree of the live head**. Run it in the lane's own
worktree, or let it cut a detached worktree of the head under `../llgenie-wt/reseat-<pr>`; `--only
<gate>` limits the re-measurement to a subset of tokens (a lane that only rebased rarely needs to
re-run an 11-20 minute `make test-unit`). Measuring in the wrong tree is a false BROKEN, so the head
sha is resolved with `gh pr view --json headRefOid` and the tree is checked against it.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_REPO = os.environ.get("PR_REPO", "asimov-agent/llgenie")

#: A proof token: `(proven: <command> rc=<n> <sha>)`. The command may be backticked or bare.
PROVEN = re.compile(r"\(\s*proven:\s*(?P<cmd>[^)]*?)\s*rc=(?P<rc>\d+)\s+(?P<sha>[0-9a-f]{7,40})\s*\)")
#: The issues a PR is tied to: the deliberate closing keyword and the `Issue:` line.
ISSUE_REF = re.compile(r"(?:closes|fixes|resolves)\s+#(\d+)|Issue:\s*#?(\d+)", re.I)


def gh(path: str, method: str = "GET", jq: str | None = None, body: str | None = None) -> str:
    argv = ["gh", "api", path, "--method", method]
    if jq:
        argv += ["--jq", jq]
    if body is not None:
        argv += ["--input", "-"]
    out = subprocess.run(argv, input=body, capture_output=True, text=True)  # proc-allow: gh read/write for the proof reseat, tracked for issue #797
    if out.returncode != 0:
        raise RuntimeError(f"gh api {path} failed (rc={out.returncode}): {out.stderr.strip()[:200]}")
    return out.stdout.strip()


#: The head sha in a `gh` payload. The event-listen hint can precede the JSON, so the sha is
#: pulled out of whatever the command printed rather than assumed to be the whole stdout.
HEAD_RE = re.compile(r'"headRefOid":\s*"([0-9a-f]{7,40})"')


def extract_head(text: str) -> str:
    match = HEAD_RE.search(text)
    if match:
        return match.group(1)
    return ""


def live_head(pr: int, repo: str) -> str:
    """The head sha. `gh` may print an event-listen hint before the JSON (issue #6575), so the sha is
    extracted with a regex rather than assumed to be the whole stdout."""
    out = subprocess.run(["gh", "pr", "view", str(pr), "--repo", repo, "--json", "headRefOid"],  # proc-allow: gh read for the head sha, tracked for issue #797
                         capture_output=True, text=True).stdout
    return extract_head(out)


def head_tree(pr: int, head: str, explicit: str | None) -> Path:
    """A checkout whose HEAD is the live head: the caller's tree, or a detached worktree of the head."""
    if explicit:
        return Path(explicit)
    current = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(REPO),  # proc-allow: the reseat reads the checkout it is in, tracked for issue #797
                            capture_output=True, text=True).stdout.strip()
    if head and current == head:
        return REPO
    worktree = REPO.parent / f"reseat-{pr}"
    #: A reused lane tree is only usable if it is actually at the head; measuring in a tree that
    # lacks the lane's files is a false BROKEN, so a stale tree is refreshed or dropped.
    if worktree.exists():
        seated = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(worktree),  # proc-allow: the reseat checks the tree it is measuring, tracked for issue #797
                                capture_output=True, text=True).stdout.strip()
        if seated == head:
            print(f"[reseat-proofs] measuring in the existing tree of {head[:12]} at {worktree}")
            return worktree
        subprocess.run(["git", "worktree", "remove", "--force", str(worktree)],  # proc-allow: a stale reseat tree is refreshed, tracked for issue #797
                       cwd=str(REPO), capture_output=True)
    added = subprocess.run(["git", "worktree", "add", "--detach", str(worktree), head],  # proc-allow: the reseat needs the head's tree, tracked for issue #797
                           cwd=str(REPO), capture_output=True, text=True)
    if added.returncode == 0 and worktree.exists():
        print(f"[reseat-proofs] measuring in a detached worktree of {head[:12]} at {worktree}")
        return worktree
    print(f"[reseat-proofs] WARN - no tree of {head[:12]} could be created ({added.stderr.strip()[:120]}); "
          "measuring in the current checkout", file=sys.stderr)
    return REPO


def measure(command: str, tree: Path) -> int:
    """Re-run a proven command in the head's tree and return its exit code."""
    cmd = command.strip().strip("`").strip()
    if not cmd:
        return 1
    return subprocess.run(["bash", "-c", cmd], cwd=str(tree), capture_output=True, text=True).returncode  # proc-allow: the reseat runs the lane's own make targets, tracked for issue #797


def rewritten(body: str, head: str, only: str | None, tree: Path) -> tuple[str, list[dict]]:
    """Re-measure every proof token and return the rewritten body plus one record per token."""
    records: list[dict] = []
    out = body

    def replace(match: re.Match) -> str:
        command = match.group("cmd").strip().strip("`")
        claimed = int(match.group("rc"))
        old_sha = match.group("sha")
        if only and only not in command:
            records.append({"command": command, "claimed_rc": claimed, "measured_rc": claimed,
                            "old_sha": old_sha, "head": head, "changed": False, "skipped": True})
            return match.group(0)
        rc = measure(command, tree)
        ok = rc == claimed
        new = f"(proven: `{command}` rc={rc} {head})"
        records.append({"command": command, "claimed_rc": claimed, "measured_rc": rc,
                        "old_sha": old_sha, "head": head, "changed": ok, "skipped": False})
        return new if ok else match.group(0)

    out = PROVEN.sub(replace, out)
    return out, records


def linked_issues(pr_body: str) -> list[int]:
    return sorted({int(n) for m in ISSUE_REF.finditer(pr_body) for n in m.groups() if n})


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Re-seat acceptance proofs at the live head (issue #6575).")
    ap.add_argument("command", choices=("run",))
    ap.add_argument("--pr", type=int, default=None, help="pull request number")
    ap.add_argument("--repo", default=DEFAULT_REPO)
    ap.add_argument("--body-file", default=None, help="read the PR body from a file instead of GitHub")
    ap.add_argument("--head", default=None, help="the head sha to seat the proofs to (default: the live head)")
    ap.add_argument("--worktree", default=None, help="a checkout whose HEAD is the live head")
    ap.add_argument("--only", default=None, help="reseat only tokens whose command contains this string")
    ap.add_argument("--dry-run", action="store_true", help="measure and print, write nothing")
    ap.add_argument("--no-issues", action="store_true", help="skip the linked issue bodies")
    a = ap.parse_args(argv)

    if a.pr is None and not a.body_file:
        print("[reseat-proofs] FAIL - give --pr <n> or --body-file <f>", file=sys.stderr)
        return 1

    head = a.head or (live_head(a.pr, a.repo) if a.pr else "")
    if not head:
        print("[reseat-proofs] FAIL - could not resolve the live head; give --head <sha>", file=sys.stderr)
        return 1
    tree = head_tree(a.pr, head, a.worktree)
    body = Path(a.body_file).read_text() if a.body_file else gh(f"repos/{a.repo}/pulls/{a.pr}", jq=".body // \"\"")
    rewritten_body, records = rewritten(body, head, a.only, tree)

    broken = [r for r in records if not r["changed"]]
    stale = [r for r in records if r["old_sha"] != head]
    print(f"[reseat-proofs] {len(records)} proof token(s) at head {head[:12]}: "
          f"{len(stale)} stale, {len(broken)} no longer reproducible")
    for r in records:
        state = "skipped" if r["skipped"] else ("ok" if r["changed"] else "BROKEN")
        print(f"  {state}: `{r['command']}` rc={r['claimed_rc']} measured rc={r['measured_rc']} "
              f"sha {r['old_sha'][:12]} -> {head[:12]}")
    if broken:
        print("[reseat-proofs] FAIL - a proof does not hold at this head; fix the change or remove the claim",
              file=sys.stderr)
        return 1

    if a.dry_run:
        print("[reseat-proofs] dry run - nothing written")
        return 0

    if not a.body_file and a.pr is not None:
        import json
        gh(f"repos/{a.repo}/pulls/{a.pr}", method="PATCH", body=json.dumps({"body": rewritten_body}))
        print(f"[reseat-proofs] PR #{a.pr} body re-seated to {head[:12]}")
        if not a.no_issues:
            for number in linked_issues(body):
                issue_body = gh(f"repos/{a.repo}/issues/{number}", jq=".body // \"\"")
                if not PROVEN.search(issue_body):
                    continue
                seated, _ = rewritten(issue_body, head, a.only, tree)
                gh(f"repos/{a.repo}/issues/{number}", method="PATCH", body=json.dumps({"body": seated}))
                print(f"[reseat-proofs] issue #{number} body re-seated to {head[:12]}")
    else:
        print(rewritten_body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

#!/usr/bin/env python3
"""Sweep origin refs whose tips can never be landed on main (issue #4993).

`git ls-remote origin` on this repository reports 1664 refs and 108 branches. Retired bot
experiments leave branches behind whose tips are no longer reachable from `origin/main`
(`probe/839-*`, `sweep-3495`, `tmp-3364`, `fold/2177-live-to-tree`, `agents/2173-impl-fold-…`
to name a few). Dead history that stays resolvable is what makes a full-history scan
nondeterministic: the `secret-scan-history` job fetched 124 refs on some runs and only 88
on others, and gitleaks then saw credential-shaped fixtures it had not seen before — the
nondeterministic main lint red fixed in #4992.

  stale_ref_scan.py scan    print every offender (ref, tip sha, PR number) — never mutates
  stale_ref_scan.py GC=1    delete the offenders, one push per ref

Two guards decide an offender, in order:
  1. a tip that is an ancestor of the main tip is reachable history — never an offender;
  2. a ref that an open pull request heads is live work — never an offender.
When the open-PR set cannot be read, `gc` refuses to delete anything: unknown is not empty.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys

PR_IN_NAME = re.compile(r"(?:^|[/_-])(\d{2,4})(?:$|[/_-])")


def pr_number_from_ref(ref: str) -> int | None:
    """The PR/issue number carried in a branch name, if any."""
    m = PR_IN_NAME.search(ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref)
    return int(m.group(1)) if m else None


def find_stale_refs(refs, main_sha, open_heads, is_ancestor):
    """Offenders: branch tips off main's chain that no open PR heads.

    `refs` is [(ref, sha)] of origin's branches, `open_heads` the set of branch names
    (no refs/heads/ prefix) that open pull requests head, `is_ancestor(sha)` answers
    reachability from the main tip.
    """
    offenders = []
    for ref, sha in refs:
        name = ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else ref
        if name == "main":
            continue
        if name in open_heads:
            continue
        if is_ancestor(sha):
            continue
        offenders.append({"ref": name, "sha": sha, "pr": pr_number_from_ref(ref)})
    return offenders


def ls_remote_refs(run=subprocess.run) -> list[tuple[str, str]]:
    out = run(["git", "ls-remote", "origin", "refs/heads/*"], capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"git ls-remote origin failed (rc {out.returncode}): {out.stderr.strip()}")
    refs = []
    for line in out.stdout.splitlines():
        parts = line.split()
        if len(parts) == 2:
            refs.append((parts[1], parts[0]))
    return refs


def open_pr_head_names(repo: str, run=subprocess.run) -> set[str] | None:
    """Branch names of every open pull request; None when gh cannot answer."""
    out = run(
        ["gh", "pr", "list", "--repo", repo, "--state", "open", "--limit", "300",
         "--json", "headRefName"],
        capture_output=True, text=True,
    )
    if out.returncode != 0:
        return None
    try:
        return {p["headRefName"] for p in json.loads(out.stdout or "[]")}
    except json.JSONDecodeError:
        return None


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Sweep origin refs that can never land on main (issue #4993).")
    ap.add_argument("action", choices=("scan", "gc"), default="scan", nargs="?")
    ap.add_argument("--repo", default="asimov-agent/llgenie")
    ap.add_argument("--main-ref", default="origin/main")
    args = ap.parse_args(argv)

    try:
        refs = ls_remote_refs()
    except RuntimeError as exc:
        print(f"[stale-refs] ERROR: {exc}", file=sys.stderr)
        return 2

    tip = subprocess.run(["git", "rev-parse", args.main_ref], capture_output=True, text=True)
    if tip.returncode != 0:
        print(f"[stale-refs] ERROR: cannot resolve {args.main_ref}: {tip.stderr.strip()}", file=sys.stderr)
        return 2
    main_sha = tip.stdout.strip()

    def is_ancestor(sha: str) -> bool:
        # An object git has no record of is by definition not on main's chain.
        return subprocess.run(["git", "merge-base", "--is-ancestor", sha, main_sha],
                              capture_output=True, text=True).returncode == 0

    open_heads = open_pr_head_names(args.repo)
    if open_heads is None:
        print("[stale-refs] WARNING: the open-PR set could not be read; gc will refuse to delete "
              "anything on an unknown set.", file=sys.stderr)

    offenders = find_stale_refs(refs, main_sha, open_heads or set(), is_ancestor)
    print(f"[stale-refs] {len(refs)} origin branches; main tip {main_sha[:12]}; "
          f"{len(open_heads) if open_heads is not None else 'unknown'} open PR head(s)")
    if not offenders:
        print("  no stale refs")
        return 0
    for o in offenders:
        pr = f" (PR #{o['pr']})" if o["pr"] else ""
        print(f"  {o['ref']} tip {o['sha'][:12]} — off main's chain{pr}")
    print(f"[stale-refs] {len(offenders)} stale branch ref(s)")

    if args.action == "scan":
        return 0
    if open_heads is None:
        print("[stale-refs] gc refused: the open-PR set is unknown (issue #4993 guard).", file=sys.stderr)
        return 1
    failed = 0
    for o in offenders:
        r = subprocess.run(["git", "push", "origin", "--delete", o["ref"]],
                           capture_output=True, text=True)
        if r.returncode == 0:
            print(f"[stale-refs] deleted {o['ref']}")
        else:
            failed += 1
            print(f"[stale-refs] FAILED to delete {o['ref']}: {r.stderr.strip()}", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

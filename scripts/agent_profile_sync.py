#!/usr/bin/env python3
"""Make a host agent's profile the repository's copy of itself (issue #791).

The two host agents keep their behaviour in `~/.hermes/profiles/<profile>/` (`SOUL.md` plus
`skills/`), outside version control. That behaviour lives in this tree now —
`agents/<profile>/…` — so this script is the one seam between the two: it copies the tree INTO the
profile's Hermes home, and `--check` reads every file back and names the first one that differs.

The shape is the write-then-verify one `scripts/hermes_skills_register.py` already uses for
`skills.external_dirs`: a copy that is not read back cannot be trusted, and a profile that silently
kept an older `SOUL.md` is exactly the drift the issue exists to end.

What it never does: it writes only the files the tree carries, so the profile's own skills, memory,
`state.db`, sessions and `.env` are untouched — and there is no delete path at all, because a sync
that removed a skill from a live profile would be a behaviour change nobody reviewed.

The sync is ONE-WAY: the tree is the source, the live profile is a copy, and a live-only edit is a
*finding* in `check_agent_profiles.py` (which profile, by how many bytes, and the remedy), never
silent drift that the tree re-takes (issue #968).

Destination: `--dest`, else `$HERMES_PROFILE_HOME` (the PROFILE's home, not a profiles/ directory),
else `~/.hermes/profiles/<profile>/`.

Exit codes: 0 ok, 1 a file differs after the write or under `--check`, 2 unknown profile / missing
tree / unreadable destination — never a silent pass.
"""

from __future__ import annotations

import argparse
import filecmp
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_agent_profiles import (  # noqa: E402
    AGENTS_DIR, MANIFEST, _stamp, profiles_from_manifest, source_time,
)
from agents_budget import load_baseline, measure, measured_of  # noqa: E402  the ratchet rows the sync guard must respect (issue #6357)

REPO_ROOT = Path(__file__).resolve().parents[1]


#: Paths under `agents/<profile>/` that are never sync candidates even when the tree is not a git
#: checkout — a build artifact the profile cannot carry, mirrored from Git's own ignore rule for it.
_IGNORED_DIRS = {"__pycache__"}


def _git_tracked(agents: Path, name: str) -> list[Path] | None:
    """Every file Git tracks under `agents/<name>/`, or None when the tree has no git metadata.

    Returns None (caller falls back to the directory walk) rather than an empty list, so `--root`
    fixture trees that are not a git checkout keep working through the plain walk.
    """
    base = agents / name
    # The profile subtree itself is the query surface; `git ls-files` needs a prefix under the repo
    # root, so resolve the profile dir relative to the git work tree top.
    try:
        top = subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
            ["git", "-C", str(base), "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=False,
        )
        if top.returncode != 0 or not top.stdout.strip():
            return None
        root = Path(top.stdout.strip())
        rel = base.resolve().relative_to(root.resolve())
        ls = subprocess.run(  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
            ["git", "-C", str(root), "ls-files", "-z", "--", f"{rel}/"],
            capture_output=True, check=False,
        )
        if ls.returncode != 0:
            return None
        raw = ls.stdout.decode("utf-8", "surrogateescape").split("\0")
        files = sorted(root / r for r in raw if r)
        if not files:
            return None
        return files
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def profile_files(agents: Path, name: str) -> list[Path]:
    """Every file the tree carries for *name*, in a stable order.

    The set mirrors Git's tracked-file view: when `agents/<name>` is inside a git work tree, the
    candidates are exactly the files `git ls-files` reports for the subtree — an untracked,
    git-ignored artifact (`__pycache__/*.pyc`, a scratch note, a wasm) is never a sync candidate
    (issue #1149). When the tree is not a git checkout (a `--root` fixture), the walk skips the
    same ignored directories so a build artifact cannot slip through there either.
    """
    base = agents / name
    tracked = _git_tracked(agents, name)
    if tracked is not None:
        return tracked
    return sorted(p for p in base.rglob("*")
                  if p.is_file() and not any(part in _IGNORED_DIRS for part in p.parts))


def _read_text(path: Path, rel: str) -> tuple[str, str | None]:
    """UTF-8 text or (rel, error) for an undecodable file — never a crash (issue #1149).

    Returns (text, None) on success and ("", rel) when the file is not UTF-8-decodable, so every
    caller can turn it into a named refusal instead of leaking a `UnicodeDecodeError` traceback.
    """
    try:
        return path.read_text(), None
    except UnicodeDecodeError:
        return "", rel


def destination(profile: str, explicit: str | None) -> tuple[Path, str]:
    """The profile's Hermes home, and the knob that chose it (printed, so a run says which it used)."""
    if explicit:
        return Path(explicit).expanduser(), "--dest"
    env = os.environ.get("HERMES_PROFILE_HOME")
    if env:
        return Path(env).expanduser(), "$HERMES_PROFILE_HOME"
    return Path.home() / ".hermes" / "profiles" / profile, "default (~/.hermes/profiles/<profile>)"


def _rel(path: Path, root: Path) -> str:
    return str(path.relative_to(root))


def _non_utf8_refusal(agents: Path, name: str, files: list[Path]) -> str | None:
    """The relative path of the first candidate that is not UTF-8-decodable, else None (issue #1149).

    A profile is a folder of instructions; a committed member of it must be readable as UTF-8. A file
    that is not is a defect worth naming (and refusing to sync/compare), not a `UnicodeDecodeError`
    traceback that names neither the file nor the cause.
    """
    base = agents / name
    for path in files:
        rel = _rel(path, base)
        if not path.read_text(errors="ignore") and path.read_bytes():
            return rel
        if _read_text(path, rel)[1] is not None:
            return rel
    return None


def check(agents: Path, name: str, dest: Path) -> int:
    """Compare every file the tree carries against the profile; name the first that differs."""
    files = profile_files(agents, name)
    if not files:
        print(f"[agent-profile] FAIL: {agents.name}/{name} carries no file, so there is nothing to "
              f"sync for {name}", file=sys.stderr)
        return 2
    bad = _non_utf8_refusal(agents, name, files)
    if bad:
        print(f"[agent-profile] REFUSED {agents.name}/{name}/{bad}: the profile file is not pure "
              f"UTF-8 text (binary). A sync/check cannot read it — fix the tree, then re-run.",
              file=sys.stderr)
        return 5
    differing: list[str] = []
    truncated: list[tuple[str, int, int]] = []
    compressed: list[tuple[str, int, int]] = []
    ratchet_root = agents.resolve().parent
    for path in files:
        rel = _rel(path, agents / name)
        target = dest / rel
        if not target.is_file():
            differing.append(f"{rel} (missing in the profile)")
        elif not filecmp.cmp(path, target, shallow=False):
            tree_size, live_size = path.stat().st_size, target.stat().st_size
            differing.append(f"{rel} (differs: tree {tree_size} b, profile {live_size} b)")
            if live_size > tree_size:
                # A tree on its recorded ratchet row is a compression the budget gate blessed;
                # anything else that is smaller than live is the truncation the guard exists for (#6357).
                (compressed if ratchet_authorised(ratchet_root, str(path.relative_to(ratchet_root)))
                 else truncated).append((rel, tree_size, live_size))
    if differing:
        for line in differing:
            rel = line.split(" (")[0]
            print(f"[agent-profile] DIFFERS {agents.name}/{name}/{rel}: {line}", file=sys.stderr)
        # A differing file whose LIVE copy is longer is the dangerous direction: syncing it would delete
        # live behaviour, so `--check` must say that rather than the neutral "differs" (issue #791).
        for rel, tree_size, live_size in compressed:
            print(f"[agent-profile] COMPRESSED {agents.name}/{name}/{rel}: the tree copy is {tree_size} b "
                  f"and the profile's is {live_size} b; the tree sits on the row "
                  f"check-agents-budget recorded, so the sync is a reviewed shortening, not a truncation "
                  f"(issue #6357).", file=sys.stderr)
        for rel, tree_size, live_size in truncated:
            print(f"[agent-profile] TRUNCATED? {agents.name}/{name}/{rel}: the tree copy is {tree_size} b "
                  f"and the profile's is {live_size} b — syncing would REPLACE {live_size - tree_size} b of "
                  f"live behaviour. Sync is one-way (tree → live), so fix the TREE: a live-only edit "
                  f"is a finding in check_agent_profiles.py — commit it via an issue+PR under "
                  f"agents/{name}/, then re-sync.", file=sys.stderr)
        print(f"[agent-profile] {len(differing)} of {len(files)} file(s) differ from {dest} — "
              f"first: {differing[0].split(' (')[0]}. "
              + (f"{len(truncated)} of them would SHRINK the live profile, so the tree copy is the "
                 "truncated one: do not sync it until it is re-copied. "
                 if truncated else "")
              + f"Run `make sync-agent-profile PROFILE={name}` "
              "to make the profile the repository's copy", file=sys.stderr)
        return 1
    print(f"[agent-profile] OK: {len(files)} file(s) of {agents.name}/{name} match {dest} "
          f"byte for byte")
    return 0


def truncation_report(agents: Path, name: str, dest: Path) -> dict | None:
    """A quiet, read-only truncation measurement for gates and preflights (issue #2097).

    Returns None when the profile's live home does not exist — there is nothing to measure there
    (a CI checkout). Otherwise: {files, differ, shrink, first, tree_bytes, live_bytes, reason},
    using the SAME criterion `check()` calls truncation — a file that differs AND whose live copy
    is larger than the tree copy. `reason` is the compact measured line (counts and the first
    truncating file's tree-vs-live bytes) that `check_pr_hygiene`'s `SYNC-BLOCKED:` line and
    `bot_preflight`'s emitted line carry, so the refusal, the gate and the preflight all read one
    implementation (issue #2097). Never writes, never raises on an undecodable file.
    """
    if not dest.is_dir():
        return None
    files = profile_files(agents, name)
    root = agents.resolve().parent
    differ = shrink = compressed = 0
    first: str | None = None
    tree_bytes = live_bytes = 0
    for path in files:
        rel = _rel(path, agents / name)
        target = dest / rel
        if not target.is_file():
            differ += 1
            first = first or rel
            continue
        try:
            same = filecmp.cmp(path, target, shallow=False)
        except OSError:
            same = path.stat().st_size == target.stat().st_size
        if not same:
            differ += 1
            t, l = path.stat().st_size, target.stat().st_size
            if l > t:
                # The ratchet's own record decides: a tree on its recorded row is a reviewed
                # compression, not a shrink the sync guard refuses (issue #6357).
                if ratchet_authorised(root, str(path.relative_to(root))):
                    compressed += 1
                else:
                    shrink += 1
                    if first is None or (tree_bytes == 0 and live_bytes == 0):
                        first, tree_bytes, live_bytes = rel, t, l
    reason = f"{differ}/{len(files)} file(s) differ, {shrink} would SHRINK the live profile"
    if compressed:
        reason += f", {compressed} compressed to its recorded ratchet row"
    if shrink and first:
        reason += f", first {first} tree {tree_bytes} b vs live {live_bytes} b"
    return {"files": len(files), "differ": differ, "shrink": shrink, "compressed": compressed,
            "first": first, "tree_bytes": tree_bytes, "live_bytes": live_bytes, "reason": reason}


#: A synced file smaller than this fraction of the live one is treated as a truncated seed, not an edit.
#: The defect this exists for: a seed taken from an issue's excerpt stopped at an inner code fence, so
#: `sync` would have replaced a 7,509-byte rulebook with 5,149 bytes of it, with every gate green.
SHRINK_FLOOR = 0.75


def _ratchet_rows(root: Path) -> dict[str, int]:
    """The recorded ratchet rows for the instruction corpus, keyed by tree-relative path (issue #6357).

    One implementation with `make check-agents-budget`: the same
    `data/agents-budget-baseline.json` the ratchet reads is what tells the sync guard which
    compressions a lane already landed.
    """
    return load_baseline(root)


def ratchet_authorised(root: Path, rel: str) -> bool:
    """True when the tree copy sits exactly on the row the ratchet recorded for it.

    A `SOUL.md` compressed to its grandfathered line count is a shortening `check-agents-budget`
    blesses; the sync guard must not call the same file a truncated seed (issue #6357). Two
    conditions make the authorisation real rather than assumed: the file has a row, and the tree
    measures exactly that row. A file with no row, or one below its row, is still a refusal — the
    lane that shrank it has not re-recorded the floor, so the guard has no evidence the cut was
    reviewed.
    """
    row = _ratchet_rows(root).get(rel)
    if row is None:
        return False
    return any(item["file"] == rel and measured_of(item) == row for item in measure(root))


def _rule_lines(text: str) -> list[str]:
    """The non-blank lines, which is what a rulebook is made of — prose indentation is not the content."""
    return [ln.strip() for ln in text.splitlines() if ln.strip()]


def _shrink_rows(agents: Path, name: str, dest: Path) -> list[tuple[str, int, int, int, bool]]:
    """Every file this sync would shrink, each tagged with whether the ratchet authorised it.

    Rows are `(relative path, tree bytes, live bytes, lines the live one loses, authorised)`, where
    `authorised` is the ratchet's answer: the file has a row in
    `data/agents-budget-baseline.json` and the tree measures exactly that row (issue #6357).
    """
    root = agents.resolve().parent
    out: list[tuple[str, int, int, int, bool]] = []
    for path in profile_files(agents, name):
        rel = _rel(path, agents / name)
        target = dest / rel
        if not target.exists():
            continue
        tree_text = _read_text(path, rel)[0]
        live_text = _read_text(target, rel)[0]
        tree, live = path.stat().st_size, target.stat().st_size
        tree_lines, live_lines = _rule_lines(tree_text), _rule_lines(live_text)
        subset = (tree_lines != live_lines and set(tree_lines) <= set(live_lines))
        lost = len([ln for ln in live_lines if ln not in set(tree_lines)])
        # Two signals, and BOTH now require a lost line, because that is the only harm: a tree that is
        # smaller only because the live file REPEATS a block loses nothing (measured: 16,694 b against
        # 10,824 b, "would delete 0 line(s)"), and a deliberate rewrite keeps being allowed as long as it
        # is neither a prefix of live nor far below the size floor.
        if lost and (subset or (live and tree < live * SHRINK_FLOOR)):
            out.append((rel, tree, live, lost, ratchet_authorised(root, str(path.relative_to(root)))))
    return out


def authorised_shrinks(agents: Path, name: str, dest: Path) -> list[tuple[str, int, int, int]]:
    """The shrinks the ratchet recorded (issue #6357) — synced, with a printed note, never refused."""
    return [(rel, tree, live, lost) for rel, tree, live, lost, ok in _shrink_rows(agents, name, dest) if ok]


def shrinks(agents: Path, name: str, dest: Path) -> list[tuple[str, int, int, int]]:
    """Every file this sync would shrink: (relative path, tree bytes, live bytes, lines the live one loses).

    Two signals, and the **content** one decides, because a size ratio alone cannot tell a truncated
    seed from a reformatted file (rule from issue #791's review): if every non-blank line the tree has
    also appears in the live file, and the live file has lines the tree does not, then the tree is a
    SUBSET — a prefix, not a rewrite — and syncing it deletes rules while reporting success.

    A shrink sitting exactly on the row `check-agents-budget` recorded is not in this list: the
    ratchet already blessed it, so refusing it here is the contradiction issue #6357 is about.
    """
    return [(rel, tree, live, lost) for rel, tree, live, lost, ok in _shrink_rows(agents, name, dest) if not ok]


def _loses_live_lines(tree_text: str, live_text: str) -> bool:
    """Would writing the tree drop a line the live file has? That, not the mtime, is the harm."""
    return bool(set(_rule_lines(live_text)) - set(_rule_lines(tree_text)))


def newer_than_source(agents: Path, name: str, dest: Path) -> list[tuple[str, float, float]]:
    """Live files edited AFTER the tree copy was committed: (relative path, source time, live mtime).

    The defect this exists for: the live profile is a MOVING reference — another lane edits it while a PR
    is under review — so `sync` into such a file is a silent merge in the wrong direction, on the write
    path, where no read-time caveat can see it. Measured tonight, a `cp` from live was one command away
    from deleting twelve lines of tree-only content that existed nowhere else (issue #924).
    """
    out: list[tuple[str, float, float]] = []
    for path in profile_files(agents, name):
        rel = _rel(path, agents / name)
        target = dest / rel
        if not target.exists():
            continue
        src, live = source_time(agents, name, path), target.stat().st_mtime
        if live <= src + 1:  # a second of slack: filesystems store whole seconds, git stores integers
            continue
        # The mtime is a proxy for "someone else wrote this"; the HARM is losing a line they wrote. Two
        # cases where the write destroys nothing and the refusal would be a false positive:
        #   - the bytes are already identical, so the sync writes nothing at all;
        #   - every live line also exists in the tree, so the write cannot drop one.
        if filecmp.cmp(path, target, shallow=False) or not _loses_live_lines(
                _read_text(path, rel)[0], _read_text(target, rel)[0]):
            continue
        out.append((rel, src, live))
    return out


def write(agents: Path, name: str, dest: Path, force: bool = False) -> int:
    """Copy each file in, then read every one back; a read-back mismatch is a failure."""
    files = profile_files(agents, name)
    if not files:
        print(f"[agent-profile] FAIL: {agents.name}/{name} carries no file, so there is nothing to "
              f"sync for {name}", file=sys.stderr)
        return 2
    try:
        dest.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"[agent-profile] FAIL: cannot create {dest}: {exc}", file=sys.stderr)
        return 2
    bad = _non_utf8_refusal(agents, name, files)
    if bad:
        print(f"[agent-profile] REFUSED {agents.name}/{name}/{bad}: the profile file is not pure "
              f"UTF-8 text (binary). A sync cannot read it — fix the tree, then re-run.",
              file=sys.stderr)
        return 5
    # A live file edited after our commit is the more dangerous case, so it is refused FIRST: the shrink
    # message would describe a content problem when the real problem is that another lane is editing.
    moving = newer_than_source(agents, name, dest)
    if moving and not force:
        for rel, src, live in moving:
            target = dest / rel
            tree_bytes, live_bytes = (agents / name / rel).stat().st_size, target.stat().st_size
            lost = [ln for ln in _rule_lines(_read_text(target, rel)[0])
                    if ln not in set(_rule_lines(_read_text(agents / name / rel, rel)[0]))]
            # Order the message by what was actually checked: first the mtime fact, then — only when the
            # content differs — the line count. The tree has no ownership information, so never say whose
            # work it is; "another lane's work" was a guess the harness had no right to make.
            print(f"[agent-profile] REFUSED {agents.name}/{name}/{rel}: the live file was edited AFTER "
                  f"the tree copy was committed — live {_stamp(live)}, source commit {_stamp(src)} — so a "
                  f"sync would overwrite {live_bytes:,} b with {tree_bytes:,} b"
                  + (f", and the content differs: {len(lost)} live line(s) the tree lacks" if lost else "")
                  + ". Read the live file and merge deliberately, or pass --force to mean it.",
                  file=sys.stderr)
        return 4
    shrinking = shrinks(agents, name, dest)
    blessed = authorised_shrinks(agents, name, dest)
    if shrinking and not force:
        for rel, tree, live, lost in shrinking:
            how = ("is SMALLER and its lines are a subset of the live file's"
                   if tree < live else "keeps every line it has inside the live file's, but drops live ones")
            print(f"[agent-profile] REFUSED {agents.name}/{name}/{rel}: the tree file {how} — "
                  f"{tree} b against {live} b — so a sync would delete {lost} line(s) of rulebook. "
                  f"That is a truncated seed, not an edit; fix the seed, or pass --force to mean it.",
                  file=sys.stderr)
        return 3
    if blessed and not force:
        for rel, tree, live, lost in blessed:
            print(f"[agent-profile] COMPRESSED {agents.name}/{name}/{rel}: the tree copy is {tree} b "
                  f"against the profile's {live} b, and it sits exactly on the row "
                  f"check-agents-budget recorded for it — a reviewed shortening, so the sync proceeds "
                  f"(issue #6357).")
    written: list[str] = []
    # Captured BEFORE the copy: after it every file exists and matches, so asking then answers "no change"
    # for every run — an instrument reporting a property it did not check.
    existed = {rel for rel in (_rel(p, agents / name) for p in files) if (dest / rel).exists()}
    differed = {rel for rel in existed
                if not filecmp.cmp(agents / name / rel, dest / rel, shallow=False)}
    for path in files:
        rel = _rel(path, agents / name)
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        written.append(rel)
    mismatched = [rel for rel in written
                  if not filecmp.cmp(agents / name / rel, dest / rel, shallow=False)]
    if mismatched:
        print(f"[agent-profile] FAIL: wrote {len(written)} file(s) into {dest} but "
              f"{len(mismatched)} did not read back identical — first: {mismatched[0]}",
              file=sys.stderr)
        return 1
    print(f"[agent-profile] {agents.name}/{name} -> {dest} ({len(written)} file(s))")
    # Never say "identical" for a file whose content changed: that claim is about what was WRITTEN, not
    # about what was THERE, and the difference is what shipped a 2,360-byte deletion (issue #791 review).
    # A --force run is the ONE case where a file legitimately shrinks, which is exactly when the log
    # must say so: "verified … identical" over a 2,360-byte deletion is the defect this guard exists for,
    # and it survives --force unless the message names the shrink and both sizes.
    shrunk_note = ""
    if shrinking:
        rel, tree, live, lost = shrinking[0]
        shrunk_note = (f", {len(shrinking)} shrank by --force ({live:,} b → {tree:,} b"
                       + (f", {lost} line(s) removed" if lost else "") + ")")
    moving_note = ""
    if moving:
        rel, src, live = moving[0]
        moving_note = (f", {len(moving)} overwrote a live file NEWER than the source commit by --force "
                       f"(live {_stamp(live)} vs source {_stamp(src)})")
    print(f"[agent-profile] verified: {len(written)} copied and read back as written"
          + (f", {len(existed)} replaced an existing file" if existed else "")
          + (f", {len(differed)} of them had different content" if differed else "")
          + shrunk_note + moving_note)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("--profile", required=True, help="the profile name, as the manifest lists it")
    parser.add_argument("--check", action="store_true",
                        help="compare instead of writing; exit 1 naming the first differing path")
    parser.add_argument("--dest", default=None,
                        help="the profile's Hermes home (default: $HERMES_PROFILE_HOME, else "
                             "~/.hermes/profiles/<profile>)")
    parser.add_argument("--root", default=str(REPO_ROOT), help="tree to read (the tests use this)")
    parser.add_argument("--force", action="store_true",
                        help="allow a tree file that is smaller than the live one (a deliberate "
                             "shortening); without it a truncated seed is refused")
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    agents = (root / AGENTS_DIR) if not AGENTS_DIR.is_absolute() else AGENTS_DIR
    if not agents.is_dir():
        print(f"[agent-profile] FAIL: {agents} is not a directory — the host agents' tree is "
              "missing, so there is nothing to sync from", file=sys.stderr)
        return 2
    listed = [profile["name"] for profile in profiles_from_manifest(agents)]
    if args.profile not in listed:
        print(f"[agent-profile] FAIL: {args.profile!r} is not in {agents.name}/{MANIFEST} "
              f"(listed: {', '.join(listed) or '(none)'}) — an unknown profile is an error, never "
              "a no-op pass", file=sys.stderr)
        return 2
    if not (agents / args.profile).is_dir():
        print(f"[agent-profile] FAIL: {agents.name}/{args.profile} does not exist, though the "
              f"manifest lists it", file=sys.stderr)
        return 2

    dest, source = destination(args.profile, args.dest)
    print(f"[agent-profile] {args.profile}: destination {dest} (from {source})")
    if args.check:
        return check(agents, args.profile, dest)
    return write(agents, args.profile, dest, force=args.force)


if __name__ == "__main__":
    sys.exit(main())

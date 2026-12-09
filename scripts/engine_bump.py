"""Daily engine pin bump (issue #107, feat-engine-bump-daily).

Scope: update each engine skill's upstream pin to the latest commit for its
`ref`, derive the build parameters from the upstream tree (no LLM), apply the
derived params into the skill, and regenerate the params/Dockerfiles.

One engine's release archive is handled too (issue #830): the step lives in
`scripts/engine_release_archive.py` — `_release_assets`, `_native_archives` and
`release_archive_install` list a PINNED release's assets, classify the one that
is native for this machine's arch, checksum it and install it — and this module
re-exports them. They sit in that module rather than here so `engine_params_derive`
can read the release without importing this module: the bump -> derive pipeline
is one direction (issue #795). The pinned version is always read from the engine's params at run time
(`_pinned_ref`), never passed as a literal, so a bump moves the archive path
with the pin.

Commands (stdlib only):
  plan [--engine ID]        git ls-remote -> which engines moved (JSON list)
  pin  ENGINE NEW_REF NEW_SHA   targeted frontmatter edit (pinned/ref/version/verified)
  derive ENGINE [--sha] [--old-sha]   findings JSON for that sha, no writes
  bump ENGINE              pin + derive + apply + make generate-engine-params
  bump-daily [--dry]       plan -> bump each moved engine; --dry prints only

The plan list is the matrix for the engine-bump workflow's bump job. A PR exists
iff the plan found >=1 new hash. A derive hard-fail is recorded, not fatal: the
pin still moves and the PR still opens, with the hard-fail flagged in the body.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

try:  # the subprocess policy seam (issue #797)
    from .proc import run_ok  # type: ignore
except ImportError:  # pragma: no cover - script mode
    from proc import run_ok  # type: ignore

try:
    from . import engine_skills as es
    from . import engine_params_derive as epd
    from . import engine_pins
    from . import engine_pin_holds as holds
    # Re-exported: the release-archive step moved out of this module so the
    # bump -> derive pipeline stops being a cycle (issue #795). Callers and the
    # tests keep reading it from here, but the ONE owner is
    # scripts/engine_release_archive.py, which both directions may import.
    from .engine_release_archive import (  # noqa: F401  (public surface, unchanged)
        _native_archives,
        _pip_install,
        _release_assets,
        release_archive_install,
    )
except ImportError:  # pragma: no cover - script mode
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import engine_skills as es
    import engine_params_derive as epd
    import engine_pins
    import engine_pin_holds as holds
    from engine_release_archive import (  # noqa: F401
        _native_archives,
        _pip_install,
        _release_assets,
        release_archive_install,
    )

REPO_ROOT = es.REPO_ROOT
SKILLS_DIR = es.SKILLS_DIR

# Keys the pin editor may change. Everything else in SKILL.md must stay identical.
PIN_KEYS = ("pinned", "ref", "version", "verified")
_PRE_RELEASE = re.compile(r"(rc|alpha|beta|dev|pre|post)", re.IGNORECASE)


def _run(cmd: list[str], timeout: int = 60, cwd: Path | None = None) -> subprocess.CompletedProcess:
    # policy: run_ok — the caller inspects rc (issue #797, scripts/proc.py is the one seam).
    return run_ok(cmd, timeout=timeout, cwd=str(cwd) if cwd else None)


def _ls_remote(repo: str, refspec: str, tries: int = 3) -> str:
    """Return the sha for `refspec` (e.g. 'refs/heads/master' or 'refs/tags/v1.0^{}').
    Empty string on failure after `tries` attempts with backoff."""
    for i in range(tries):
        p = _run(["git", "ls-remote", repo, refspec])
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout.split()[0]
        if i < tries - 1:
            time.sleep(2 ** i)
    return ""


def _tag_shape(current_tag: str) -> re.Pattern:
    r"""Derive a regex matching tags of the same shape as the current tag.
    'v0.35.1' -> ^v\d+\.\d+\.\d+$ ; 'b6500' -> ^b\d+$ ; '1.2.3' -> ^\d+\.\d+\.\d+$."""
    s = current_tag.lstrip("v")
    if re.fullmatch(r"\d+\.\d+\.\d+", s):
        return re.compile(rf"^v?\d+\.\d+\.\d+$")
    if re.fullmatch(r"\d+\.\d+", s):
        return re.compile(rf"^v?\d+\.\d+$")
    if re.fullmatch(r"\d+", s):
        return re.compile(rf"^v?\d+$")
    if re.fullmatch(r"b\d+", current_tag):
        return re.compile(r"^b\d+$")
    return re.compile(re.escape(current_tag) + r"$")


def _version_key(tag: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", tag))


def _resolve_tag(repo: str, current_tag: str, engine: str = "") -> tuple[str, str]:
    """Highest stable tag of the same shape as current_tag, and its peeled sha.

    A tag the engine's hold forbids (`data/engine-pin-holds.json`, issue #6546) is never a
    candidate, so a held engine is bumped to the newest release the hold allows.
    Returns ('', '') when none is newer."""
    p = _run(["git", "ls-remote", "--tags", "--refs", repo])
    if p.returncode != 0:
        return "", ""
    shape = _tag_shape(current_tag)
    candidates = []
    for line in p.stdout.splitlines():
        parts = line.split()
        if len(parts) != 2:
            continue
        sha, ref = parts
        tag = ref.rsplit("/", 1)[-1]
        if not shape.match(tag) or _PRE_RELEASE.search(tag):
            continue
        if engine and not holds.allowed(engine, tag):
            continue
        candidates.append((_version_key(tag), tag, sha))
    if not candidates:
        return "", ""
    _, tag, sha = max(candidates, key=lambda c: c[0])
    return tag, sha


def plan(engine: str | None = None) -> list[dict]:
    """Which engines moved upstream. Sorted by id. Never moves backwards."""
    skills = es.load_skills()
    out = []
    for sid in sorted(skills):
        if engine and sid != engine:
            continue
        s = skills[sid]
        if s.get("servable") is False:
            continue
        repo = s["repo"].rstrip("/")
        if "://" in repo or repo.startswith("git@"):
            repo += ".git"
        old_sha, old_ref = s["pinned"], s["ref"]
        if s.get("ref_kind") == "tag":
            new_ref, new_sha = _resolve_tag(repo, old_ref, sid)
            if not new_ref:
                out.append({"id": sid, "repo": repo, "ref_kind": "tag",
                            "old_ref": old_ref, "old_sha": old_sha,
                            "new_ref": "", "new_sha": "", "status": "lookup failed"})
                continue
        else:  # branch
            new_sha = _ls_remote(repo, f"refs/heads/{old_ref}")
            new_ref = old_ref
            if not new_sha:
                out.append({"id": sid, "repo": repo, "ref_kind": "branch",
                            "old_ref": old_ref, "old_sha": old_sha,
                            "new_ref": new_ref, "new_sha": "", "status": "lookup failed"})
                continue
        if new_sha == old_sha:
            continue  # already at latest
        if s.get("ref_kind") == "tag" and _version_key(new_ref) <= _version_key(old_ref):
            continue  # never backwards
        out.append({"id": sid, "repo": repo, "ref_kind": s.get("ref_kind"),
                    "old_ref": old_ref, "old_sha": old_sha,
                    "new_ref": new_ref, "new_sha": new_sha, "status": "bump"})
    return out


#: The frontmatter keys the bump is responsible for (issue #6501). A key the lane owns and the skill
#: does not yet carry is CREATED, not a reason to abort: `make engine-bump ENGINE=dflash2` died on
#: `no frontmatter key 'version'` (run 47909468085, `mk/engines.mk:459`), which reddened the shared
#: lane run and, through every bump PR's `run=<lane run id>` proof, the whole wave.
OWNED_KEYS: frozenset[str] = frozenset({"pinned", "verified", "ref", "version"})
#: Where a created key belongs: next to the key it describes.
ANCHOR_AFTER: dict[str, str] = {"version": "ref", "verified": "pinned", "ref": "ref_kind"}


def _frontmatter_block(lines: list[str]) -> int:
    """The index of the closing `---` of the frontmatter block (1-based fence at 0).

    Raises loudly if the file has no block: a skill the lane cannot read is a real defect, while a
    key the lane could have written itself is not (issue #6501).
    """
    if not lines or lines[0].strip() != "---":
        raise SystemExit("[engine-bump] no frontmatter block to edit")
    for i, line in enumerate(lines[1:], 1):
        if line.strip() == "---":
            return i
    raise SystemExit("[engine-bump] unterminated frontmatter block")


def _key_at(lines: list[str], end: int, key: str) -> int | None:
    """The line index of a frontmatter key, or None when the block does not carry it."""
    for i in range(1, end):
        if lines[i].split(":", 1)[0].strip() == key:
            return i
    return None


def _edit_frontmatter(path: Path, changes: dict) -> tuple[str, list[str]]:
    """Set the given frontmatter keys in place. Returns (new text, keys created).

    Only the named keys change; every other byte is preserved. A key that exists is rewritten in
    place; a key the bump owns and the skill lacks is inserted beside its anchor (issue #6501), so a
    thin skill never cancels a bump.
    """
    lines = path.read_text().splitlines(keepends=True)
    end = _frontmatter_block(lines)
    created: list[str] = []
    for key, value in changes.items():
        if value is None:
            continue
        idx = _key_at(lines, end, key)
        if idx is not None:
            lines[idx] = f"{key}: {value}\n"
            continue
        if key not in OWNED_KEYS:
            raise SystemExit(f"[engine-bump] {path.name}: no frontmatter key {key!r}")
        created.append(key)
        anchor = _key_at(lines, end, ANCHOR_AFTER.get(key, ""))
        lines.insert(anchor + 1 if anchor is not None else 1, f"{key}: {value}\n")
        end += 1
    return "".join(lines), created


def pin(skill_id: str, new_ref: str, new_sha: str, dry: bool = False) -> str:
    """Surgical frontmatter edit of pinned/ref/version/verified. Returns the new text."""
    path = es.SKILLS_DIR / skill_id / "SKILL.md"
    s = es.load_skill(path)
    changes = {"pinned": new_sha, "verified": f'"{datetime.now(timezone.utc).date().isoformat()}"'}
    if s.get("ref_kind") == "tag":
        changes["ref"] = new_ref
        changes["version"] = new_ref
    new_text, created = _edit_frontmatter(path, changes)
    if created:
        print(f"[engine-bump] {skill_id}: created frontmatter key(s): {', '.join(created)}")
    if not dry:
        path.write_text(new_text)
    return new_text


def _frontmatter_span(text: str) -> tuple[int, int]:
    """Byte span of the front matter body (between the two `---` lines)."""
    if not text.startswith("---\n"):
        raise SystemExit("[engine-bump] SKILL.md has no front matter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise SystemExit("[engine-bump] unterminated front matter")
    return 4, end


def _block_span(text: str, key: str) -> tuple[int, int] | None:
    """Span of a top-level front-matter block, from its key line through the
    last indented line that belongs to it. None when the key is absent."""
    start, end = _frontmatter_span(text)
    fm = text[start:end]
    m = re.search(rf"^{re.escape(key)}:.*$", fm, re.MULTILINE)
    if not m:
        return None
    abs_start = start + m.start()
    rest = fm[m.end():]
    nxt = re.search(r"\n(?![ \n])", rest)
    abs_end = start + m.end() + (nxt.start() if nxt else len(rest))
    return abs_start, abs_end


def _replace_in_block(text: str, key: str, pat: re.Pattern, repl: str, count: int = 0) -> tuple[str, int]:
    """Substitute `pat` only inside the named front-matter block."""
    span = _block_span(text, key)
    if span is None:
        return text, 0
    a, b = span
    new, n = pat.subn(repl, text[a:b], count=count)
    return text[:a] + new + text[b:], n


def _drop_pip_prereqs(text: str, steps_for: dict) -> str:
    """Drop a pip tool from `prereqs` when the derived steps no longer call it.

    The release-archive install REPLACED the pip install, so a leftover `uv`/`pip`
    prerequisite is a false precondition: `engine_skills.check(mode="native")` refuses
    the engine on a host that has no uv, for an install that never invokes it
    (issue #386). Only flow lists inside `prereqs` are rewritten; every other tool the
    skill documents is kept, and a tool that a derived step still names is kept too.
    `prereqs.common` applies to every backend, so it is only dropped when NO backend's
    steps name it.
    """
    all_steps = {backend: " ".join(str(s) for s in steps) for backend, steps in steps_for.items()}
    every = " ".join(all_steps.values())
    span = _block_span(text, "prereqs")
    if span is None:
        return text
    a, b = span
    out, changed = [], False
    for line in text[a:b].split("\n"):
        m = re.match(r"^([ \t]*)([A-Za-z_][\w-]*):[ \t]*\[([^\]\n]*)\][ \t]*$", line)
        if not m:
            out.append(line)
            continue
        indent, key, body = m.groups()
        calls = every if key == "common" else all_steps.get(key, "")
        drop = {t for t in ("uv", "pip", "pip3") if not re.search(rf"\b{t}\b", calls)}
        items = [item.strip() for item in body.split(",") if item.strip()]
        kept = [item for item in items if item.strip("\"'") not in drop]
        changed = changed or kept != items
        out.append(f"{indent}{key}: [{', '.join(kept)}]")
    if not changed:
        return text
    return text[:a] + "\n".join(out) + text[b:]


def _download(url: str, dest: Path) -> None:
    """Stream `url` to `dest`. stdlib, so it runs in the test image (no curl)."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "llgenie-engine-bump"})
    with urllib.request.urlopen(req, timeout=180) as r, dest.open("wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)


def _dump_install(steps_for: dict) -> str:
    lines = ["install:"]
    for backend, steps in steps_for.items():
        lines.append(f"  {backend}:")
        for step in steps:
            lines.append('    - "' + step.replace('"', '\\"') + '"')
    return "\n".join(lines)


def _set_scalar(text: str, key: str, value: str) -> str:
    """Replace a top-level front-matter key (a scalar or a whole block) with one line."""
    line = f"{key}: {value}"
    span = _block_span(text, key)
    if span is not None:
        a, b = span
        return text[:a] + line + text[b:]
    fm_end = text.find("\n---\n")
    if fm_end < 0:
        return text
    return text[:fm_end] + "\n" + line + text[fm_end:]


def _apply_release_archive(text: str, steps_for: dict) -> str:
    span = _block_span(text, "install")
    if span is None:
        return text
    a, b = span
    block = _dump_install(steps_for)
    # keep the newline that separated install from the next key
    text = text[:a] + block + text[b:]
    # The unpacked executable is linked to {id}, and {prefix}/current points at
    # the release it was unpacked into. detect goes through the symlink so it
    # asks the INSTALLED binary its version — a pinned version baked into the
    # path would let native_status only ever say missing/current (issue #386).
    text = _set_scalar(text, "binary", '"{prefix}/current/bin/{id}"')
    text = _set_scalar(text, "detect", '"{binary} --version"')
    # The release-archive binary answers --version (the detect and native_status
    # ask it): keep the documented binary flags honest, adding --version to any
    # --help the pip-era skill already documented.
    flags = _block_span(text, "binary_flags")
    has_help = bool(flags) and '"--help"' in text[flags[0]:flags[1]]
    want = ["--help", "--version"] if has_help else ["--version"]
    text = _set_scalar(text, "binary_flags",
                       "[" + ", ".join(f'"{f}"' for f in want) + "]")
    # The pip-era prerequisite went away with the pip install it belonged to: leaving it
    # would make check(mode="native") refuse the engine on a host that has no uv, for
    # steps that never call it (issue #386).
    text = _drop_pip_prereqs(text, steps_for)
    return text


def _apply_findings(skill_id: str, findings: dict) -> list[str]:
    """Write the derived `auto` findings into the skill's frontmatter.

    Returns the list of frontmatter keys changed. Only the derived keys change;
    every other byte is preserved. A hard-fail finding is not applied (nothing is
    guessed) — it is left for a human via the PR body.
    """
    auto = findings.get("auto") or {}
    if not auto:
        return []
    path = es.SKILLS_DIR / skill_id / "SKILL.md"
    text = path.read_text()
    changed: list[str] = []

    # E2: renamed flags — replace -DOLD with -DNEW (keep the value) in cmake_flags/hw_flags
    renames = auto.get("renamed_flags") or {}
    if renames:
        for old, new in renames.items():
            pat = re.compile(rf"-D{re.escape(old)}(?==|\s|$)")
            if pat.search(text):
                text = pat.sub(f"-D{new}", text)
                changed.append(f"rename {old}->{new}")

    # E4: mirrored recipe flags — add -DFLAG=VALUE to cmake_flags.<backend> (or common)
    mirrored = auto.get("mirrored_flags") or {}
    if mirrored:
        for flag, val in mirrored.items():
            if f"-D{flag}=" in text:
                continue  # already present
            # add to the first cmake_flags backend line (common if present, else cuda)
            m = re.search(r"^cmake_flags:\s*$", text, re.MULTILINE)
            if m:
                # find the first indented backend line under cmake_flags
                bm = re.search(r"^  (\w+): \"([^\"]*)\"$", text[m.end():], re.MULTILINE)
                if bm:
                    start = m.end() + bm.start()
                    line = text[start:start + len(bm.group(0))]
                    newline = line[:-1] + f" -D{flag}={val}\""
                    text = text[:start] + newline + text[start + len(line):]
                    changed.append(f"mirror {flag}={val}")
            else:
                # no cmake_flags block yet (empty arg list): create one before the
                # closing `---` of the front matter, with a `common` line
                fm_end = text.find("\n---\n")
                if fm_end > 0:
                    block = f"cmake_flags:\n  common: \"-D{flag}={val}\"\n"
                    text = text[:fm_end + 1] + block + text[fm_end + 1:]
                    changed.append(f"mirror {flag}={val}")

    # E5: toolchain — update toolchain.<backend>, and only that block. A skill
    # with no toolchain: key (llama.cpp keeps its toolchain under prereqs:) is
    # left alone: writing the version onto prereqs.cuda turned `[nvcc]` into
    # `12.8.1` (PR #149).
    toolchain = auto.get("toolchain") or {}
    if toolchain and _block_span(text, "toolchain"):
        for backend, ver in toolchain.items():
            pat = re.compile(rf"^  {re.escape(backend)}:.*$", re.MULTILINE)
            text, n = _replace_in_block(text, "toolchain", pat, f"  {backend}: {ver}", count=1)
            if n:
                changed.append(f"toolchain.{backend}={ver}")

    # E6: gpu targets var — rename AMDGPU_TARGETS inside hw_flags only. A whole
    # file replace also rewrote derive.gpu_targets_var.candidates (PR #149).
    gtv = auto.get("gpu_targets_var")
    if gtv and "AMDGPU_TARGETS" in text:
        text, n = _replace_in_block(text, "hw_flags", re.compile("AMDGPU_TARGETS"), gtv)
        # the prose that names the old variable ("AMDGPU_TARGETS is a legacy alias")
        body_at = text.find("\n---\n", 4)
        if body_at > 0:
            head, body = text[:body_at], text[body_at:]
            body2 = body.replace("AMDGPU_TARGETS", gtv)
            n += body2 != body
            text = head + body2
        if n:
            changed.append(f"gpu_targets_var={gtv}")

    # E10: a tag whose release ships native archives is no longer a pip install
    assets = auto.get("release_assets")
    if assets:
        steps_for = release_archive_install(es.load_skill(path), assets)
        if steps_for:
            text = _apply_release_archive(text, steps_for)
            changed.append("install=release-archive")

    # E11: apt packages the new pin's Dockerfile added
    apt_add = auto.get("apt_add") or []
    if apt_add:
        text, added = _append_apt(text, apt_add)
        if added:
            changed.append("apt=" + ",".join(added))

    # E7: torch backend
    tb = auto.get("torch_backend")
    if tb:
        pat = re.compile(r"^torch_backend:.*$", re.MULTILINE)
        if pat.search(text):
            text = pat.sub(f"torch_backend: {tb}", text, count=1)
            changed.append(f"torch_backend={tb}")

    if changed:
        path.write_text(text)
    return changed


def _append_apt(text: str, packages: list[str]) -> tuple[str, list[str]]:
    """Append packages to every front-matter `apt: [...]` line. The body is unchanged."""
    fm_end = text.find("\n---\n", 4)
    if fm_end < 0:
        return text, []
    head, body = text[:fm_end], text[fm_end:]
    added: list[str] = []

    def repl(match: re.Match) -> str:
        indent, inner = match.group(1), match.group(2)
        current = [part.strip() for part in inner.split(",") if part.strip()]
        for pkg in packages:
            if pkg not in current:
                current.append(pkg)
                if pkg not in added:
                    added.append(pkg)
        return f"{indent}apt: [{', '.join(current)}]"

    head = re.sub(r"^(\s*)apt:\s*\[([^\]]*)\]\s*$", repl, head, flags=re.MULTILINE)
    return head + body, added


def _rewrite_pin_asserts(skill_id: str, old_sha: str, new_sha: str,
                         old_ref: str, new_ref: str) -> list[str]:
    """Rewrite hardcoded pin/version/image-tag asserts that name this engine's old pin.

    The unit suite asserts the skill's current pin in three shapes (issue #144):
    the full sha, its 8-char prefix (image tags), and the tag/version string
    (`v0.35.1`, `0.35.1-rocm`). A bump that moves the pin without moving those
    asserts makes `make test-unit` red on the bump PR. `tests/` are rewritten and
    the bumped engine's own `skills/engines/<id>/SKILL.md` pin lines are moved
    (issue #2865); `README.md` is never touched (the user guide carries no pinned
    version — issue #678), and history stays frozen: OpenSpec/agent-wiki records
    and every `docs/changes.d/` row name the pin pair they recorded at their date.
    A ref that did not move (branch skills, old_ref == new_ref) is still
    substituted: the unit suite hardcodes the tag string next to the sha, and a
    sha-only move must rewrite both. The substitution is a no-op when the two
    sides are equal.
    """
    pairs = [(old_sha, new_sha), (old_sha[:8], new_sha[:8])]
    # A tag pin's version literal is hardcoded as `v0.40.3` and `0.40.3-rocm`
    # even when only the sha moved (the tag string is the same before and after).
    # Substituting it only when old_ref != new_ref left those asserts red.
    if old_ref and new_ref:
        pairs.append((old_ref, new_ref))
        if old_ref.startswith("v") and new_ref.startswith("v"):
            pairs.append((old_ref[1:], new_ref[1:]))
    changed: list[str] = []
    roots = [REPO_ROOT / "tests", REPO_ROOT / "docs"]
    files: list[Path] = []
    for root in roots:
        if root.is_file():
            files.append(root)
        elif root.is_dir():
            files.extend(p for p in root.rglob("*") if p.is_file() and p.suffix in {".py", ".md"})
    # A docs/changes.d/ row records the pin pair the bump moved AT ITS DATE.
    # Rewriting a previous bump's row turns a documented record into an
    # undocumented one — issue #2865 measured #2857 rewriting
    # 2026-11-15-llama.cpp-bump.md's old pin into the new pin. History under
    # docs/ stays byte-frozen; only live tests move.
    files = [p for p in files if "changes.d" not in p.relative_to(REPO_ROOT).parts]
    for path in files:
        text = path.read_text()
        new = text
        for old, repl in pairs:
            if old and old in new:
                new = new.replace(old, repl)
        if new != text:
            path.write_text(new)
            changed.append(str(path.relative_to(REPO_ROOT)))

    # The bumped engine's own skill is not history: its `base:` values and
    # image-tag tokens name the CURRENT pin, and `make generate-engine-params`
    # regenerates the params from them. Issue #2865 measured #2858 leaving
    # `base: docker.io/vllm/vllm-openai:v0.33.0` in the skill while the
    # Dockerfiles moved to v0.34.0 — the regenerated params back-filled the
    # old tag and the frozen test literal never moved. Line-gated so prose
    # that merely recalls an old ref stays; only lines that pin a registry
    # image, declare `base:`, or name the engine's own `<engine>:` tag move.
    skill_md = es.SKILLS_DIR / skill_id / "SKILL.md"
    if skill_md.is_file():
        pin_line = re.compile(
            r"docker\.io/|ghcr\.io/|quay\.io/|registry\.|llgenie/|(^|\s)base:|"
            + re.escape(f"{skill_id}:"))
        text = skill_md.read_text()
        out: list[str] = []
        for line in text.splitlines(keepends=True):
            if pin_line.search(line):
                for old, repl in pairs:
                    if old and old in line:
                        line = line.replace(old, repl)
            out.append(line)
        new = "".join(out)
        if new != text:
            skill_md.write_text(new)
            changed.append(str(skill_md.relative_to(REPO_ROOT)))
    return changed


def _variant_hashes(skill_id: str) -> dict[str, str]:
    """Each variant's image-hash half of the published tag, from the params
    file as it currently stands on disk (`engine_skills._image_hash`)."""
    params_path = REPO_ROOT / "containers" / "engines" / "params" / f"{skill_id}.json"
    if not params_path.is_file():
        return {}
    try:
        params = json.loads(params_path.read_text(encoding="utf-8"))
        return {arch: es._image_hash(params, arch)
                for arch in params.get("variants", {})}
    except (OSError, ValueError, KeyError):
        return {}


def _rewrite_frozen_hashes(pairs: list[tuple[str, str]], skill_id: str) -> list[str]:
    """Move the image hashes a regen changed (#2865).

    `make generate-engine-params` rewrites the params, so each variant's
    image-hash half of the published tag `llgenie/<id>:<pin8>-<hash>-<arch>`
    moves. Tests freeze those hashes — `test_engine_skills.py` asserts
    `es._image_hash(params, arch) == "<hash8>"` and names the tags in
    comments (the #2553 precedent hand-moved exactly these literals). The lane
    moves them for the bumped engine only, and only on lines naming
    `_image_hash(` or the engine's tag token, so a line that merely contains
    the same eight hex bytes inside, say, a git sha is not touched.
    """
    if not pairs:
        return []
    touched: list[str] = []
    files: list[Path] = list(REPO_ROOT.glob("tests/**/*.py"))
    skill_md = es.SKILLS_DIR / skill_id / "SKILL.md"
    if skill_md.is_file():
        files.append(skill_md)
    for path in files:
        try:
            text = path.read_text()
        except (OSError, UnicodeDecodeError):
            continue
        out: list[str] = []
        hit = False
        for line in text.splitlines(keepends=True):
            if "_image_hash" in line or f"llgenie/{skill_id}" in line \
                    or f"llgenie/{skill_id.replace('.', '-')}" in line \
                    or f"{skill_id}:" in line:
                for old, repl in pairs:
                    if old and old in line:
                        line = line.replace(old, repl)
                        hit = True
            out.append(line)
        if hit:
            path.write_text("".join(out))
            touched.append(str(path.relative_to(REPO_ROOT)))
    if touched:
        print(f"[engine-bump] moved frozen image-hash literals for {skill_id} in "
              + ", ".join(touched))
    return touched


#: The references a generated bump note names: the weekly bump cadence is
#: tracked by #107; the companion contract itself is #2865.
BUMP_CADENCE_ISSUE = 107
BUMP_COMPANION_ISSUE = 2865


def _companion_paths(skill_id: str) -> tuple[Path, Path]:
    stem = f"{datetime.now(timezone.utc).date().isoformat()}-{skill_id}-bump"
    return (REPO_ROOT / "agent-wiki" / f"{stem}.md",
            REPO_ROOT / "docs" / "changes.d" / f"{stem}.md")


def _write_companion_notes(skill_id: str, row: dict) -> list[Path]:
    """Write the note pair a bump owes its readers (#2865).

    A bump touches `containers/` — a behavioural change — and `make
    check-docs`'s change->note contract wants an `agent-wiki/<stem>.md` note
    with the matching `docs/changes.d/<stem>.md` row. The lane generated
    neither, so every bump PR of the 2026-11-16 wave went red on the docs
    report. The row follows the shape every hand-written changes.d row uses
    (date | description | wiki link | reference).
    """
    wiki, fragment = _companion_paths(skill_id)
    date = wiki.name[: len("YYYY-MM-DD")]
    wiki.parent.mkdir(parents=True, exist_ok=True)
    fragment.parent.mkdir(parents=True, exist_ok=True)
    old8 = (row.get("old_sha") or "")[:8]
    new8 = (row.get("new_sha") or "")[:8]
    ref = row.get("new_ref") or "?"
    wiki.write_text(
        f"# {date} {skill_id} engine bump (re-pin `{ref}@{new8}`)\n\n"
        f"Pull request generated by the engine-bump lane (issue "
        f"#{BUMP_CADENCE_ISSUE}); the companion pair this note is part of is "
        f"issue #{BUMP_COMPANION_ISSUE}.\n\n"
        "## What changed\n\n"
        f"The weekly engine-bump run re-derived {skill_id}'s install recipe at "
        f"a newer upstream pin (`{old8}` -> `{new8}`, `{ref}`) and applied it to "
        "the frozen cells:\n\n"
        f"- `containers/engines/dockerfiles/{skill_id}/` — re-pinned and "
        "re-bootstrapped,\n"
        f"- `containers/engines/params/{skill_id}.json`,\n"
        f"- `skills/engines/{skill_id}/SKILL.md`,\n"
        "- the affected `tests/` cases, including the frozen image-hash "
        "asserts.\n\n"
        f"This PR changes no gate — CI builds and tests only {skill_id}'s own "
        "images.\n",
        encoding="utf-8",
    )
    fragment.write_text(
        f"| {date} | engine bump: {skill_id} re-pinned `{old8}` -> `{new8}` "
        f"(`{ref}`) — frozen per-arch Dockerfiles, params, SKILL.md and affected "
        f"tests re-derived at the new pin (CI builds/tests only {skill_id}'s "
        f"images) | [{wiki.name}](agent-wiki/{wiki.name}) "
        f"| #{BUMP_CADENCE_ISSUE} |\n",
        encoding="utf-8",
    )
    return [wiki, fragment]


def _sync_generated(skill_id: str) -> list[str]:
    """Re-run the generators whose output embeds this engine's pin.

    `make check-strata-models` (part of `make ci-unit`) fails when
    `data/strata_models.json` was built from a pin other than the skill's, so a
    Strata bump must regenerate it. Other engines have no such artifact.
    """
    generators = {
        "strata": ["make", "sync-strata-models"],
    }
    cmd = generators.get(skill_id)
    if not cmd:
        return []
    p = _run(cmd, cwd=REPO_ROOT, timeout=300)
    if p.returncode != 0:
        raise SystemExit(f"[engine-bump] {' '.join(cmd)} failed:\n{p.stdout}\n{p.stderr}")
    return [cmd[-1]]


def _porcelain_paths() -> list[str]:
    """The dirty paths `git status --porcelain` reports, rename-aware.

    Reads git status, not make's stdout: GNU make prints `make[1]: Entering
    directory ...` there (run 38109392303), which is not a changed path."""
    status = _run(["git", "status", "--porcelain"], cwd=REPO_ROOT, timeout=60)
    if status.returncode != 0:
        raise SystemExit(f"[engine-bump] git status failed:\n{status.stderr}")
    paths = []
    for ln in status.stdout.splitlines():
        path = ln[3:].strip()
        if " -> " in path:  # rename
            path = path.split(" -> ", 1)[1].strip()
        if path:
            paths.append(path)
    return paths


def _regen_guard(skill_id: str) -> list[str]:
    """Run make generate-engine-params and fail if the regen changed a file
    outside the bumped engine's params/dockerfiles.

    The verdict is the delta between a porcelain snapshot taken BEFORE regen
    and one taken after it (issue #2506): paths already dirty when the guard
    started were written by sanctioned earlier steps — this engine's
    pin/apply/sync wrote its own files before regen runs, and `bump_daily`
    loops engines without committing, so a completed bump of engine A is dirty
    while engine B's guard runs. Judging the cumulative tree (the old
    behavior) made every engine after the first inherit A's dirt and die:
    measured 2026-11-11 at b2e3b1ec4, ollama/strata/tensorfold each failed on
    llama.cpp's own Dockerfile. A regen that genuinely rewrites another
    engine's file is new in the second snapshot and still fails."""
    before = set(_porcelain_paths())
    p = _run(["make", "generate-engine-params", f"ENGINE={skill_id}"], cwd=REPO_ROOT, timeout=300)
    if p.returncode != 0:
        raise SystemExit(f"[engine-bump] generate-engine-params failed:\n{p.stdout}\n{p.stderr}")
    changed = [c for c in _porcelain_paths() if c not in before]
    for c in changed:
        skill = f"skills/engines/{skill_id}/SKILL.md"
        own = (c == skill
               or c == f"containers/engines/params/{skill_id}.json"
               or c.startswith(f"containers/engines/dockerfiles/{skill_id}/")
               or c == "containers/engines/binaries.json"  # regenerate-engine-params writes this aggregate manifest even for --only
               or c.startswith("tests/")
               or c.startswith("docs/")
               or c == "data/strata_models.json")
        if not own:
            raise SystemExit(f"[engine-bump] regen changed a file outside {skill_id}: {c}")
    return changed


def _final_generation_gate(skill_id: str) -> list[str]:
    """Verify, after EVERY write of the bump, that the generated companions are
    exactly what the skills generate — and regenerate once if they are not.

    Why (issue #3065, the ollama bump 4958f3953): the bump's last test-literal
    writes (`_rewrite_frozen_hashes`, `_write_companion_notes`) run AFTER
    `_regen_guard`, and nothing re-verified the generated files at the final
    tree. That bump committed params/skill/Dockerfiles at 0.40.17 while
    `containers/engines/binaries.json` still named 0.40.16 — the image probe
    (scripts/engine_image.py::binary_manifest) then failed "probed non-zero (1)"
    on all four variants, and the PR's own unit gate failed
    test_committed_engine_params_match_the_skills. `make check-engine-params`
    names that drift in one call, so the gate runs it FIRST: if green, no regen
    is issued; if stale, re-run generate-engine-params once (nag-at-most-once)
    and re-check — a second stale verdict hard-fails the bump rather than
    committing a manifest that lags its own skill.
    """
    check = _run(["make", "check-engine-params"], cwd=REPO_ROOT, timeout=300)
    if check.returncode == 0:
        return []
    print(f"[engine-bump] {skill_id}: final check-engine-params is stale; re-regenerating once")
    changed = _regen_guard(skill_id)
    again = _run(["make", "check-engine-params"], cwd=REPO_ROOT, timeout=300)
    if again.returncode != 0:
        raise SystemExit(
            f"[engine-bump] {skill_id}: check-engine-params still stale after the final regen:\n"
            f"{(again.stdout + chr(10) + again.stderr).strip()}"
        )
    return changed


def derive(skill_id: str, sha: str = "", old_sha: str = "", ref: str = "") -> dict:
    """Run the skill's extractors against the upstream tree at `sha`.

    `ref` is the destination tag. E10 reads that release, not the tag the skill
    file still names (derive runs before pin writes it).
    """
    skill = es.get_skill(skill_id)
    sha = sha or skill["pinned"]
    try:
        return epd.derive(skill, sha, old_sha=old_sha or None, ref=ref or None)
    except epd.HardFail as e:
        raise SystemExit(f"[engine-bump] {skill_id}: {e}")


def bump(skill_id: str, dry: bool = False) -> list[dict]:
    """Pin the engine to its latest upstream commit, derive + apply params, regen.

    A derive hard-fail (removed option/flag we cannot safely rewrite) does NOT
    abort the bump: the pin still moves and a PR is still created, with the
    hard-fail recorded in the row so the PR body flags it and CI goes red on the
    build. Nothing is silently guessed.
    """
    row = next((r for r in plan(skill_id) if r["id"] == skill_id), None)
    if row is None:
        print(f"[engine-bump] {skill_id}: already at latest, nothing to do")
        return []
    if row.get("status") == "lookup failed":
        raise SystemExit(f"[engine-bump] {skill_id}: upstream lookup failed")
    if dry:
        print(json.dumps(row, indent=2))
        return [row]
    # derive first; a hard fail is recorded, not fatal — the PR still opens.
    # The skill file still names the old tag here. E10 must read the destination tag.
    ref = row["new_ref"] if row.get("ref_kind") == "tag" else ""
    try:
        findings = derive(skill_id, row["new_sha"], row["old_sha"], ref=ref)
        row["hard_fail"] = findings.get("hard_fail")
    except SystemExit as e:
        findings = {"hard_fail": str(e)}
        row["hard_fail"] = str(e)
    deps = (findings.get("report") or {}).get("dependencies") or {}
    py_added = ",".join(deps.get("python_added") or [])
    apt_added = ",".join(deps.get("apt_added") or [])
    py_removed = ",".join(deps.get("python_removed") or [])
    apt_removed = ",".join(deps.get("apt_removed") or [])
    if py_added or apt_added or py_removed or apt_removed:
        print(
            "[engine-bump] DEPS "
            f"python_added={py_added} apt_added={apt_added} "
            f"python_removed={py_removed} apt_removed={apt_removed}"
        )
    pin(skill_id, row["new_ref"], row["new_sha"])
    applied = _apply_findings(skill_id, findings)
    rewritten = _rewrite_pin_asserts(skill_id, row["old_sha"], row["new_sha"],
                                     row["old_ref"], row["new_ref"])
    synced = _sync_generated(skill_id)
    # The image-hash half of each published tag is derived from the params:
    # snapshot it before regen, compare after, and move the frozen test
    # literals that name a moved hash (issue #2865 — the alternative is a red
    # unit gate on every bump PR that changes an engine's params).
    hashes_before = _variant_hashes(skill_id)
    changed = _regen_guard(skill_id)
    hashes_after = _variant_hashes(skill_id)
    hash_pairs = [(hashes_before[arch], hashes_after[arch])
                  for arch in hashes_after
                  if hashes_before.get(arch) and hashes_before[arch] != hashes_after[arch]]
    frozen = _rewrite_frozen_hashes(hash_pairs, skill_id)
    # The companion pair a bump owes its readers (issue #2865): the
    # agent-wiki/ note and its docs/changes.d/ row.
    notes = _write_companion_notes(skill_id, row)
    # Issue #3065: the last writes run AFTER the mid-bump regen. Re-verify the
    # generated companions at the FINAL tree and regenerate once if they lag,
    # so no bump can commit a binaries manifest that names the old version.
    final_changed = _final_generation_gate(skill_id)
    changed = changed + [c for c in final_changed if c not in changed]
    # Issue #6544: a moved release-URL wheel must move its pin-exception record in the same commit.
    declared = engine_pins.declare_release_url_wheels(skill_id, repo=REPO_ROOT)
    if declared:
        changed.append("containers/engines/pin_exceptions.json")
    print(f"[engine-bump] {skill_id}: {row['old_sha'][:8]} -> {row['new_sha'][:8]} "
          f"({row['new_ref']}); applied: {', '.join(applied) or 'none'}; "
          f"asserts: {', '.join(rewritten) or 'none'}; "
          f"synced: {', '.join(synced) or 'none'}; "
          f"regen: {', '.join(changed)}; "
          f"frozen-hashes: {', '.join(frozen) or 'none'}; "
          f"notes: {', '.join(str(p.relative_to(REPO_ROOT)) for p in notes)}")
    print(f"[engine-bump] {skill_id}: findings {json.dumps(findings, sort_keys=True)}")
    return [row]


def bump_daily(dry: bool = False) -> int:
    """Plan -> bump each moved engine. --dry prints the plan only, no writes."""
    rows = plan()
    if not rows:
        print("[engine-bump] no engines moved upstream")
        return 0
    print(f"[engine-bump] plan: {len(rows)} engine(s) moved")
    for r in rows:
        print(f"  {r['id']:24} {r['old_sha'][:8]} -> {r['new_sha'][:8]} ({r['new_ref']}) "
              f"[{r.get('status')}]")
    if dry:
        return 0
    failed = 0
    for r in rows:
        if r.get("status") == "lookup failed":
            print(f"[engine-bump] {r['id']}: lookup failed, skipped")
            failed += 1
            continue
        try:
            bump(r["id"])
        except SystemExit as e:
            print(f"[engine-bump] {r['id']}: {e}")
            failed += 1
    return 1 if failed else 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="llgenie daily engine pin bump")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--engine", default=None)
    d = sub.add_parser("derive")
    d.add_argument("engine")
    d.add_argument("--sha", default="")
    d.add_argument("--old-sha", default="")
    b = sub.add_parser("bump")
    b.add_argument("engine")
    b.add_argument("--dry", action="store_true")
    pn = sub.add_parser("pin")
    pn.add_argument("engine")
    pn.add_argument("new_ref")
    pn.add_argument("new_sha")
    pn.add_argument("--dry", action="store_true")
    d = sub.add_parser("bump-daily")
    d.add_argument("--dry", action="store_true")
    a = ap.parse_args(argv)

    if a.cmd == "plan":
        print(json.dumps(plan(a.engine), indent=2))
        return 0
    if a.cmd == "derive":
        print(json.dumps(derive(a.engine, a.sha, a.old_sha), indent=2, sort_keys=True))
        return 0
    if a.cmd == "pin":
        print(pin(a.engine, a.new_ref, a.new_sha, a.dry))
        return 0
    if a.cmd == "bump":
        bump(a.engine, a.dry)
        return 0
    if a.cmd == "bump-daily":
        return bump_daily(a.dry)
    return 1


if __name__ == "__main__":
    sys.exit(main())

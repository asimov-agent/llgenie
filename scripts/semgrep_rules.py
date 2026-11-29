#!/usr/bin/env python3
"""Refresh the committed semgrep rules pack from upstream `p/default` (issue #2283 criterion 2).

`containers/scanners/semgrep/rules/default.yml` is the SAST surface a scan runs: it is baked into
the pinned scanner image and content-addressed into `containers/scanners/digests.json`. The
recency floor (criterion 1) forces a re-capture within `RULES_BASELINE_DAYS`, and this is the
other half -- HOW the pack is re-resolved, re-escaped and re-pinned.

Flow (driven by `make semgrep-rules-refresh`, wired into the scheduled
`.github/workflows/semgrep-rules-refresh.yml`):

1. resolve  run the PINNED scanner image's semgrep against upstream `p/default`
            (`semgrep --config p/default --validate`), so the live rule set is
            resolved through the exact engine that will bake it -- the same
            guarantee criterion 1 measures (`--config p/default --validate`
            prints the live rule count).
2. fetch    download the pack YAML the pinned engine resolves (`https://semgrep.dev/c/p/default`,
            the URL the image's own downloader hits -- confirmed by `--debug`).
3. escape   apply `neutralise()`: re-write the pack's own credential-shaped rule bodies
            (`-----BEGIN … PRIVATE KEY-----` headers, the Slack webhook URL) with the
            `\x59` / `\x2e` / `\x2f` escapes so the committed bytes are not themselves a
            gitleaks / push-protection finding (issue #1284/#2105; a raw fetch would red
            `make secret-scan`). The loaded patterns are unchanged -- YAML/regex resolves
            the escapes before semgrep matches.
4. write    replace `containers/scanners/semgrep/rules/default.yml` and run
            `make scanner-digests` (`scripts/scanner_image.py::write`), which recomputes
            `rules_sha = sha256(file)`, stamps `rules_captured_at = today` and counts
            `rules_count = n(- id:)` -- the parity the freshness gate reads.
5. docs     write `agent-wiki/<captured>-semgrep-rules-refresh.md` + its
            `docs/changes.d/<stem>.md` row and record the capture in
            `containers/scanners/semgrep/refresh-attempts.json` (issue #3295). Without the
            note + fragment the re-pin is a behavioural change `make check-docs` rejects.
6. record   write ONLY `containers/scanners/semgrep/refresh-attempts.json` with the run id, sha,
            date and an explicit disposition (issue #3321). This path lands independently of the
            re-pin PR, so a capture whose re-pin was closed unmerged is still attributable on
            `main`; `refresh_attempt_problems()` names its run id and sha.
7. re-pin   the workflow commits the changed pack + digests + docs and opens the re-pin PR
            (only when something changed). `rules_sha == sha256(rewritten default.yml)` is
            the property the test locks.

Commands: `resolve`, `fetch`, `escape`, `refresh` (resolve+fetch+escape+write), `docs`, `record`,
`write`.
`neutralise()` and `write()` are pure enough to test hermetically; `resolve`/`fetch`/`refresh`
need the pinned image and network (exercised by the workflow, and by `make semgrep-rules-refresh`).
"""
from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

try:  # the subprocess policy seam (issue #797)
    from . import scanner_image as _si  # type: ignore
    from .proc import run_ok  # type: ignore
except ImportError:  # pragma: no cover - script mode
    import scanner_image as _si  # type: ignore
    from proc import run_ok  # type: ignore

REPO = _si.REPO
SCANNER_DIR = _si.SCANNER_DIR
RUNTIME = _si.RUNTIME

RULES_FILE = f"{SCANNER_DIR}/semgrep/rules/default.yml"
DIGESTS = f"{SCANNER_DIR}/digests.json"
#: Machine-readable record of every capture (issue #3295): an attempt whose pack never landed is
#: named by `scripts/security_scan.py` before the recency floor is reached. Since issue #3321 this
#: file has a writer that lands INDEPENDENTLY of the re-pin PR (the `record` command), so a capture
#: whose re-pin was closed unmerged is still attributable on `main`.
SEMGREP_ATTEMPTS = f"{SCANNER_DIR}/semgrep/refresh-attempts.json"
#: The dispositions a writer may stamp. `unmerged` is the honest state at capture time: the re-pin
#: has not landed. A landing re-pin's `docs()` rewrites the same (date, sha) row to `landed`.
DISPOSITIONS = ("unmerged", "landed", "proposed")
#: The live registry pack the pinned semgrep resolves `p/default` to (confirmed by its `--debug`).
LIVE_URL = "https://semgrep.dev/c/p/default"

#: Live credential-shaped rule bodies -> the escaped forms the committed pack carries. Refusing a
#: no-op: if an upstream spelling is not found the refresh FAILS LOUDLY instead of silently
#: committing a credential shape (an upstream rule edit must be handled deliberately, #2283).
LIVE_TO_NEUTRAL = [
    ("  pattern-regex: '-----BEGIN PGP PRIVATE KE\x59 BLOCK-----'\n",
     '  pattern-regex: "-----BEGIN PGP PRIVATE KE\\x59 BLOCK-----"\n'),
    ("      - pattern: '-----BEGIN $TYPE PRIVATE KEY----- $KEY'\n",
     '      - pattern: "-----BEGIN $TYPE PRIVATE KE\\x59----- $KEY"\n'),
    ("      - pattern: |\n          -----BEGIN PRIVATE KEY-----\n          $KEY\n",
     '      - pattern: "-----BEGIN PRIVATE KE\\x59-----\\n$KEY\\n"\n'),
    ("  - pattern-regex: https://hooks\\.slack\\.com/services/",
     "  - pattern-regex: https://hooks\\x2eslack\\x2ecom\\x2fservices\\x2f"),
    ("  - pattern-not: https://hooks\x2eslack\x2ecom\x2fservices\x2fT00000000\x2fB00000000\x2fXXXXXXXXXXXXXXXXXXXXXXXX",
     "  - pattern-not: https://hooks\\x2eslack\\x2ecom\\x2fservices\\x2fT00000000\\x2fB00000000\\x2fXXXXXXXXXXXXXXXXXXXXXXXX"),
]


def neutralise(pack_text: str) -> str:
    """Re-escape the pack's own credential-shaped rule bodies (see module docstring)."""
    out = pack_text
    for live, escaped in LIVE_TO_NEUTRAL:
        if live not in out:
            raise SystemExit(
                "[semgrep-rules] refusing a no-op neutralization: the upstream pack no longer "
                f"contains the credential shape {live[:64]!r} -- an upstream rule edit broke the "
                "escape transform. Update LIVE_TO_NEUTRAL in scripts/semgrep_rules.py and re-run "
                "the refresh gate before committing (issue #2283)."
            )
        out = out.replace(live, escaped)
    return out


def rules_count(pack_text: str) -> int:
    """The `n(- id:)` rule count the freshness gate compares against `rules_count`."""
    return sum(1 for line in pack_text.splitlines() if line.startswith("- id: "))


def _validate_command(image: str) -> list[str]:
    return [RUNTIME, "run", "--rm", "-e", "HOME=/tmp", image, "scan",
            "--config", "p/default", "--validate", "--metrics", "off", "/tmp"]


def resolve(image: str | None = None) -> str:
    """Run the pinned image's semgrep against upstream `p/default` and return its stdout."""
    image = image or _si.ref("semgrep")
    print(f"[semgrep-rules] $ {' '.join(_validate_command(image))}")
    res = run_ok(_validate_command(image))
    out = (res.stdout or "") + (res.stderr or "")
    if res.returncode != 0:
        raise SystemExit(f"[semgrep-rules] pinned image semgrep could not resolve p/default: {out[-400:]}")
    print(out)
    return out


def fetch(url: str = LIVE_URL) -> str:
    """Download the pack YAML the pinned engine resolves `p/default` to."""
    with urllib.request.urlopen(url) as respone:  # noqa: S310 - the pinned engine's own registry URL
        data = respone.read().decode("utf-8")
    print(f"[semgrep-rules] fetched {len(data)} bytes from {url}")
    return data


def write(pack_text: str, repo: Path = REPO) -> tuple[Path, str, str, int]:
    """Write the neutralised pack and re-stamp digests.json via `scanner_image.write()`.

    Returns (pack_path, rules_sha, captured_at, count). `rules_sha` is the sha256 of the file
    just written -- the property a re-pin PR must carry (`rules_sha == sha256(default.yml)`).
    """
    pack = repo / RULES_FILE
    pack.parent.mkdir(parents=True, exist_ok=True)
    pack.write_text(pack_text, encoding="utf-8")
    # Re-stamp digests.json through the ONE discipline: scanner_image.write() recomputes
    # rules_sha, rules_captured_at (= today) and rules_count from the file on disk.
    si = _si
    if repo is not REPO:
        si.REPO = repo
    si.write()
    sha = hashlib.sha256(pack.read_bytes()).hexdigest()
    captured = _dt.date.today().isoformat()
    count = rules_count(pack_text)
    print(f"[semgrep-rules] wrote {RULES_FILE} ({len(pack_text)} bytes, {count} rules, "
          f"sha {sha[:12]}, rules_captured_at {captured})")
    return pack, sha, captured, count


def refresh(url: str = LIVE_URL) -> int:
    """resolve + fetch + neutralise + write; returns 0 (the workflow decides re-pin on git diff)."""
    resolve()
    raw = fetch(url)
    escaped = neutralise(raw)
    _pack, sha, captured, count = write(escaped)
    print(f"[semgrep-rules] refreshed: rules_sha={sha} rules_captured_at={captured} rules_count={count}")
    return 0


def record_attempt(
    repo: Path = REPO,
    *,
    rules_sha: str,
    run_id: str,
    attempted_at: str | None = None,
    disposition: str = "unmerged",
) -> str:
    """Write ONE refresh attempt with an explicit disposition (issue #3321).

    This is the write path that can land independently of the re-pin PR: the workflow records the
    resolved capture on its own branch/PR even when the pack did not change or the re-pin is later
    closed. An existing row for the same `(attempted_at, rules_sha)` is UPDATED in place, so the
    landing re-pin can turn an `unmerged` row into `landed` without leaving two claims about one
    capture. Returns the repo-relative path written.
    """
    if disposition not in DISPOSITIONS:
        raise SystemExit(f"[semgrep-rules] disposition {disposition!r} is not one of "
                         f"{', '.join(DISPOSITIONS)} (issue #3321)")
    sha = str(rules_sha or "").strip()
    run = str(run_id or "").strip()
    when = str(attempted_at or _dt.date.today().isoformat()).strip()
    if not sha or not run:
        raise SystemExit("[semgrep-rules] record needs --sha and --run-id — an attempt without "
                         "an attributed run is not evidence (issue #3321)")
    path = repo / SEMGREP_ATTEMPTS
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {"attempts": []}
    attempts = [a for a in existing.get("attempts", [])
                if not (a.get("attempted_at") == when and a.get("rules_sha") == sha)]
    attempts.append({"attempted_at": when, "rules_sha": sha, "run_id": run,
                     "disposition": disposition})
    attempts.sort(key=lambda a: (str(a.get("attempted_at") or ""), str(a.get("rules_sha") or "")))
    path.write_text(json.dumps({"attempts": attempts}, indent=2) + "\n", encoding="utf-8")
    print(f"[semgrep-rules] recorded {SEMGREP_ATTEMPTS}: {when} run {run} sha {sha[:12]} "
          f"disposition {disposition}")
    return SEMGREP_ATTEMPTS


def docs(repo: Path = REPO, run_id: str | None = None) -> list[str]:
    """Write the docs record for a pack already captured in digests.json (issue #3295).

    Returns the repo-relative paths written. The stem is the capture date, so a second
    capture on the same day updates the same note/row instead of leaving a stale row behind.
    """
    recorded = json.loads((repo / DIGESTS).read_text(encoding="utf-8"))
    sem = recorded.get("semgrep") or {}
    captured = str(sem.get("rules_captured_at") or "")
    sha = str(sem.get("rules_sha") or "")
    count = str(sem.get("rules_count") or "")
    if not captured or not sha or not count:
        raise SystemExit(
            "[semgrep-rules] docs needs rules_captured_at, rules_sha and rules_count — "
            "run `make semgrep-rules-refresh` first (issue #3295)"
        )
    stem = f"{captured}-semgrep-rules-refresh"
    note_rel = f"agent-wiki/{stem}.md"
    frag_rel = f"docs/changes.d/{stem}.md"
    run = run_id or os.environ.get("GITHUB_RUN_ID") or "manual"
    note_text = (
        f"# Semgrep rule-pack refresh — {captured} (issue #3295)\n\n"
        "`make semgrep-rules-refresh` re-resolved upstream `p/default` through the pinned "
        "scanner image and re-pinned the committed rules pack.\n\n"
        f"- `rules_captured_at`: {captured}\n"
        f"- `rules_sha`: {sha}\n"
        f"- `rules_count`: {count}\n"
        f"- refresh run: {run}\n\n"
        f"This note and its `docs/changes.d/{stem}.md` row are written in the same commit as "
        "`containers/scanners/digests.json` and `containers/scanners/semgrep/rules/default.yml`, "
        "so `make check-docs` sees the change record instead of rejecting the re-pin "
        "(`change->note`, issue #1123). The capture is also recorded in "
        f"`{SEMGREP_ATTEMPTS}`; `make check-security-scan` names an attempt whose pack never "
        "landed before the recency floor is reached (issue #3295).\n\n"
        "Refs: issue #2283 (rule freshness), issue #3295 (docs-complete re-pin). The scheduled "
        "workflow opens/updates the re-pin PR and never merges it.\n"
    )
    summary = (
        f"semgrep rule-pack refresh {captured}: re-pinned p/default "
        f"(rules_sha {sha[:12]}, {count} rules) with its agent-wiki note, docs/changes.d row "
        "and attempt record so the re-pin satisfies check-docs (issues #2283, #3295)"
    )
    frag_text = f"| {captured} | {summary} | [{stem}.md](agent-wiki/{stem}.md) | #2283, #3295 |\n"
    note = repo / note_rel
    frag = repo / frag_rel
    note.parent.mkdir(parents=True, exist_ok=True)
    frag.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(note_text, encoding="utf-8")
    frag.write_text(frag_text, encoding="utf-8")

    # One write path for both lanes (issue #3321): the independent `record` command and this
    # landing re-pin call the same writer, so every row has a run id and a disposition.
    record_attempt(repo, rules_sha=sha, run_id=run, attempted_at=captured, disposition="landed")
    print(f"[semgrep-rules] wrote {note_rel}, {frag_rel} (sha {sha[:12]}, rules {count}, run {run})")
    return [note_rel, frag_rel, SEMGREP_ATTEMPTS]


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("resolve", "fetch", "escape", "refresh", "docs", "record",
                                        "write"))
    ap.add_argument("--url", default=LIVE_URL)
    ap.add_argument("--image", default=None)
    ap.add_argument("--run-id", default="")
    ap.add_argument("--sha", default="")
    ap.add_argument("--at", default="")
    ap.add_argument("--disposition", default="unmerged")
    ap.add_argument("--repo", default=None)
    args = ap.parse_args(argv)
    if args.command == "resolve":
        resolve(args.image)
        return 0
    if args.command == "fetch":
        sys.stdout.write(fetch(args.url))
        return 0
    if args.command == "escape":
        sys.stdout.write(neutralise(sys.stdin.read()))
        return 0
    if args.command == "refresh":
        return refresh(args.url)
    if args.command == "docs":
        docs()
        return 0
    if args.command == "record":
        repo = Path(args.repo) if args.repo else REPO
        record_attempt(repo, rules_sha=args.sha, run_id=args.run_id,
                       attempted_at=args.at or None, disposition=args.disposition)
        return 0
    if args.command == "write":
        write(sys.stdin.read())
        return 0
    raise SystemExit("unknown command")


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

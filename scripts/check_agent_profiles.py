#!/usr/bin/env python3
"""Guard the host agents' behaviour tree (issue #791).

The bots' contracts live in `.hermes/skills/`, are preloaded with `hermes -s <name>` and are gated
by `scripts/check_agent_skills.py` (issue #577). The two **host** agents — `llgenie-planner` (the
orchestrator) and `llgenie-issse-implementer` (the implementer) — keep the same two kinds of file
(`SOUL.md`, `skills/<name>/SKILL.md`) but live outside version control, in
`~/.hermes/profiles/<profile>/`. An instruction that changes a credential-holding agent's behaviour
was therefore the one change in this repository nobody could diff or review.

This tree is that behaviour's home (`agents/<profile>/…`, one directory per profile, the layout
Hermes itself loads) and this gate is what keeps it honest:

* a profile listed in `agents/manifest.json` with no directory — nothing to sync, and nothing to
  review;
* a profile directory the manifest does not list — a tree nobody syncs and nobody gates;
* a profile with no `SOUL.md` — the role it runs under is missing;
* a skill whose frontmatter `name` disagrees with its directory — Hermes resolves a skill by the
  frontmatter name, so the profile would load nothing;
* a skill with no `---` frontmatter block, or an empty `description:` — invisible in the index;
* a skill whose body names a `references/<file>.md` that is not in the tree — a promised recipe
  that is missing after a sync;
* a `SKILL.md` past the skill writer's 100,000-character cap — `skill_manage` refuses every patch to
  it, so the versioned copy can only drift further from live behaviour and a tree->live sync would
  push the un-patchable body into the profile (issue #2084); the finding names the overflow AND the
  remedy (`references/`), because a bare character count teaches nothing;
* a secret-shaped value in any committed file of the tree — the whole point is that these are read
  by an agent that holds write credentials, so a key in here is a leak with a diff;
* a `SOUL.md` that stops stating a standing rule the manifest declares for that profile (the
  orchestrator must keep "never implement" and "never merge") — searched in the file's OWN VOICE,
  so a rule the SOUL merely quotes (an owner instruction it documents, a fenced sample, a
  blockquote of another lane's block) satisfies nothing (issue #922); a manifest that declares
  `never-merge` for no profile at all — the rule the issue exists to protect, deletable only in
  public — and a profile whose entry declares `rules: []`, reported `UNPROTECTED` because an entry
  that gates nothing must not read as an entry that passed;
* `state.db`, `sessions/`, `memories/`, `config.yaml` or `.env` in the tree — the profile's data is
  not behaviour, and it must never be committed;
* a file that exists ONLY in the live profile, with no counterpart in the tree (`absent-from-tree`) —
  the reverse of every comparison above, so a lane's unversioned reference file is named instead of
  being invisible (issue #1069). The two-way comparison is bounded to the surface the tree mirrors
  (`SOUL.md` and the skill directories the tree carries), because a live profile is a whole Hermes
  home whose data and bundled skill library are not that lane's behaviour;
* a whole live skill DIRECTORY with no tree counterpart at the same path (`absent-from-tree`, one
  finding per directory — issue #1086): five manifest lanes carry no `skills/` in the tree at all, so
  every skill they run under was invisible. What separates a lane's behaviour from the library Hermes
  installs into every profile is structural, never a name list: the records Hermes itself writes
  (`skills/.bundled_manifest`, `skills/.hub/lock.json`), the shared library the profiles are seeded
  from (`<hermes-home>/skills`, the sibling of the `profiles/` directory), and a symlink out of the
  profile. None of those is lane behaviour and none is reported.

Usage:
    python3 scripts/check_agent_profiles.py check    # exit 1 on any finding, 2 when the tree is unreadable
    python3 scripts/check_agent_profiles.py report   # print what the gate reads, always exit 0

Stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

#: The frontmatter reader is the same one the bots' gate uses: a skill is a skill (issue #577).
from check_agent_skills import frontmatter  # noqa: E402  (import after the path fix above)

REPO_ROOT = Path(__file__).resolve().parents[1]
AGENTS_DIR = Path("agents")
MANIFEST = "manifest.json"
SOUL = "SOUL.md"
SKILLS = "skills"
SKILL_FILE = "SKILL.md"

#: The standing rules a profile's `SOUL.md` must keep stating. The manifest names which apply to
#: which profile; a rule key that is not here is a manifest defect, not a silent pass.
STANDING_RULES = {
    "never-implement": re.compile(r"never\s+implement|do(?:es)?\s+not\s+implement", re.I),
    "never-merge": re.compile(r"never\s+merge", re.I),
}
#: Instruction text must use `$HOME`, never `/home/<user>` (issue #2145). A literal home directory
#: bakes one machine's account name into the versioned behaviour (a public repo) and is not portable
#: to a lane running on another host. `$HOME` is correct because every lane shells through bash.
#: The carve-out is deliberate and real: a context that does NOT run through bash — a systemd unit
#: (`ExecStart=`, `EnvironmentFile=`, `WorkingDirectory=`), a crontab line outside a shell, a
#: YAML/JSON value consumed by a program — must NOT use `$HOME` (nothing expands it there); those
#: keep an absolute path or the native form (`%h` in systemd). The tree's instruction surface only
#: (agents/**/*.md), never `scripts/*.py` (a Python literal needs a real path or pathlib.Path.home()).
HOME_LITERAL = re.compile(r"/home/(?![<>\s])([A-Za-z0-9])([A-Za-z0-9_.-]*)")

#: The tree's own instruction text may legitimately carry a literal when it is a placeholder for a
#: config/skill the READER must edit (`/home/<user>`, `/home/user`), or a documented, verifiable
#: carve-out (`/home/agent` in a container's Dockerfile = the container user's home, not the host's;
#: systemd `%h` units are named, not matched). This is the allow-list the gate reads; a literal that
#: names an actual account is not allowed. Exact `{home-path} == allowed` (an allowed word never
#: blanks a longer, real username), deliberately narrow.
HOME_LITERAL_ALLOWED = ("<", "user", "agent", "root", "node", "app")

#: The one rule every manifest must keep for at least one profile: the orchestrator is the agent
#: that can dispatch a merge, and the rule was once a file nobody diffed.
REQUIRED_RULE = "never-merge"

#: A SOUL is read for what it INSTRUCTS, not for every string it contains (issue #922). A rule the
#: file merely quotes — an owner instruction it documents, a fenced sample, a blockquote of another
#: lane's block — is not a rule the agent runs under, and must not satisfy the gate for the rule it
#: quotes. These are the three shapes a quotation takes in this tree, each measured against all seven
#: committed SOULs before the strip was chosen: no legitimate statement lives in any of them.
FENCED_BLOCK = re.compile(r"^```.*?^```", re.M | re.S)
QUOTED_LINE = re.compile(r"^[ \t]*>.*$", re.M)
QUOTED_SPAN = re.compile(r'"[^"]*"', re.S)
#: Single quotes are deliberately NOT a quotation marker: `owner's` opens a span that would swallow
#: the rest of the sentence, and a stripper that deletes a legitimately stated rule is worse than the
#: bug it fixes (the same reason the imperative-form and exact-heading candidates were rejected:
#: `**Never merge, …**` and `**You never merge, …**` are both correct statements, and seven SOULs do
#: not share one heading).
#: The canonical fleet block, committed ONCE in `agents/standing-rules.md` so the same text can be compared
#: across profiles instead of trusted. A profile's SOUL must state it verbatim: thirteen paraphrases of one
#: rule is thirteen chances for it to stop being the rule (issue #873, acceptance criterion 1).
FLEET_BLOCK = "standing-rules.md"
FLEET_HEADING = "## Standing rules (fleet, learned 2026-10-28)"
#: The retired arming rule — "Arm auto-merge at PR creation" — that #873/super seeded with rule 16
#: (arm when DONE, and only on a base of `main`). A SOUL stating the retired bullet contradicts rule 16
#: (arming at creation is the wrong trigger, and a non-`main` base is exactly the stacked-arm hazard
#: #954 measured). The gate never treated it as a defect because it is not a canonical title and not a
#: duplicate — it sat invisible (measured: pr-reviever carries it once, `findings()` silent). It is report
#: debt like a duplicate: the removal is a protected SOUL write the owner routes.
RETIRED_ARM_RULE = "Arm auto-merge at PR creation"
#: Profiles whose block is not yet verbatim, each with a dated reason and the vehicle that owns the fix.
#: An exemption is legitimate only while it still describes a real gap: once the profile gains the block,
#: the entry is reported STALE and must be deleted, so the list cannot quietly become a permanent amnesty.
FLEET_EXEMPTIONS = "fleet-block-exemptions.json"


#: A profile's data — memory, sessions, credentials — is not behaviour and is never committed.
FORBIDDEN_NAMES = {"state.db", "config.yaml", ".env", "auth.lock"}
FORBIDDEN_DIRS = {"memories", "sessions", "logs", "home", "cron"}
#: `agents/rules/` holds the rule files AGENTS.md links (issue #6204). It is shared instruction text,
#: not a profile: nothing syncs it to a host and no SOUL belongs to it, so the manifest cannot list it
#: and `profile-unlisted` must not read it as an un-audited profile directory.
RULES_DIR = "rules"

#: Credential SHAPES, never a name: a token that reaches this tree is a leak with a diff.
SECRET_PATTERNS = (
    ("github-token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}")),
    ("github-pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}")),
    ("hf-token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("api-key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}")),
    ("slack-token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("aws-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
)
#: A skill body may point at a recipe it expects beside itself.
REFERENCE_RE = re.compile(r"references/[A-Za-z0-9._-]+\.md")
#: The skill writer's hard cap on ONE `SKILL.md`. Hermes `skill_manage` refuses a save past it and rolls
#: the WHOLE batch back, so an over-limit skill is un-patchable: the versioned copy can only drift further
#: from live behaviour, every correction has to be made live (unreviewable), and the tree->live sync turns
#: destructive because it would write the un-patchable body into the profile (issue #2084). The remedy is
#: `references/`, never a raised cap — so the finding names it.
SKILL_MAX_CHARS = 100_000
#: Over-limit skills recorded as a DATED decision (file -> {reason, issue, date}) while each one's own slimming
#: issue is open (issue #2114). An exemption is never a pass: the gate still refuses any NEW over-limit
#: `SKILL.md`, every exempted file is printed as a note, and an entry whose file is back under the cap (or gone)
#: is STALE and must be deleted — otherwise an expired exemption is indistinguishable from a silent green.
SKILL_SIZE_EXCEPTIONS = Path("tests") / "fixtures" / "skill-size-exceptions.json"

#: Every finding key the gate can emit. `--only` accepts any subset of these; a caller that names a key
#: not listed here has broken the invocation and gets the list back (exit 2), instead of a silent
#: "compared and nothing matched" that would read as a clean gate.
KNOWN_KEYS = frozenset({
    "agents-dir", "manifest-missing", "manifest-invalid", "manifest-empty", "manifest-entry",
    "manifest-rule-unknown", "manifest-rule", "profile-directory", "soul-missing",
    "standing-rule-quoted", "standing-rule", "skill-frontmatter", "skill-name", "skill-description",
    "skill-reference-missing", "skill-size", "skill-size-exemptions", "skill-size-exemption-stale",
    "forbidden-path", "profile-unlisted", "secret", "unreadable", "home-path-literal",
    "live-longer", "live-lines-missing", "unreadable-live-file", "live-edited-not-tree",
    "absent-from-tree", "fleet-block-drift", "fleet-block-source", "fleet-exemption-unknown",
    "fleet-exemption-stale", "fleet-exemptions",
})


def read_manifest(agents: Path) -> tuple[list[dict], list[dict]]:
    """The manifest's profiles as `[{name, rules}]`, plus every finding the manifest itself carries."""
    items: list[dict] = []
    path = agents / MANIFEST
    where = f"{agents.name}/{MANIFEST}"
    if not path.is_file():
        items.append({
            "key": "manifest-missing",
            "where": where,
            "detail": "no manifest — nothing says which profiles this tree is the source of truth "
                      "for, so the gate would pass vacuously",
        })
        return [], items
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        items.append({"key": "manifest-invalid", "where": where, "detail": f"unreadable JSON: {exc}"})
        return [], items

    raw = data.get("profiles") if isinstance(data, dict) else data
    if not isinstance(raw, list) or not raw:
        items.append({
            "key": "manifest-empty",
            "where": where,
            "detail": "`profiles` is missing or empty — a manifest that lists nothing gates nothing",
        })
        return [], items

    profiles: list[dict] = []
    for entry in raw:
        if isinstance(entry, str):
            name, rules = entry, []
        elif isinstance(entry, dict) and isinstance(entry.get("name"), str) and entry["name"].strip():
            name = entry["name"]
            rules = entry.get("rules") or []
        else:
            items.append({
                "key": "manifest-entry",
                "where": where,
                "detail": f"{entry!r} is neither a profile name nor an object with a `name`",
            })
            continue
        if not isinstance(rules, list) or not all(isinstance(rule, str) for rule in rules):
            items.append({
                "key": "manifest-entry",
                "where": where,
                "detail": f"{name}: `rules` must be a list of rule names",
            })
            rules = []
        for rule in rules:
            if rule not in STANDING_RULES:
                items.append({
                    "key": "manifest-rule-unknown",
                    "where": where,
                    "detail": f"{name} declares the rule {rule!r}, which this gate does not know "
                              f"(known: {', '.join(sorted(STANDING_RULES))}) — a misspelt rule is a "
                              "rule nobody enforces",
                })
        profiles.append({"name": name, "rules": [rule for rule in rules if rule in STANDING_RULES]})
    return profiles, items


def profiles_from_manifest(agents: Path) -> list[dict]:
    """Just the profiles, for the sync target (one manifest reader, never two)."""
    profiles, _ = read_manifest(agents)
    return profiles


def stated_text(text: str) -> str:
    """The SOUL's own voice: fenced blocks, blockquote lines and `"…"` spans removed (issue #922).

    A standing rule must be STATED, not merely mentioned: a lane that documents the owner's
    instruction it overrides ("Never merge PRs …") quotes the rule without being put under a new one,
    and that quotation must not keep the gate green while the actual statement is deleted. Quotations
    are removed here and the rule is matched against what remains, so the two cases cannot be
    confused. Every committed SOUL was measured against this strip: each one that states a rule keeps
    stating it afterwards, and #921's architect SOUL (statement on one line, quote on another) keeps
    its statement while losing its quote.
    """
    without_fences = FENCED_BLOCK.sub("\n", text)
    without_quoted_lines = QUOTED_LINE.sub("", without_fences)
    return QUOTED_SPAN.sub("", without_quoted_lines)


def unprotected(profiles: list[dict]) -> list[str]:
    """Profiles whose manifest entry declares no rule: nothing in their SOUL is gated (issue #922).

    `rules: []` is not "no rules to check" — it is "this profile's rules are unenforced". It is
    reported, never failed: five of the seven committed profiles legitimately declare none yet, and a
    gate that is red for a reason nobody can act on is a gate that gets filtered.
    """
    return [profile["name"] for profile in profiles if not profile["rules"]]


def _text_files(profile: Path) -> list[Path]:
    """Every committed file of a profile, in a stable order."""
    return sorted(p for p in profile.rglob("*") if p.is_file())


def _secret_findings(path: Path, root: Path, key: str = "secret") -> list[dict]:
    """The credential shapes a file carries (the file is never printed, only its path)."""
    items: list[dict] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return [{"key": "unreadable", "where": str(path.relative_to(root)), "detail": str(exc)}]
    for name, pattern in SECRET_PATTERNS:
        match = pattern.search(text)
        if match:
            items.append({
                "key": key,
                "where": str(path.relative_to(root)),
                "detail": f"carries a {name} value (`{match.group(0)[:6]}…`) — these files are read "
                          "by an agent that holds write credentials; name the environment variable, "
                          "never paste the value",
            })
    return items


def skill_size_exceptions(root: Path) -> tuple[dict[str, dict], list[dict]]:
    """The dated over-limit exemptions, plus every finding the RECORD itself carries.

    A missing record is not a finding — the ordinary state is no exemption at all. An unreadable one, or an
    entry with no `reason`/`issue`/`date`, is: an exemption with no decision behind it and no tracking issue is
    an omission wearing a decision's clothes, and the next reader cannot tell whether it was ever reviewed.
    """
    path = root / SKILL_SIZE_EXCEPTIONS
    where = SKILL_SIZE_EXCEPTIONS.as_posix()
    if not path.is_file():
        return {}, []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {}, [{"key": "skill-size-exemptions", "where": where, "detail": f"unreadable JSON: {exc}"}]
    raw = data.get("files") if isinstance(data, dict) else None
    if not isinstance(raw, dict):
        return {}, [{
            "key": "skill-size-exemptions",
            "where": where,
            "detail": "no `files` object — a record that names nothing cannot be read as a decision",
        }]
    items: list[dict] = []
    for rel, entry in raw.items():
        missing = [k for k in ("reason", "issue", "date") if not isinstance(entry, dict) or not entry.get(k)]
        if missing:
            items.append({
                "key": "skill-size-exemptions",
                "where": where,
                "detail": f"`{rel}` carries no {'/'.join(missing)} — an exemption must name why it exists and "
                          "which issue removes it",
            })
    return raw, items


def _stale_exemption_findings(root: Path, exempt: dict[str, dict]) -> list[dict]:
    """Exemptions that no longer describe anything: the file is under the cap again, or it is gone.

    An entry that the fix has overtaken is indistinguishable from a silent pass, so it is a finding and the
    remedy is deletion — the gate must not keep an allowance for a defect that no longer exists.
    """
    where = SKILL_SIZE_EXCEPTIONS.as_posix()
    items: list[dict] = []
    for rel in sorted(exempt):
        path = root / rel
        try:
            size = len(path.read_text(encoding="utf-8"))
        except OSError:
            items.append({
                "key": "skill-size-exemption-stale",
                "where": where,
                "detail": f"`{rel}` is exempted but the file is gone — delete the entry",
            })
            continue
        if size <= SKILL_MAX_CHARS:
            items.append({
                "key": "skill-size-exemption-stale",
                "where": where,
                "detail": f"`{rel}` is {size:,} characters, under the {SKILL_MAX_CHARS:,} limit — the exemption "
                          "expired; delete the entry so an allowed defect is not kept alive after its fix",
            })
    return items


def _skill_findings(skill_dir: Path, root: Path, exempt: frozenset[str] = frozenset()) -> list[dict]:
    """One skill's frontmatter, sections, reference links and body size."""
    items: list[dict] = []
    path = skill_dir / SKILL_FILE
    where = str(path.relative_to(root))
    meta = frontmatter(path)
    if meta is None:
        items.append({
            "key": "skill-frontmatter",
            "where": where,
            "detail": "no `---` frontmatter block, so Hermes cannot index the skill (it needs "
                      "`name:` and `description:`)",
        })
    else:
        if meta.get("name", "") != skill_dir.name:
            items.append({
                "key": "skill-name",
                "where": where,
                "detail": f"frontmatter name is {meta.get('name')!r} but the directory is "
                          f"{skill_dir.name!r}; Hermes resolves a skill by its frontmatter name, so "
                          f"the profile would load `{meta.get('name')}` and find nothing",
            })
        if not meta.get("description", "").strip():
            items.append({
                "key": "skill-description",
                "where": where,
                "detail": "empty `description:` — that is the line the agent's skill index shows",
            })
    body = path.read_text(encoding="utf-8")
    size = len(body)
    if size > SKILL_MAX_CHARS and where not in exempt:
        items.append({
            "key": "skill-size",
            "where": where,
            "detail": f"is {size:,} characters ({path.stat().st_size:,} bytes), "
                      f"{size - SKILL_MAX_CHARS:,} over the {SKILL_MAX_CHARS:,}-character skill-writer "
                      "limit — `skill_manage` refuses every patch to this file and rolls the whole batch "
                      "back, so the versioned copy can only drift further from live behaviour and a "
                      "tree->live sync would push the un-patchable body into the profile; move sections "
                      "into `references/` (linked from this file) until it fits, never raise the cap",
        })
    for reference in sorted(set(REFERENCE_RE.findall(body))):
        if not (skill_dir / reference).is_file():
            items.append({
                "key": "skill-reference-missing",
                "where": where,
                "detail": f"names `{reference}`, which is not in the tree — a sync would leave the "
                          "profile with a rule that points at a file it does not have",
            })
    return items


def holds_a_profile(base: Path) -> bool:
    """True when `base` is a directory holding at least one `<name>/SOUL.md` — a probe that cannot crash.

    #923's shape test walks the base, and "unreadable" is not among the errors pathlib swallows on
    this Python (EACCES propagates from `is_file`/`is_dir`/`iterdir`, measured on 3.11). So a typo
    like `HERMES_PROFILE_HOME=/nonexistent-home` resolved to `/`, the walk hit `/boot/SOUL.md`, and
    the whole gate aborted with a PermissionError — NOTHING checked, on the exact probe meant to
    decide a calm skip. An entry that cannot be READ is not a profile; it is an answer, not a fault.
    """
    try:
        # A mode-111 directory is walkable but NOT listable by anyone who is not root. The test image
        # runs as root, which bypasses mode bits, so `iterdir()` alone calls an unlistable base
        # answerable and the loud skip never fires (#3447). Judge listability by the directory's
        # OWN read bits before asking the filesystem: no read bit means the base cannot answer,
        # regardless of the uid this check happens to run under.
        mode = base.stat().st_mode
        if not stat.S_ISDIR(mode) or not (mode & (stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)):
            return False
        candidates = sorted(base.iterdir())
    except OSError:
        return False  # an unlistable base cannot answer the question: take the skip path
    for d in candidates:
        try:
            if d.is_dir() and (d / "SOUL.md").is_file():
                return True
        except OSError:
            continue  # an unreadable candidate is not a profile; keep looking
    return False


def live_root_info() -> tuple[Path | None, str]:
    """(the profiles directory or None, where that path came from) — the two env vars mean DIFFERENT things.

    `agent_profile_sync.py` takes `HERMES_PROFILE_HOME` — **one profile's** home, e.g.
    `~/.hermes/profiles/llgenie-planner`. This gate needs the **parent** of that, the directory holding
    every profile. Accepting the singular name without that distinction would send the gate looking for
    `<a profile>/<lane>/SOUL.md`, find nothing, and report a green with the comparison skipped — the exact
    failure the audible skip exists to prevent, reintroduced through a variable name.
    """
    plural = os.environ.get("HERMES_PROFILES_HOME")
    singular = os.environ.get("HERMES_PROFILE_HOME")
    if plural:
        base, source = Path(plural).expanduser(), f"$HERMES_PROFILES_HOME {Path(plural).expanduser()}"
    elif singular:
        # The parent of anything exists — a typo, a bare filename, `/nonexistent-home` all have one —
        # so taking `.parent` unconditionally reported OK with no caveat while comparing nothing.
        resolved = Path(singular).expanduser().parent
        base, source = resolved, f"$HERMES_PROFILE_HOME (its parent directory {resolved})"
    else:
        base, source = Path.home() / ".hermes" / "profiles", "~/.hermes/profiles"
    # A profiles home HOLDS profiles. `exists()` is not the test: a directory that contains no
    # `<name>/SOUL.md` cannot answer the question, and must take the skip path with its caveat.
    # A rejected *provided* base is named in `source` too (#923 AC4): the reader must see which
    # directory was rejected, not just which variable was set.
    return (base if holds_a_profile(base) else None), source


def live_root(root: Path = REPO_ROOT) -> Path | None:
    """Where the host profiles live, or None when this checkout is not on a machine that has them.

    CI has no `~/.hermes/profiles/`, so the invariant is checked where it can be: on the host that holds
    the live rulebooks. A tree-only checkout skips it rather than failing, which keeps the gate honest
    about what it can see instead of pretending the comparison happened.
    """
    return live_root_info()[0]


def _iso(ts: float) -> str:
    """A UTC stamp a reader can compare against their own run (#924)."""
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


#: #968 moved the stamp into this module so `agent_profile_sync.py` imports it; keep the older name as an
#: alias of the one canonical formatter (issue #924).
_stamp = _iso


#: When this process started. A live file edited after this moment changed *during* the check, which makes
#: the comparison a snapshot rather than a verdict (issue #924).
_STARTED = time.time()


def run_stamp() -> str:
    """This run's start as a UTC ISO stamp (issue #2972).

    Every live-comparison finding and the OK comparison line name this stamp, so a reader can
    date the verdict against their own re-read of the live file and tell a stale finding from a
    live one BEFORE acting on it.
    """
    return _iso(_STARTED)


def snapshot_caveat(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR,
                    live: Path | None = None, started: float | None = None) -> str | None:
    """The line that says the live reference moved while we were reading it, or None.

    The live profile is not frozen: another lane rewrites it mid-review, so a `FAIL live-longer` can become
    `OK` with the tree byte-identical — measured on #919 (tree 22,175 b; live 24,791 b then 21,349 b minutes
    later). The gate cannot make a moving target stand still; what it can do is stop implying it compared
    against a still one (issue #924).
    """
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    base = live if live is not None else live_root(root)
    moment = _STARTED if started is None else started
    if base is None or not agents.is_dir():
        return None
    profiles, _ = read_manifest(agents)
    moved: list[str] = []
    for profile in profiles:
        live_profile = base / profile["name"]
        tree_profile = agents / profile["name"]
        if not live_profile.is_dir() or not tree_profile.is_dir():
            continue
        for path in sorted(tree_profile.rglob("*")):
            if not path.is_file():
                continue
            counterpart = live_profile / path.relative_to(tree_profile)
            if not counterpart.is_file():
                continue
            mtime = counterpart.stat().st_mtime
            if mtime >= moment:
                moved.append(f"{profile['name']}/{path.relative_to(tree_profile)} "
                             f"(live mtime {_iso(mtime)})")
    if not moved:
        return None
    return ("the live reference changed WHILE this check was reading it: "
            + ", ".join(moved[:3])
            + (" …" if len(moved) > 3 else "")
            + " — this comparison is a SNAPSHOT of a moving file; re-run to confirm")


def comparison_stats(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR,
                     live: Path | None = None) -> str | None:
    """What the live comparison actually read: pair count, live mtime range, and the run start (#2972).

    A green OK line is a verdict against a moving live reference too. Without this stamp neither
    green nor red can be dated against a later reader's own re-read, and a green re-run minutes
    later hides whether anything moved (issue #2972). Returns None when the comparison compared
    nothing — the audible SKIPPED line already states that explicitly.
    """
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    base = live if live is not None else live_root(root)
    if base is None or not agents.is_dir():
        return None
    profiles, _ = read_manifest(agents)
    mtimes: list[float] = []
    for profile in profiles:
        live_profile = base / profile["name"]
        tree_profile = agents / profile["name"]
        if not live_profile.is_dir() or not tree_profile.is_dir():
            continue
        for path in sorted(tree_profile.rglob("*")):
            if not path.is_file() or _is_binary_path(path):
                continue
            counterpart = live_profile / path.relative_to(tree_profile)
            if not counterpart.is_file() or _is_binary_path(counterpart):
                continue
            mtimes.append(live_snapshot(counterpart)[2])
    if not mtimes:
        return None
    n, manifest = snapshot_manifest()
    return (f"{len(mtimes)} live/tree file pair(s), live mtimes {_iso(min(mtimes))} -> "
            f"{_iso(max(mtimes))}, run started {run_stamp()}, snapshot manifest {n} file(s) "
            f"digest {manifest[:12]}")


def source_time(agents: Path, name: str, path: Path) -> float:
    """When the tree copy was COMMITTED — not its mtime, which a fresh clone resets to now.

    A clone sets every file's mtime to checkout time, so an mtime comparison would say the tree is newer
    than any live file and quietly disarm this guard on exactly the checkout that runs it. The commit
    that last touched the path is the stable answer; an untracked fixture file falls back to its mtime.
    """
    rel = path.relative_to(agents.parent).as_posix()
    try:
        out = subprocess.run(["git", "-C", str(agents.parent), "log", "-1", "--format=%ct", "--", rel],  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                             capture_output=True, text=True, timeout=20, check=False)
        if out.returncode == 0 and out.stdout.strip():
            return float(out.stdout.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        pass
    return path.stat().st_mtime


def live_edited_findings(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR,
                         live: Path | None = None) -> list[dict]:
    """Every live file EDITED AFTER its tree copy was committed — a hand written edit, named.

    The sync is one-way: `make sync-agent-profile` copies the tree INTO the live profile, never the
    reverse. So a live file whose mtime is NEWER than the tree copy's source commit, and whose content
    differs, is not drift to re-take: it is the lane's own unversioned edit, and overwriting it with the
    tree — or silently re-copying it into the tree — would launder an edit nobody reviewed (issue #968).
    The finding names the profile, both sizes and the remedy, so the change stays an issue+PR under
    `agents/<profile>/` and the gate reports the drift instead of chasing it.
    """
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    base = live if live is not None else live_root(root)
    if base is None or not agents.is_dir():
        return []
    profiles, _ = read_manifest(agents)
    items: list[dict] = []
    for profile in profiles:
        name = profile["name"]
        live_profile = base / name
        if not live_profile.is_dir():
            continue
        tree_profile = agents / name
        for path in sorted(tree_profile.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(tree_profile)
            counterpart = live_profile / rel
            if not counterpart.is_file():
                continue
            # The harm is a live-only edit: content differs AND the live file is newer than when the
            # tree copy was committed. Either alone is not it — an identical file writes nothing, and
            # a newer file without a content difference has nothing to reconcile. Both sides are the
            # SNAPSHOT's sides: the live content, size and mtime come from one read (#2979).
            snap = live_snapshot(counterpart)
            if path.read_bytes() == snap[0]:
                continue
            tree, there = path.stat().st_size, snap[1]
            src, live_mtime = source_time(agents, name, path), snap[2]
            if live_mtime <= src + 1:  # same second of slack as the sync's own moving-reference guard
                continue
            items.append({
                "key": "live-edited-not-tree",
                "where": f"{tree_profile.name}/{rel}",
                "detail": f"the LIVE profile was edited at {_iso(live_mtime)}, AFTER the tree copy was "
                          f"committed at {_iso(src)} — the tree has {tree} b, the live profile has "
                          f"{there} b ({snap_tag(counterpart)}). Sync is one-way (tree → live), so this edit exists only in the "
                          f"live profile: commit it via an issue+PR under agents/{name}/, then "
                          f"`make sync-agent-profile PROFILE={name}` clears it. Do not re-take the "
                          f"live file into the tree.",
            })
    return items


_SKIP_SUFFIXES = (".pyc", ".pyo")
_SKIP_DIRS = ("__pycache__",)


def _is_binary_path(path: Path) -> bool:
    """Bytecode and cache artefacts are compared by nothing and decoded by nobody (issue #1134)."""
    return path.suffix in _SKIP_SUFFIXES or any(part in _SKIP_DIRS for part in path.parts)


#: One snapshot per run (#2979): every compared live file is read ONCE and its size, mtime and
#: content digest are fixed for the rest of the walk. The live profiles home is not frozen — another
#: lane rewrites it while this gate is reading it — so a finding must report the bytes the run
#: actually saw, and every consumer of the same file must see the same ones. The digest is what
#: `make profile-drift` names in the finding and on the OK line; a reader can re-check it later.
_SNAPSHOT: "dict[Path, tuple[bytes, int, float, str]]" = {}


def live_snapshot(path: Path) -> tuple[bytes, int, float, str]:
    """The file as this run saw it: (content, size, mtime, sha256) — first read wins.

    A file rewritten after its first read cannot change a finding: every later access — size,
    mtime, line-set, content compare — consumes this record, never a fresh `stat()` or re-read
    (issue #2979, the Not-covered half of #2972).
    """
    rec = _SNAPSHOT.get(path)
    if rec is None:
        data = path.read_bytes()
        rec = (data, len(data), path.stat().st_mtime, hashlib.sha256(data).hexdigest())
        _SNAPSHOT[path] = rec
    return rec


def snap_tag(path: Path) -> str:
    """The finding-facing identity of the snapshot behind a live number."""
    return f"live snapshot {live_snapshot(path)[3][:12]}"


def snapshot_manifest() -> "tuple[int, str]":
    """(file count, manifest digest) over every snapshot this run took — what the OK line names."""
    digest = hashlib.sha256(
        "\n".join(f"{p}:{rec[3]}" for p, rec in sorted(_SNAPSHOT.items())).encode("utf-8")
    ).hexdigest()
    return len(_SNAPSHOT), digest


def _snap_lines(path: Path) -> "set[str] | None":
    """The snapshot's non-blank lines, or None when the snapshot bytes cannot be decoded.

    Decodes the SNAPSHOT bytes, not a fresh read: the line-set compare must see the same bytes the
    size in the same finding came from (issue #2979).
    """
    try:
        return {ln.strip() for ln in live_snapshot(path)[0].decode("utf-8").splitlines()
                if ln.strip()}
    except UnicodeDecodeError:
        return None


def _text_lines(path: Path) -> "set[str] | None":
    """The file's non-blank lines, or None when it cannot be decoded.

    Returning None rather than raising is the point: an exception here aborts the whole gate, and an
    aborted gate prints no FAIL, so every caller reads it as clean (issue #1134).
    """
    try:
        return {ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()}
    except (UnicodeDecodeError, OSError):
        return None


def shrink_findings(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR,
                    live: Path | None = None) -> list[dict]:
    """Every live rulebook LONGER than its in-tree copy — the truncated seed, caught before a sync.

    This is the direction that loses a rule silently: `sync` copies the tree over the profile, so a
    tree file that is a prefix of the live one replaces it and every gate stays green (issue #791).
    """
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    base = live if live is not None else live_root(root)
    if base is None or not agents.is_dir():
        return []
    profiles, _ = read_manifest(agents)
    items: list[dict] = []
    for profile in profiles:
        live_profile = base / profile["name"]
        if not live_profile.is_dir():
            continue
        tree_profile = agents / profile["name"]
        for path in sorted(tree_profile.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(tree_profile)
            counterpart = live_profile / rel
            if not counterpart.is_file():
                continue
            if _is_binary_path(path) or _is_binary_path(counterpart):
                continue
            tree, there = path.stat().st_size, live_snapshot(counterpart)[1]
            # CONTENT decides, and size is only context. A live file can be bigger because it repeats a
            # block (measured: five SOULs carried the canonical fleet block twice after an append), and a
            # size test calls that a truncated seed when the tree carries every live rule already. The
            # question that matters is the one `sync` asks: would a copy delete a line the live file has?
            tree_lines = _text_lines(path)
            live_lines = _snap_lines(counterpart)
            if tree_lines is None or live_lines is None:
                # Reported, never raised: an exception aborts the gate and prints no FAIL, which every
                # caller reads as clean (issue #1134).
                bad = path if tree_lines is None else counterpart
                items.append({
                    "key": "unreadable-live-file",
                    "where": f"{tree_profile.name}/{rel}",
                    "detail": f"{bad.name} is not valid UTF-8, so this pair was NOT compared — "
                              f"report it rather than aborting the gate (issue #1134)",
                })
                continue
            missing = live_lines - tree_lines
            if missing and there > tree:
                items.append({
                    "key": "live-longer",
                    "where": f"{tree_profile.name}/{rel}",
                    "detail": f"the tree has {tree} b, the live profile has {there} b "
                              f"(live mtime {_iso(live_snapshot(counterpart)[2])}, "
                              f"{snap_tag(counterpart)}, this check ran at "
                              f"{run_stamp()} — date the finding against those stamps, #2972) and carries "
                              f"{len(missing)} line(s) the tree lacks — the seed is a prefix of the "
                              f"rulebook, so `make sync-agent-profile` would replace {there} bytes with "
                              f"{tree} and no gate would notice (issue #791). First: "
                              f"{sorted(missing)[0][:80]!r}",
                })
                continue
            if missing:
                items.append({
                    "key": "live-lines-missing",
                    "where": f"{tree_profile.name}/{rel}",
                    "detail": f"the tree copy carries {len(missing)} line(s) the live profile has, "
                              f"although it is {tree} b against {there} b (live mtime "
                              f"{_iso(live_snapshot(counterpart)[2])}, {snap_tag(counterpart)}, "
                              f"this check ran at {run_stamp()}, "
                              f"#2972) — size says nothing here, and a "
                              f"sync would delete rulebook that exists only live (issue #791). First: "
                              f"{sorted(missing)[0][:90]!r}",
                })
    return items


def _bookkeeping(rel: Path) -> bool:
    """Hermes's own bookkeeping beside a skill, never behaviour: hidden files and bytecode caches.

    A live profile is a working directory — the agent tooling writes `.DS_Store`, `.curator_*` and
    `__pycache__/` without anyone choosing to. Reporting those would red the gate on its own scratch
    files and teach the reader to ignore the key (issue #1069). A hidden DIRECTORY is bookkeeping too:
    `.archive/` holds the skills the curator retired, and `.hub/` holds the installer's own records.
    """
    return rel.name == "__pycache__" or any(part.startswith(".") or part == "__pycache__"
                                            for part in rel.parts)


#: What Hermes ITSELF records as installed in a profile's `skills/` — the bundle it ships
#: (`<skill>:<hash>` lines) and the hub packages it fetched (`installed` in its lock file). A skill
#: either record names is the library, never this lane's behaviour (issue #1086).
BUNDLED_MANIFEST = ".bundled_manifest"
HUB_LOCK = (".hub", "lock.json")


def installed_library_names(skills_root: Path) -> "set[str]":
    """The skill names Hermes's own install records name for this profile (bundle + hub)."""
    names: "set[str]" = set()
    manifest = skills_root / BUNDLED_MANIFEST
    if manifest.is_file():
        try:
            text = manifest.read_text(encoding="utf-8", errors="replace")
        except OSError:
            text = ""
        for line in text.splitlines():
            name = line.split(":", 1)[0].strip()
            if name:
                names.add(name)
    lock = skills_root.joinpath(*HUB_LOCK)
    if lock.is_file():
        try:
            data = json.loads(lock.read_text(encoding="utf-8", errors="replace"))
        except (OSError, json.JSONDecodeError):
            data = {}
        installed = data.get("installed") if isinstance(data, dict) else None
        if isinstance(installed, dict):
            names.update(name for name in installed if isinstance(name, str))
    return names


def shared_library(live: "Path | None") -> "Path | None":
    """The skill library every profile under *live* is seeded from, or None when this host has none.

    `live` is the **profiles** directory (`~/.hermes/profiles`); the library is the Hermes home's own
    `skills/`, its sibling (`~/.hermes/skills`) — Hermes copies it into each profile it creates, next
    to the bundle it ships. That is the structural answer to "which live skill is the lane's own
    behaviour": everything in the library, the bundle and the hub belongs to the machine, and only a
    skill that exists in the library in neither form is the lane's. Measured at `d5fb875c`: 116 live
    skills per lane profile, 59 in the bundle, 12 in the hub lock, 116 in the shared library — the
    library covers every one of them, and each lane's own skills are the remainder.
    """
    if live is None:
        return None
    library = live.parent / SKILLS
    return library if library.is_dir() else None


def _skill_dirs(skills_root: Path) -> "list[Path]":
    """Every skill directory under a `skills/` root — a directory carrying a `SKILL.md`, at any depth.

    A `skills/` root holds two kinds of directory: the skill itself (`skills/<skill>/SKILL.md`) and
    Hermes's category (`skills/software-development/<skill>/SKILL.md`). Only the directory carrying a
    `SKILL.md` is a skill. Treating a category as one made the reverse direction walk a whole live
    category and report the shared library inside it — measured at `d5fb875c`: 52 false
    `absent-from-tree` findings under `llgenie-pr-reviever/skills/software-development/`, which buried
    the real ones. The mirror rule is the sync's own: the same relative path on both sides
    (`agent_profile_sync.py` writes `dest / rel`).
    """
    if not skills_root.is_dir():
        return []
    return sorted({p.parent for p in skills_root.rglob(SKILL_FILE) if not p.parent.is_symlink()})


def absent_from_tree_findings(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR,
                              live: Path | None = None) -> list[dict]:
    """Every LIVE file with no tree counterpart — behaviour that exists only on the host (issue #1069).

    This is the reverse of every other comparison here. Those walk `tree_profile.rglob("*")` and ask
    whether the live file differs; a live file the tree has never held was invisible, so a lane could
    carry whole unversioned reference files and the gate stayed green. Measured at `ac12cae9`:
    `agents/llgenie-planner/skills/llgenie-bot-orchestration/` has 12 files and its live mirror 33 —
    21 live-only paths the gate never named.

    **The surface is bounded on purpose.** A live profile directory is a whole Hermes home: its
    `state.db`, `sessions/`, `memories/`, `cron/`, `logs/`, `.curator_backups/`, `worker-outboxes/`,
    plus the shared skill library Hermes bundles into every profile (4,804 files for the planner at
    `ac12cae9`). None of that is lane behaviour, and reporting it would drown the real findings in
    noise. So only what the tree is the source of truth for is compared: `SOUL.md`, the files of each
    skill directory the TREE carries (mirrored at the same relative path), and — since issue #1086 —
    a whole live skill directory whose path the tree does not carry, once it is known to be the
    lane's own behaviour rather than library (see `shared_library()` / `installed_library_names()`).

    The content of a live file is snapshotted only as a sha256 digest (#2979) — what is printed is
    the path, the snapshot size and the digest, never the content. A live profile holds credentials,
    and this gate prints to a console.
    """
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    base = live if live is not None else live_root(root)
    if base is None or not agents.is_dir():
        return []
    profiles, _ = read_manifest(agents)
    library = shared_library(base)
    items: list[dict] = []
    for profile in profiles:
        name = profile["name"]
        live_profile, tree_profile = base / name, agents / name
        # `absent-live` is the already-handled condition (no profile on this host) and must stay a
        # different one: a lane the machine does not run has no files to be absent from the tree.
        if not live_profile.is_dir() or not tree_profile.is_dir():
            continue
        soul_live = live_profile / SOUL
        if soul_live.is_file() and not (tree_profile / SOUL).is_file():
            items.append({
                "key": "absent-from-tree",
                "where": f"{name}/{SOUL}",
                "detail": f"exists ONLY in the live profile ({live_snapshot(soul_live)[1]} b, "
                          f"{snap_tag(soul_live)}) — the tree "
                          f"carries no SOUL.md for this lane, so the role it runs under is unversioned: "
                          f"commit it via an issue+PR under agents/{name}/ (issue #1060)",
            })
        skills_dir = tree_profile / SKILLS
        tree_skills = {p.relative_to(skills_dir) for p in _skill_dirs(skills_dir)}
        for rel in sorted(tree_skills):
            skill_dir = skills_dir / rel
            live_skill = live_profile / SKILLS / rel
            if not live_skill.is_dir():
                continue        # no live copy: that is the tree-side direction's business, not this one
            tree_files = {p.relative_to(skill_dir) for p in skill_dir.rglob("*") if p.is_file()}
            for path in sorted(p for p in live_skill.rglob("*") if p.is_file()):
                file_rel = path.relative_to(live_skill)
                if file_rel in tree_files or _bookkeeping(file_rel):
                    continue
                items.append({
                    "key": "absent-from-tree",
                    "where": f"{name}/{SKILLS}/{rel.as_posix()}/{file_rel.as_posix()}",
                    "detail": f"exists ONLY in the live profile ({live_snapshot(path)[1]} b, "
                              f"{snap_tag(path)}) — the tree "
                              f"has no counterpart, so this instruction is unversioned and "
                              f"unreviewable: commit it via an issue+PR under "
                              f"agents/{name}/{SKILLS}/{rel.as_posix()}/ (issue #1060), then "
                              f"`make sync-agent-profile PROFILE={name}` keeps both sides the same",
                })
        # A whole live skill directory the tree does not mirror (issue #1086). Without the library
        # there is no way to tell a lane's skill from the ~116 the machine installs into the profile,
        # so the comparison is skipped rather than guessed — `main()` says so audibly.
        if library is None:
            continue
        live_skills = live_profile / SKILLS
        library_names = installed_library_names(live_skills) | \
            {p.parent.name for p in library.rglob(SKILL_FILE)}
        for skill_dir in _skill_dirs(live_skills):
            rel = skill_dir.relative_to(live_skills)
            if _bookkeeping(rel) or skill_dir.name in library_names or rel in tree_skills:
                continue
            files = [p for p in skill_dir.rglob("*")
                     if p.is_file() and not _bookkeeping(p.relative_to(skill_dir))]
            dir_snap = [live_snapshot(p) for p in files]
            items.append({
                "key": "absent-from-tree",
                "where": f"{name}/{SKILLS}/{rel.as_posix()}",
                "detail": f"a whole skill directory exists ONLY in the live profile "
                          f"({len(files)} file(s), "
                          f"{sum(r[1] for r in dir_snap)} b, live snapshot "
                          f"{hashlib.sha256(' '.join(r[3] for r in dir_snap).encode('utf-8')).hexdigest()[:12]}) — the tree carries no skill at "
                          f"this path, so every instruction in it is unversioned and unreviewable: "
                          f"commit it via an issue+PR under agents/{name}/{SKILLS}/ (issue #1060), "
                          f"then `make sync-agent-profile PROFILE={name}` keeps both sides the same",
            })
    return items


def fleet_block(agents: Path) -> "str | None":
    """The canonical fleet section, exactly as `agents/standing-rules.md` states it."""
    path = agents / FLEET_BLOCK
    if not path.is_file():
        return None
    text = path.read_text(encoding="utf-8")
    if FLEET_HEADING not in text:
        return None
    return FLEET_HEADING + "\n\n" + text.split(FLEET_HEADING, 1)[1].strip("\n")


def _stated_blocks(soul_text: str) -> "list[str]":
    """Every fleet section the SOUL states, in order — a SOUL may carry more than one.

    A lane that already had a partial fleet section and then appended the canonical block states BOTH, and
    reading only the first would report drift it does not have. The rule is "the canonical block is in this
    SOUL verbatim", so any section satisfying it counts; `_first_missing` then reads the closest one.
    """
    out: list[str] = []
    parts = soul_text.split(FLEET_HEADING)
    for rest in parts[1:]:
        body = rest.split("\n## ", 1)[0].strip("\n")
        out.append(FLEET_HEADING + "\n\n" + body)
    return out


def _stated_block(soul_text: str) -> "str | None":
    """The fleet section a SOUL states, or None when it states none (the longest, for a useful diff)."""
    blocks = _stated_blocks(soul_text)
    return max(blocks, key=len) if blocks else None


def _first_missing(canonical: str, stated: str | None) -> str:
    """The first canonical bullet the SOUL does not state — the line a reader can act on."""
    if stated is None:
        for line in canonical.splitlines():
            if line.startswith("- **"):
                return line[:120]
        return canonical.splitlines()[0][:120]
    for line in canonical.splitlines():
        if line.startswith("- **") and line not in stated:
            return line[:120]
    return "(the section is present but differs from the canonical text)"


def read_fleet_exemptions(agents: Path) -> tuple[dict, list[dict]]:
    """`{profile: reason}` plus any finding the exemption list itself carries."""
    path = agents / FLEET_EXEMPTIONS
    if not path.is_file():
        return {}, []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return {}, [{"key": "fleet-exemptions", "where": str(path.relative_to(path.parents[1])),
                     "detail": f"not valid JSON: {exc}"}]
    items = raw if isinstance(raw, list) else raw.get("exemptions", [])
    out: dict[str, str] = {}
    owners: dict[str, str] = {}
    bad: list[dict] = []
    for entry in items:
        name = entry.get("profile") if isinstance(entry, dict) else None
        reason = (entry.get("reason") or "") if isinstance(entry, dict) else ""
        owner = (entry.get("owner") or "") if isinstance(entry, dict) else ""
        if not name or not reason.strip() or not owner.strip():
            missing = [part for part, value in (("profile", name), ("reason", reason), ("owner", owner))
                       if not (value or "").strip()]
            bad.append({"key": "fleet-exemptions",
                        "where": str(path.relative_to(path.parents[1])),
                        "detail": f"entry {entry!r} has no {' and no '.join(missing)} — a gap with no owner "
                                  "is a gap nobody closes, and one with no written reason is an amnesty"})
            continue
        out[name] = reason.strip()
        owners[name] = owner.strip()
    return out, bad


def _fleet_findings(agents: Path, profiles: list[dict]) -> list[dict]:
    """Every profile's SOUL must state the canonical fleet block verbatim (#873).

    An exemption downgrades a real drift to a stale-report once the profile is fixed, so the gap is either
    visible as a failing gate or visible as a debt the owner still owes - never invisible.
    """
    canonical = fleet_block(agents)
    if canonical is None:
        # A tree that never adopted the canonical block is not a finding - but a tree where a SOUL states
        # the heading while the single copy is gone IS: deleting the source must not be how a drift passes.
        claims = [p["name"] for p in profiles
                  if (agents / p["name"] / SOUL).is_file()
                  and FLEET_HEADING in (agents / p["name"] / SOUL).read_text(encoding="utf-8")]
        if not claims:
            return []
        return [{"key": "fleet-block-source",
                 "where": str((agents / FLEET_BLOCK).relative_to(agents.parent)),
                 "detail": f"`{FLEET_BLOCK}` is missing or has no heading, but {claims} state the fleet "
                           "heading — without the single copy nothing can be compared, so the check would "
                           "pass by not looking"}]
    exempt, items = read_fleet_exemptions(agents)
    stated_names = {p["name"] for p in profiles}
    for name in sorted(set(exempt) - stated_names):
        items.append({"key": "fleet-exemption-unknown",
                      "where": str((agents / FLEET_EXEMPTIONS).relative_to(agents.parent)),
                      "detail": f"exemption for `{name}`, which the manifest does not list — remove it "
                                "or list the profile"})
    for profile in profiles:
        name = profile["name"]
        soul = agents / name / SOUL
        if not soul.is_file():
            continue
        stated = _stated_block(soul.read_text(encoding="utf-8"))
        if stated == canonical or canonical in _stated_blocks(soul.read_text(encoding="utf-8")):
            if name in exempt:
                items.append({"key": "fleet-exemption-stale",
                              "where": str(soul.relative_to(agents.parent)),
                              "detail": f"`{name}` now states the canonical block verbatim, so its "
                                        f"exemption in {FLEET_EXEMPTIONS} is stale — delete it, or the "
                                        "list stops meaning anything"})
            continue
        if name in exempt:
            continue        # a real gap, owned by a named vehicle — reported by `report`, not failed
        items.append({"key": "fleet-block-drift",
                      "where": str(soul.relative_to(agents.parent)),
                      "detail": f"`{name}` does not state the canonical fleet block from {FLEET_BLOCK} "
                                f"verbatim; first missing bullet: {_first_missing(canonical, stated)}"})
    return items


def _home_path_findings(agents: Path, root: Path = REPO_ROOT) -> list[dict]:
    """No instruction file may embed a literal home path (issue #2145).

    Instruction text must use `$HOME`, never `/home/<user>`. The sweeps this file enforces run
    against every `agents/**/*.md` (SOUL, skills, references) — the surface a lane reads as prose
    or as a shell command — and against executed shell lines in `agents/**/*.sh`, and deliberately
    NOT `scripts/*.py` (a Python literal needs a real path or `pathlib.Path.home()`, and rewriting
    it to `$HOME` yields a string that never expands). A `.sh` COMMENT is not an executed line
    (`skill-script-hygiene.md`: a comment recounting a past defect keeps its absolute path — a
    comment is not shipped behaviour), so a line whose first non-blank character is `#` is skipped.

    The carve-out is stated, not silent: a context that does not expand `$HOME` (a systemd unit's
    `EnvironmentFile=`, a crontab outside a shell, a YAML/JSON value consumed by a program) keeps an
    absolute path or the native form (`%h` in systemd). Systemd units are `.service`/`.timer` files,
    never `*.md`, so this check cannot red the carve-out by construction — an `agents/**/*.md` line
    that mentions a `%h` form or a literal the tree has documented (placeholder `<user>`, a Docker
    image's `/home/agent`, `/home/root`) is the allowed list.
    """
    items: list[dict] = []
    for suffix in ("*.md", "*.sh"):
        for path in sorted(agents.rglob(suffix)):
            is_shell = suffix == "*.sh"
            if ".archive" in path.parts:
                continue  # retired skills are not loaded instructions (issue #2145 orchestration note)
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                items.append({"key": "unreadable",
                              "where": str(path.relative_to(root)),
                              "detail": f"could not read this {suffix} while scanning for literal home paths"})
                continue
            if not HOME_LITERAL.search(text):
                continue
            for line_no, line in enumerate(text.splitlines(), 1):
                if is_shell and line.lstrip().startswith("#"):
                    continue  # a shell comment recounts a past defect, not an executed command
                for m in HOME_LITERAL.finditer(line):
                    home = m.group(0)
                    user = (m.group(1) or "") + (m.group(2) or "")
                    if any(part in (home, user) for part in HOME_LITERAL_ALLOWED):
                        continue  # documented placeholder / carve-out, read-forward only
                    items.append({
                        "key": "home-path-literal",
                        "where": str(path.relative_to(root)),
                        "detail": f"line {line_no} embeds a literal home path `{home}` — write "
                                  f"`$HOME` (every lane shells through bash) or the `<user>`/`%h` "
                                  f"placeholder; the only carve-out is a context that never expands "
                                  f"`$HOME` (systemd unit, crontab outside a shell, a parsed YAML/JSON "
                                  f"value), which keeps an absolute path (issue #2145)",
                    })
    return items


def findings(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR) -> list[dict]:
    """Every way the host agents' tree can be broken. An empty list is the only pass."""
    items: list[dict] = []
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    if not agents.is_dir():
        return [{
            "key": "agents-dir",
            "where": str(agents_dir),
            "detail": "no agents/ tree — the host agents' behaviour has nowhere to live, which is "
                      "the state issue #791 removes",
        }]

    size_exempt, exemption_items = skill_size_exceptions(root)
    items.extend(exemption_items)
    profiles, manifest_items = read_manifest(agents)
    items.extend(manifest_items)
    items.extend(shrink_findings(root, agents_dir))
    items.extend(live_edited_findings(root, agents_dir))
    items.extend(absent_from_tree_findings(root, agents_dir))
    if not any(REQUIRED_RULE in profile["rules"] for profile in profiles):
        items.append({
            "key": "manifest-rule",
            "where": f"{agents.name}/{MANIFEST}",
            "detail": f"no profile declares `{REQUIRED_RULE}` — the rule that every merge needs the "
                      "owner's approval is the one this tree exists to keep reviewable",
        })

    listed = {profile["name"] for profile in profiles}
    for profile in profiles:
        name = profile["name"]
        base = agents / name
        if not base.is_dir():
            items.append({
                "key": "profile-directory",
                "where": f"{agents.name}/{name}",
                "detail": "listed in the manifest, but the directory does not exist — there is "
                          "nothing to sync, so the profile's behaviour is still unversioned",
            })
            continue
        soul = base / SOUL
        if not soul.is_file():
            items.append({
                "key": "soul-missing",
                "where": f"{agents.name}/{name}",
                "detail": "no SOUL.md — the role this profile runs under is not in the tree",
            })
        else:
            text = soul.read_text(encoding="utf-8")
            stated = stated_text(text)
            where = f"{agents.name}/{name}/{SOUL}"
            for rule in profile["rules"]:
                if STANDING_RULES[rule].search(stated):
                    continue
                if STANDING_RULES[rule].search(text):
                    items.append({
                        "key": "standing-rule-quoted",
                        "where": where,
                        "detail": f"mentions `{rule}` only inside a quotation — a fenced code block, "
                                  "a blockquote line or a `\"…\"` span — and the manifest says this "
                                  "profile's SOUL must STATE it. Quoting an instruction (the owner's, "
                                  "another lane's block) does not put this profile under it, so this "
                                  "file no longer states the rule it is gated on (issue #922)",
                    })
                    continue
                items.append({
                    "key": "standing-rule",
                    "where": where,
                    "detail": f"no longer states `{rule}` — the manifest says this profile's "
                              "SOUL must carry it, and dropping it silently is the change this "
                              "gate exists to make loud",
                })
        skills_dir = base / SKILLS
        if skills_dir.is_dir():
            for skill_dir in sorted(p for p in skills_dir.iterdir() if (p / SKILL_FILE).is_file()):
                items.extend(_skill_findings(skill_dir, root, frozenset(size_exempt)))
        for path in _text_files(base):
            rel = path.relative_to(base)
            if path.name in FORBIDDEN_NAMES or any(part in FORBIDDEN_DIRS for part in rel.parts[:-1]):
                items.append({
                    "key": "forbidden-path",
                    "where": str(path.relative_to(root)),
                    "detail": "a profile's memory, sessions, logs or credentials are its data, not "
                              "its behaviour: they must never be committed",
                })
            items.extend(_secret_findings(path, root))

    items.extend(_fleet_findings(agents, profiles))
    items.extend(_home_path_findings(agents, root))
    items.extend(_stale_exemption_findings(root, size_exempt))

    for entry in sorted(p for p in agents.iterdir() if p.is_dir()):
        if entry.name == RULES_DIR:
            continue
        if entry.name not in listed:
            items.append({
                "key": "profile-unlisted",
                "where": str(entry.relative_to(root)),
                "detail": "a profile directory the manifest does not list — nothing syncs it and "
                          "nothing gates it, so it is behaviour with no audit trail",
            })
    return items


#: The committed-tree finding baseline the repository-wide ratchet refuses to let GROW. It records
#: the TREE-ONLY findings (no live-home comparison, so it is a deterministic byte-identical number on
#: every host and in CI — a live-drifted host must not move the bar it ratchets against, issue #1090).
#: Set-shaped like import-roots (#953/#796): each key records its counted `where` sites, so a red
#: names the ONE new site instead of a bare count.
BASELINE = "tests/fixtures/agent-profiles-baseline.json"


def tree_findings_sites(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR) -> dict[str, set[str]]:
    """Tree-only (`where`, per key) sites — the deterministic set the ratchet diffs.

    `live_root()` is made None by isolating the live home, so the committed tree is measured the same
    on every host and in CI. WITHOUT this isolation a drifted shared host reports live-longer/
    live-lines-missing/absent-from-tree from other lanes' live edits, and the ratchet would red every
    clean PR on a host it did not cause (the exact defect issue #1090 fixes).
    """
    saved = os.environ.get("HERMES_PROFILES_HOME"), os.environ.get("HERMES_PROFILE_HOME")
    try:
        # Point both live-home variables at a directory that cannot hold a profile, so live_root_info
        # returns (None, ...) and findings() skips the live comparisons deterministically.
        os.environ["HERMES_PROFILES_HOME"] = str(root / ".nopen-profiles")
        os.environ.pop("HERMES_PROFILE_HOME", None)
        out: dict[str, set[str]] = {}
        for item in findings(root, agents_dir):
            out.setdefault(item["key"], set()).add(item["where"])
    finally:
        if saved[0] is None:
            os.environ.pop("HERMES_PROFILES_HOME", None)
        else:
            os.environ["HERMES_PROFILES_HOME"] = saved[0]
        if saved[1] is None:
            os.environ.pop("HERMES_PROFILE_HOME", None)
        else:
            os.environ["HERMES_PROFILE_HOME"] = saved[1]
    return out


def ratchet(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR) -> list[dict]:
    """Refusals that push a tree finding past its recorded baseline — the repo-wide finding ratchet.

    A lane whose own profile is clean must green out even on a host where other lanes have drifted;
    but the FLEET cannot be allowed to rot silently while no single lane is blocked. So the committed
    tree's own findings are ratcheted: a site present now and absent at the recorded baseline is a NEW
    finding that must be reviewed, while a recorded site that shrank is the allowed, reported shrink.
    The baseline is recorded by the owner/deliverer with `--update-baseline` when a change genuinely
    adds a tree finding the fleet has decided to carry (issue #1090, criterion 2/3).
    """
    path = root / BASELINE if not (root / BASELINE).is_absolute() else (root / BASELINE)
    now = tree_findings_sites(root, agents_dir)
    if not path.exists():
        return [{"key": "agent-profiles-baseline", "where": str(BASELINE),
                 "missing": True,
                 "detail": f"missing; record the current sites with --update-baseline "
                           f"({{k: len(v) for k, v in now.items()}})"}]
    recorded = json.loads(path.read_text(encoding="utf-8"))
    items: list[dict] = []
    for key in sorted(set(recorded) | set(now)):
        rec = set(recorded.get(key, []))
        cur = now.get(key, set())
        new = sorted(cur - rec)
        if new:
            items.append({"key": key, "where": str(BASELINE), "new": new,
                          "now": len(cur), "was": len(rec),
                          "detail": f"{key}: a NEW committed-tree finding is refused — this exactly "
                                    f"(issue #1090):"})
    return items


def update_baseline(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR) -> Path:
    """Re-record the current tree-only finding set as the new baseline (only when the fleet decides to
    carry a finding). The tree-only guarantee means this writes the same number on every host."""
    path = root / BASELINE
    path.parent.mkdir(parents=True, exist_ok=True)
    now = tree_findings_sites(root, agents_dir)
    data = {k: sorted(v) for k, v in sorted(now.items())}
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    return path


def _duplicate_rule_debts(agents: Path, profiles: list[dict]) -> list[tuple[str, str]]:
    """Every (profile, canonical-rule-title) stated more than once in a SOUL — a second source of truth.

    The gate compares the canonical block verbatim, so a duplicate in the lane-rules section is *not*
    seen by `findings()` — but it is the exact drift mechanism #972 caught (a SOUL "had 16 bullets" yet
    paraphrased rule 13 because the block sat beside a stray copy). Count occurrences, not a bullet
    total. Reported, never failed: the removal is a protected SOUL write the owner routes.
    """
    canonical = fleet_block(agents)
    if canonical is None:
        return []
    # the title text inside the emphasis, punctuation-trimmed on BOTH ends — `**remedy.**`,
    # `**remedy**` and `remedy` are the same rule, and a duplicate drifts by punctuation before it
    # drifts by text (#972). Match the core phrase so both copies of a duplicated bullet are counted.
    titles = []
    for line in canonical.splitlines():
        if line.startswith("- **"):
            end = line.find("**", 3)
            title = line[4:end].strip()                  # text after the leading `**` (indices 2-3)
            title = title.rstrip(".,:;!?")                  # drop trailing punctuation (a full stop drift)
            if title:
                titles.append(title)
    # Count occurrences of the title in a BOLDED-RULE form (`**Title**` or `**Title.**`) — a second
    # statement of the rule, whether as a `- **` bullet or a bolded paragraph in a lane section.
    # A bare prose mention of the rule is not a statement of it. (Measured: documentation's rule 13 has
    # two `- **` bullets; implementer's rule 13/14 restate in bold paragraphs outside the fence — both
    # are real duplicates. A sentence like "there is no `never push` carve-out" is not.)
    import re as _re
    debts: list[tuple[str, str]] = []
    for profile in profiles:
        soul = agents / profile["name"] / SOUL
        if not soul.is_file():
            continue
        text = soul.read_text(encoding="utf-8")
        for title in titles:
            # the title, optionally with trailing punctuation, inside emphasis: `**Title**` / `**Title.**`
            pat = _re.compile(r"\*\*" + _re.escape(title) + r"[\u002e\u002c\u003a\u003b\u0021\u003f]?\*\*")
            if len(pat.findall(text)) > 1:
                debts.append((profile["name"], title))
    return sorted(debts)


def _retired_rule_debts(agents: Path, profiles: list[dict]) -> list[tuple[str, str]]:
    """Every (profile, retired-rule) a SOUL still states — a contradiction of the rule that replaced it.

    The retired "Arm auto-merge at PR creation" bullet is not a canonical title and not (necessarily) a
    duplicate, so the gate's other checks never saw it — measured: pr-reviever carries it once and
    `findings()` was silent about a SOUL that contradicts rule 16 (arm when done / main-base only, #873,
    #950). A lane running under it would arm at creation onto a non-`main` base, the exact stacked-arm
    hazard #954 measured. This is the same class as a duplicate: a protected SOUL write the owner routes,
    so it is REPORT debt (visible, never a hard gate red).
    """
    if not (agents / FLEET_BLOCK).is_file():
        return []
    import re as _re
    pat = _re.compile(r"\*\*" + _re.escape(RETIRED_ARM_RULE) + r"\b[^\n]*?\*\*")
    debts: list[tuple[str, str]] = []
    for profile in profiles:
        soul = agents / profile["name"] / SOUL
        if not soul.is_file():
            continue
        text = soul.read_text(encoding="utf-8")
        if pat.search(text):
            debts.append((profile["name"], RETIRED_ARM_RULE))
    return sorted(debts)


def report(root: Path = REPO_ROOT, agents_dir: Path = AGENTS_DIR) -> str:
    """What the gate reads: each profile with its SOUL, its skills and the rules it must keep."""
    agents = (root / agents_dir) if not agents_dir.is_absolute() else agents_dir
    profiles, manifest_items = read_manifest(agents) if agents.is_dir() else ([], [])
    lines = [f"[check-agent-profiles] {str(agents_dir)}/ ({len(profiles)} profile(s)):"]
    for profile in profiles:
        base = agents / profile["name"]
        soul = base / SOUL
        size = soul.stat().st_size if soul.is_file() else 0
        skills_dir = base / SKILLS
        skill_names = sorted(p.name for p in skills_dir.iterdir() if (p / SKILL_FILE).is_file()) \
            if skills_dir.is_dir() else []
        rules = ",".join(profile["rules"]) or "(none)"
        lines.append(f"  {profile['name']}: SOUL.md={'yes' if soul.is_file() else 'MISSING'} "
                     f"({size} b) skills={','.join(skill_names) or '(none)'} rules={rules}")
    idle = unprotected(profiles)
    if idle:
        # issue #922: an entry that gates nothing must not read as an entry that passed. A report,
        # not a finding - a profile may legitimately declare no rule yet.
        lines.append(f"[check-agent-profiles] UNPROTECTED: {', '.join(idle)} declare(s) no standing "
                     "rule, so nothing in that SOUL.md is gated (not the same as passing)")
    items = findings(root, agents_dir)
    lines.append(f"[check-agent-profiles] {len(items)} finding(s)")
    for item in items:
        lines.append(f"  {item['key']}: {item['where']}: {item['detail']}")
    if manifest_items:
        lines.append(f"[check-agent-profiles] {len(manifest_items)} manifest finding(s)")
    # debts the gate does not fail on, because a named owner is working them: visible, never silent
    exempt, _ = read_fleet_exemptions(agents_dir if agents_dir.is_absolute() else root / agents_dir)
    if exempt:
        lines.append("")
        lines.append("fleet block — still owned, not yet verbatim:")
        for name, reason in sorted(exempt.items()):
            lines.append(f"  {name}: {reason}")
    size_exempt, _ = skill_size_exceptions(root)
    if size_exempt:
        lines.append("")
        lines.append(f"over the {SKILL_MAX_CHARS:,}-character skill-writer cap — exempted, still owed (issue #2114):")
        for rel, entry in sorted(size_exempt.items()):
            lines.append(f"  {rel}: {entry.get('issue', '(no issue)')} {entry.get('reason', '')}".rstrip())
    dups = _duplicate_rule_debts(agents, profiles)
    if dups:
        lines.append("")
        lines.append("duplicate canonical rule (one bullet, one place — #972):")
        for name, title in dups:
            lines.append(f"  {name}: {title} stated more than once")
    retired = _retired_rule_debts(agents, profiles)
    if retired:
        lines.append("")
        lines.append("retired canonical rule still stated (rule 16 replaced it — #873, #950):")
        for name, rule in retired:
            lines.append(f"  {name}: {rule}")
    return "\n".join(lines)


def _profile_of(where: str, profiles: list[dict]) -> str | None:
    """Which lane a finding's `where` names, or None for a manifest/fleet finding every lane shares.

    Finding paths are rooted two different ways — tree findings live under `agents/<name>/…`, the
    live comparisons and `absent-from-tree` paths drop the `agents/` prefix and begin directly with
    `<name>/…`. The operand is the FIRST path segment after an optional `agents/` (and after any
    `../` a `relative_to(root.parents[1])` produced). A first segment that is a known profile name
    is that lane; anything else (`agents/manifest.json`, `agents/standing-rules.md`, an `agents-dir`
    `where` of just the bare dir name) is shared infrastructure and is kept for every lane (issue
    #1090 — a lane's scoped gate must still see a broken manifest, only NOT another lane's live edit).
    """
    names = {profile["name"] for profile in profiles}
    seg = where.lstrip("./").split("/", 1)[0]
    if seg == "agents" and "/" in where:
        seg = where.lstrip("./").split("/", 2)[1]
    return seg if seg in names else None


def _profile_scope(items: list[dict], profiles: list[dict], name: str) -> list[dict]:
    """Findings a single lane owns: its own paths, plus the manifest/fleet findings every lane shares.

    The subset-of-global guarantee the issue demands is structural here — a lane's scoped gate is
    exactly the global set filtered to `_profile_of(...) in (None, name)`, so no finding can appear
    scoped that is not in the global check (asserted by test, issue #1090 criterion 4).
    """
    return [item for item in items if _profile_of(item["where"], profiles) in (None, name)]


def main(argv: list[str] | None = None) -> int:
    _SNAPSHOT.clear()  # one snapshot universe per run (#2979): tests and repeat runs start clean
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("mode", nargs="?", default="check", choices=("check", "report"))
    parser.add_argument("--root", default=str(REPO_ROOT), help="tree to read (the tests use this)")
    parser.add_argument("--agents-dir", default=str(AGENTS_DIR),
                        help="path of the agents tree, relative to --root (the tests use this)")
    parser.add_argument("--only", default=None, metavar="KEYS",
                        help="only report findings whose key is in this comma-separated list "
                             "(e.g. `--only live-longer`); an unknown key is a broken invocation, "
                             "exit 2 with the known keys named")
    parser.add_argument("--profile", default=None, metavar="NAME",
                        help="only report findings about ONE lane's own profile plus the "
                             "manifest/fleet findings every lane shares (issue #1090); an unknown "
                             "profile is a broken invocation, exit 2 with the manifest's profiles "
                             "named")
    parser.add_argument("--ratchet", action="store_true",
                        help="refuse committed-tree findings past the recorded baseline "
                             "(tests/fixtures/agent-profiles-baseline.json); live-alone drift is "
                             "excluded from the diff, so a clean lane greens on a drifted host "
                             "(issue #1090)")
    parser.add_argument("--update-baseline", action="store_true",
                        help="re-record the current tree-only findings as the new ratchet baseline "
                             "(import-roots @#953/#796 shape, issue #1090)")
    args = parser.parse_args(argv)
    root = Path(args.root).resolve()
    if not root.is_dir():
        print(f"[check-agent-profiles] FAIL: {root} is not a directory", file=sys.stderr)
        return 2
    agents_dir = Path(args.agents_dir)
    selected = None
    if args.only:
        wanted = {part.strip() for part in args.only.split(",") if part.strip()}
        unknown = sorted(wanted - KNOWN_KEYS)
        if unknown:
            print(f"[check-agent-profiles] FAIL: --only names key(s) this gate does not emit: "
                  f"{', '.join(unknown)} — known keys: {', '.join(sorted(KNOWN_KEYS))}",
                  file=sys.stderr)
            return 2
        selected = wanted
    if args.mode == "report":
        print(report(root, agents_dir))
        return 0
    # A skip must be AUDIBLE (issue #791 review): a check that cannot compare must say so, or a reader
    # concludes it compared. That distinction — "compared and fine" vs "could not compare" — is the same
    # one that `verified` vs `verified: N identical` failed to make, and it is how a truncated seed
    # reached a green gate in the first place.
    live_base, live_source = live_root_info()
    if live_base is None:
        print("[check-agent-profiles] live-profile comparison SKIPPED: no profiles directory at "
              f"{live_source} — tree checks only, and the live rulebooks were NOT compared", file=sys.stderr)
    elif shared_library(live_base) is None:
        # The directory-level reverse direction needs the library to tell a lane's skill from the ~116
        # skills Hermes installs into every profile. Without it the gate would name the whole library,
        # so it says it did not compare instead of burying the real findings (issue #1086).
        print("[check-agent-profiles] live-only skill DIRECTORIES were NOT compared: no shared skill "
              f"library at {live_base.parent / SKILLS} — without it a lane's own skill cannot be told "
              "from the library every profile is seeded from", file=sys.stderr)
    items = findings(root, agents_dir)
    if selected is not None:
        items = [item for item in items if item["key"] in selected]
    profiles, _ = read_manifest((root / agents_dir) if not agents_dir.is_absolute() else agents_dir)
    scoped_profile = None
    if args.profile:
        known = {profile["name"] for profile in profiles}
        if args.profile not in known:
            print(f"[check-agent-profiles] FAIL: --profile names a profile this manifest does not "
                  f"carry: {args.profile!r} — profiles: {', '.join(sorted(known)) or '(none)'}",
                  file=sys.stderr)
            return 2
        scoped_profile = args.profile
        items = _profile_scope(items, profiles, args.profile)
    if args.update_baseline:
        path = update_baseline(root, agents_dir)
        print(f"[check-agent-profiles] baseline re-recorded at {path.relative_to(root)} "
              f"(tree-only findings, issue #1090)")
        return 0
    if args.ratchet:
        refusals = ratchet(root, agents_dir)
        if refusals:
            for item in refusals:
                if item.get("missing"):
                    print(f"[check-agent-profiles] FAIL {item['key']}: {item['where']}: "
                          f"{item['detail']}", file=sys.stderr)
                else:
                    print(f"[check-agent-profiles] FAIL ratchet {item['key']}: {item['detail']} "
                          f"({item['now']} now, {item['was']} recorded)", file=sys.stderr)
            print(f"[check-agent-profiles] {len(refusals)} committed-tree finding(s) past the "
                  "recorded baseline — the repository-wide ratchet refuses to grow the fleet's "
                  "tree findings (issue #1090)", file=sys.stderr)
            return 1
        print(f"[check-agent-profiles] OK: no committed-tree finding beyond the recorded baseline "
              f"{BASELINE} (issue #1090)")
        return 0
    for name in unprotected(profiles):
        # issue #922: an entry with no rule gates nothing. Named, never failed - and never silent,
        # because a green line is what made "rules: []" read as compliance.
        print(f"[check-agent-profiles] UNPROTECTED {name}: the manifest declares no standing rule for "
              "this profile, so nothing in its SOUL.md is gated — that is not the same as passing")
    snapshot = snapshot_caveat(root, agents_dir, live_base)
    if snapshot:
        # Audible, and never a failure: the tree is not at fault when another lane rewrites the reference
        # mid-run, but a reader must not take the comparison for a verdict (#924).
        print(f"[check-agent-profiles] live-profile comparison is a SNAPSHOT: {snapshot}",
              file=sys.stderr)
    if not items:
        caveat = (" — tree checks only, LIVE RULEBOOKS NOT COMPARED" if live_base is None else "")
        if snapshot:
            caveat += " — the live reference moved DURING this run, so the comparison is a snapshot"
        scope = (f" (scoped to {scoped_profile!r})" if scoped_profile else "")
        # Green carries the same datable stamp as a FAIL (#2972): what was compared, the live mtimes
        # it measured, and when this run started. The SKIPPED line above is the explicit note when
        # nothing was compared.
        stamp = comparison_stats(root, agents_dir, live_base)
        print(f"[check-agent-profiles] OK{scope}: {len(profiles)} host-agent profile(s), each with a "
              "SOUL.md stating the rules its manifest declares; every skill's frontmatter name "
              f"matches its directory, its body is under the {SKILL_MAX_CHARS:,}-character "
              "skill-writer cap, and it carries no secret value"
              + ("" if live_base is None else
                 ", and no file exists only in the live profile")
              + (f"; live comparison stamped: {stamp}" if stamp else "")
              + f"{caveat}")
        # Informational, never a failure: a canonical rule stated twice is debt the gate must not
        # stay silent about even when green (one bullet, one place — #972); the removal is a
        # protected SOUL write the owner routes.
        dups = _duplicate_rule_debts(root / agents_dir if not agents_dir.is_absolute() else agents_dir,
                                     profiles)
        for name, title in dups:
            print(f"[check-agent-profiles] note: {name} states {title!r} more than once "
                  "(duplicate canonical rule — one bullet, one place, #972)", file=sys.stderr)
        retired = _retired_rule_debts(root / agents_dir if not agents_dir.is_absolute() else agents_dir,
                                     profiles)
        for name, rule in retired:
            print(f"[check-agent-profiles] note: {name} still states the retired {rule!r} "
                  "(rule 16 replaced it — #873, #950)", file=sys.stderr)
        return 0
    for item in items:
        print(f"[check-agent-profiles] FAIL {item['key']}: {item['where']}: {item['detail']}")
    scope = (f" (scoped to {scoped_profile!r})" if scoped_profile else "")
    print(f"[check-agent-profiles]{scope} {len(items)} finding(s) — an instruction a credential-holding "
          "agent runs under is unreviewable when this tree is wrong, so this is a failure, not a "
          "style note", file=sys.stderr)
    return 1


def run_cli(argv: list[str] | None = None) -> int:
    """Run the gate, and make an unexpected abort unmistakable (issue #1134).

    A traceback exits non-zero but prints no FAIL, and every caller on this board greps for FAIL —
    so an unhandled exception read as a clean gate. This says both things: that it failed, and that
    nothing was checked.
    """
    try:
        return main(argv)
    except SystemExit:
        raise
    except BaseException as exc:  # noqa: BLE001 — an abort must never read as a pass
        print(f"[check-agent-profiles] FAIL: the gate aborted before finishing "
              f"({type(exc).__name__}: {exc}) — NOTHING was checked (issue #1134)", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(run_cli())

#!/usr/bin/env python3
"""Is every engine this change repinned actually published in the registry?

A pin bump used to publish its image in the same CI run: `ci.yml`'s parallel
`engine-image-*` jobs built and pushed the new tag, and
`tests/test_ci_publish_order.py::test_every_image_install_pulls_is_published`
DEFERRED the repinned engine because the producing cell was this very run. Since
issue #1027 no engine is built or published by the PR pipeline at all — the
engine-build PRODUCER owns building and publishing, and publishing happens only
when it is dispatched with `push=true`. So a bump PR could merge with its new
pin's tag never appearing on GHCR, and nothing redded until a later scheduled
run tripped on the manifest 404 (issue #1622; the #1365/#1587 recurring class).

This gate closes that hole AT THE PR: an engine whose committed params differ
from the base is repinned by THIS change, so its exact image tag — computed by
the ONE tag formula `engine_image.resolve().tag` — must resolve a registry
manifest before the PR may merge. Red on a 404 / absent manifest, green only
when every repinned engine's tag resolves. An engine this change does NOT
re-pin is never queried, so a normal PR stays hermetic and fast; the network is
touched only for engines a bump actually moved.

No container is started, nothing is pulled or built — a registry manifest digest
lookup per repinned tag (`engine_image._digest_http`), the same hermetic-testable
probe `wait_published` uses (issue #169). LLGENIE_REGISTRY overrides the registry
(a fork's GHCR), matching every other engine path.

Usage:
    python3 scripts/check_engine_pins_published.py check [--base REF] [--all]   # exit 1 on an unavailable tag
    python3 scripts/check_engine_pins_published.py check-sources [--base REF] [--all]  # exit 1 on a git-ref pin whose commit 404s upstream (issue #3529)
    python3 scripts/check_engine_pins_published.py report [--base REF]  # print the repinned set

`--all` verifies EVERY committed enabled engine cell's exact tag (the full params
matrix, all backends) instead of only engines THIS change repins — the guard for
the recurring publish-gap class (#1365/#1622) where a bumped pin's image was
never rebuilt (issue #2190: tensorfold/cuda at ef27f74f sat committed while no
PR re-pinned it, so the repin-only gate never fired).

`check-sources` closes the sibling hole for the SOURCE half of a pin (issue #3529):
a committed `repo`+`ref`+`pinned` params entry can name a commit the upstream repo
no longer has (force-push, prune). The published image tag can never unpublish, so
the manifest probe stays green forever while the next rebuild dies mid-`git clone`.
The gate asks upstream, per git-ref pin: anonymous
`GET /repos/<owner>/<name>/commits/<sha>` — 404 means DANGLING and reddens; any
other non-200 answer (rate limit, dropped connection) is reported inconclusive and
never dressed as either verified or dangling. Same scope rule as `check`: the repin
diff by default, the whole committed fleet with `--all`.

`--base` is resolved by scripts/base_ref (issue #925) when not given, so it
compares against the same tree CI does.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import engine_image as ei  # noqa: E402
import base_ref  # noqa: E402
from proc import run_ok  # noqa: E402


def repinned_cells(base: str, root: Path | None = None) -> list[tuple[str, str]]:
    """The (engine, variant) CELLS whose published TAG identity moves from `base` (issue #2590).

    The cell-granularity view behind `retagged_engine_ids`: the same pair of functions that
    build the real tag — `_current_tag` for this tree, `_tag_at` for `base` — collected per
    cell instead of deduped to an engine id. A cell whose params copy is missing at `base`,
    or whose tag inputs cannot be read there, has the base tag `""` != its current tag: a
    first import moves every enabled cell of that engine. Disabled cells never move.

    The will-arm (`engine_build_trigger`) dispatches at THIS granularity: an arch-less
    producer dispatch of a `DEFAULT_CPU_ONLY` engine builds only its cpu cell (issue #1836
    narrowing), so a repinned GPU cell of such an engine was never built — the #2582 rocm
    tag stayed unpublished while only the cpu cell got a producer run. Naming the cell and
    dispatching `engine=<id> arch=<variant>` activates the #2561 rule: an explicit selection
    must build the cell it names or die at the matrix step.
    """
    root = root or REPO
    params_dir = root / "containers" / "engines" / "params"
    moved: list[tuple[str, str]] = []
    for path in sorted(params_dir.glob("*.json")):
        try:
            with path.open() as fh:
                params = json.load(fh)
            engine = params["id"]
            for variant in sorted(params.get("variants", {})):
                if ei.disabled(engine, variant):
                    continue
                if ei._tag_at(base, engine, variant, root) != ei._current_tag(params, variant, root):
                    moved.append((engine, variant))
        except (KeyError, ValueError, OSError):
            # Not engine-shaped params (a harness fixture) or an input file the digest
            # cannot read: tag identity cannot judge this file, so its own text diff
            # decides it — the union only ADDS verdicts it can compute confidently.
            continue
    return moved


def retagged_engine_ids(base: str, root: Path | None = None) -> list[str]:
    """Engine ids whose published TAG identity moves between `base` and this tree.

    `engine_skills._image_inputs` hashes the variant params + the variant's
    committed Dockerfile + `entrypoint.sh` + `engine_runner.py` into the
    `<pin8>-<hash8>-<variant>` tag, so a change to ANY of those bytes retags the
    cell. The params-FILE diff alone misses Dockerfile-only edits: merge
    `aa700cf27` (#2517) changed 36 Dockerfiles and no params file, both repin
    consumers saw an empty diff, and 28 committed tags merged unpublished — main
    went red (issue #2559). Both sides are the functions that build the real tag:
    `_current_tag` for this tree, `_tag_at` for `base`. Disabled cells never move.

    This is the engine-deduped view of `repinned_cells` (#2590): one comparison path,
    two granularities.
    """
    return list(dict.fromkeys(engine for engine, _variant in repinned_cells(base, root)))


def repinned_engine_ids(base: str, root: Path | None = None) -> list[str]:
    """Engine ids whose published images differ from `base`: params diff UNION tag identity.

    The params FILE stays the first comparison — the thing a bump writes, never a
    skill (mirrors `install_engine_launchers.PARAMS`) — and everything it named
    before is still named (issue #1622 behaviour, never loosened). Tag identity
    (issue #2559) adds what file text cannot see: Dockerfile, entrypoint, runner
    or tag-computation edits retag every cell they hash. An engine with no params
    copy on the base is repinned too: it is a first import, and nothing has
    published it.
    """
    root = root or REPO
    params_dir = root / "containers" / "engines" / "params"
    moved = {engine for engine, _variant in repinned_cells(base, root)}
    ids: list[str] = []
    for path in sorted(params_dir.glob("*.json")):
        rel = f"containers/engines/params/{path.name}"
        shown = subprocess.run(["git", "show", f"{base}:{rel}"], cwd=root,  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
                               capture_output=True, text=True)
        with path.open() as fh:
            engine = json.load(fh)["id"]
        if shown.returncode != 0 or shown.stdout != path.read_text() or engine in moved:
            ids.append(engine)
    return ids


def exact_tags(engine: str, variant: str) -> str:
    """The exact published tag install/CI pulls for this engine x variant."""
    return ei.resolve(engine, None, variant)["tag"]


def committed_cells(root: Path | None = None) -> list[tuple[str, str]]:
    """Every (engine, variant) the committed params declare buildable — all backends.

    The image matrix is derived from the params (every non-disabled variant is a
    CI cell), so this is the FULL committed engine set, not the repin diff. It is
    the set a fresh install can actually pull, so a cell whose tag resolves no
    manifest is a real publish-gap (the #1365/#1622 class) whether or not THIS
    change touched it — issue #2190 (tensorfold/cuda pinned ef27f74f, never
    rebuilt after the #1519 bump).
    """
    root = root or REPO
    params_dir = root / "containers" / "engines" / "params"
    cells: list[tuple[str, str]] = []
    for path in sorted(params_dir.glob("*.json")):
        with path.open() as fh:
            params = json.load(fh)
        for variant in sorted(params["variants"]):
            if ei.disabled(params["id"], variant):
                continue
            cells.append((params["id"], variant))
    return cells


def pr_pending_mode(env: "dict | None" = None) -> bool:
    """Whether an unresolved pin THIS change repins defers instead of reddening (issue #3051).

    A bump PR's own producer job (`engine-build-pr-trigger`, a SEPARATE workflow, so GitHub
    `needs:` can never order the unit battery after it) publishes the very tags this gate probes.
    In a PR lane an unresolved repinned pin is therefore a RACE, not a defect: the gate reports it
    pending and defers. Outside a PR lane the requirement is hard, exactly as issue #178 demands.

    Mode comes from `ENGINE_PINS_PR_PENDING`: `1`/`true` on, `0`/`false`/empty off, anything else
    warns on stderr and stays off (hard red). When the knob is UNSET the gate falls back to the CI
    event, `GITHUB_EVENT_NAME == pull_request`, so a `push`/`main` run never defers.
    """
    env = dict(os.environ) if env is None else env
    raw = env.get("ENGINE_PINS_PR_PENDING", "")
    norm = raw.strip().lower()
    if norm in ("1", "true"):
        return True
    if norm == "":
        return env.get("GITHUB_EVENT_NAME", "") == "pull_request"
    if norm in ("0", "false"):
        return False
    print(f"[pins] WARN ENGINE_PINS_PR_PENDING={raw!r} is neither on nor off; staying hard-red "
          "(issue #3051)", file=sys.stderr)
    return False


#: A published image is only as fresh as the distro packages it was built with.
#: The publish lane keeps a cell's publish-time scan artifact for 30 days
#: (.github/workflows/engine-build.yml `retention-days: 30`), so a cell whose tag
#: was created longer ago has no publish scan of its own and still ships the
#: package set from that build — the advisories those packages report can only
#: clear by rebuilding the cell (issue #5873).
PUBLISH_FRESHNESS_DAYS = 30


def _ref_package(ref: str) -> tuple[str, str, str]:
    """(owner, package, tag) of a `ghcr.io/<owner>/<pkg>:<tag>` ref.

    The package segment may itself contain a slash (`asimov-agent/llgenie/ollama`),
    which the registry versions endpoint addresses percent-encoded.
    """
    rest = ref.split("://", 1)[-1]
    if rest.startswith("ghcr.io/"):
        rest = rest[len("ghcr.io/"):]
    owner, _, tail = rest.partition("/")
    package, _, tag = tail.partition(":")
    return owner, package, tag


def published_at(ref: str, fetch: Callable[[str], list[dict]]) -> str | None:
    """The `created_at` of the registry version carrying REF's exact tag, or None.

    `fetch` is the version-index seam: it takes the `gh api` path and returns the
    version list. A registry that will not answer returns None — that is an
    unknown age, never an assertion that a rebuild is due.
    """
    owner, package, tag = _ref_package(ref)
    path = f"users/{owner}/packages/container/{urllib.parse.quote(package, safe='')}" \
           f"/versions?per_page=100"
    try:
        versions = fetch(path) or []
    except Exception as exc:  # the index is best-effort: never red the gate on it
        print(f"[pins] AGE-UNKNOWN {ref}: the version index did not answer ({exc}) "
              f"(issue #5873)", file=sys.stderr)
        return None
    for version in versions:
        tags = ((version.get("metadata") or {}).get("container") or {}).get("tags") or []
        if tag in tags:
            return str(version.get("created_at") or "") or None
    return None


def age_days(created_at: str | None, clock: Callable[[], datetime.datetime] | None = None) -> int | None:
    """Whole days between a registry `created_at` and now; None when unreadable."""
    if not created_at:
        return None
    try:
        when = datetime.datetime.strptime(created_at, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=datetime.timezone.utc)
    except (TypeError, ValueError):
        return None
    now = clock() if clock is not None else datetime.datetime.now(datetime.timezone.utc)
    return max(0, int((now - when).total_seconds() // 86400))


def _live_version_index(path: str) -> list[dict]:
    """The GHCR versions index for one package, through `gh` (issue #5873).

    Self-contained on purpose: the age census is called per cell from the probe, so
    it owns its own `gh` call rather than borrowing a handle from another scope.
    """
    r = run_ok(["gh", "api", path], timeout=60)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or r.stdout).strip()[-160:] or f"rc={r.returncode}")
    return json.loads(r.stdout or "[]")


def _probe(cells: list[tuple[str, str]], probe: Callable[[str], tuple[str, str]],
           registry: str, what: str, patience_seconds: float = 0.0,
           sleep: Callable[[float], None] = time.sleep,
           clock: Callable[[], float] = time.monotonic,
           retry_seconds: float = 120.0,
           alias_check: bool = False,
           pending: bool = False,
           age_fetch: Callable[[str], list[dict]] | None = None,
           age_clock: Callable[[], datetime.datetime] | None = None) -> int:
    """Probe every (engine, variant) cell's exact tag; exit 1 when any is not published.

    `cells` is the scope being verified (the repin diff, or the full committed set);
    `what` names it in the output for the two call sites.

    `patience_seconds` (issue #2973): a committed-scope live run may overlap the main
    CI pipeline that pushes those very images, so a manifest that is absent NOW may
    land within the pipeline's normal push window. Every cell is probed once first;
    only the UNRESOLVED refs are re-probed every `retry_seconds` until one bounded
    deadline for the whole check (never one window per cell), resolving green the
    moment a manifest appears. A genuinely unpublished ref still reds at the
    deadline — never later. 0 (the default everywhere else, incl. every PR lane)
    keeps today's immediate red: a pin bump may still not merge while its image
    is unpublished.
    """
    tags = {f"{registry}/{exact_tags(engine, variant)}": (engine, variant)
            for engine, variant in cells}
    resolved: dict[str, tuple[str, str, str]] = {}  # ref -> (engine, variant, digest)
    unresolved: dict[str, str] = {}
    for ref, (engine, variant) in tags.items():
        d, err = probe(ref)
        if d:
            resolved[ref] = (engine, variant, d)
        else:
            unresolved[ref] = err
    if unresolved and patience_seconds > 0:
        deadline = clock() + patience_seconds
        while unresolved and clock() + retry_seconds <= deadline:
            for ref, err in unresolved.items():
                print(f"[pins] PATIENCE {ref} unresolved ({err}); re-probing within the "
                      f"{patience_seconds:.0f}s push window (issue #2973)")
            sleep(retry_seconds)
            for ref in list(unresolved):
                d, err = probe(ref)
                if d:
                    resolved[ref] = (tags[ref][0], tags[ref][1], d)
                    del unresolved[ref]
                else:
                    unresolved[ref] = err
    missing: list[str] = []
    deferred: list[str] = []
    inconclusive: list[str] = []
    aged: list[tuple[str, str]] = []
    ages: list[tuple[int, str]] = []
    for ref, (engine, variant) in tags.items():
        if ref in resolved:
            print(f"[pins] PUBLISHED {ref}")
            if age_fetch is not None:
                created = published_at(ref, age_fetch)
                age = age_days(created, age_clock)
                if age is None:
                    print(f"[pins] AGE-UNKNOWN {ref}: the version index has no "
                          f"created_at for this tag (issue #5873)")
                else:
                    ages.append((age, f"{engine}/{variant}"))
                    if age > PUBLISH_FRESHNESS_DAYS:
                        aged.append((engine, variant))
                        print(f"[pins] AGED {ref} published {created} ({age}d) — outside "
                              f"the {PUBLISH_FRESHNESS_DAYS}-day freshness window: only a "
                              f"rebuild clears the packages that image shipped (issue #5873)")
                        # The dispatch contract line, shaped exactly like [select] (#2561):
                        # committed engine id (dots intact), variant, committed tag suffix.
                        print(f"[aged] {engine} {variant} "
                              f"{exact_tags(engine, variant).split(':')[-1]}")
        elif pending:
            # Issue #3051: this ref is a tag THIS change repins, and the lane's own producer job
            # (`engine-build-pr-trigger`) is what publishes it. Until that job concludes the absent
            # manifest is a race, so it is reported PINS-PENDING and NOT selected for a dispatch.
            deferred.append(ref)
            print(f"[pins] PINS-PENDING {ref} ({unresolved[ref]})")
        elif ei.registry_unreachable(unresolved[ref]):
            # Issue #5014: the registry never answered for this ref (dropped connection, failed
            # token fetch, 5xx). That is not evidence of a publish gap, so no [select] line is
            # emitted and no tracking issue is filed — the gate is inconclusive, not green.
            inconclusive.append(ref)
            print(f"[pins] UNREACHABLE {ref} ({unresolved[ref]})")
        else:
            missing.append(ref)
            print(f"[pins] NOT PUBLISHED {ref} ({unresolved[ref]})")
            # Issue #2561 contract line: the canonical selection for this cell — the
            # COMMITTED engine id (dots intact, NOT the ghcr package spelling), the
            # variant, and the committed tag suffix. registry-liveness dispatches
            # engine-build from exactly these lines; package names are a namespace
            # where dots are illegal and must never be reverse-parsed back into ids.
            print(f"[select] {engine} {variant} {exact_tags(engine, variant).split(':')[-1]}")
    lagged: list[str] = []
    if alias_check:
        # Issue #2987: a published unique tag does NOT mean the cell's :<variant>
        # alias points at it. Issue #178 moves the alias on main only, and under
        # tag-existence semantics a merged pin/content change whose producer ran
        # moving_tags=false leaves the alias on an older digest forever. Compare
        # the alias digest with the committed pin digest. Issue #2996 routes the
        # gap by gap class: a lag whose committed tag RESOLVES needs no build —
        # it needs a registry-side manifest move — so it emits
        # [aliasmove] <engine> <variant> <tag-suffix> <pin-digest> and NO
        # [select] line. [select] stays manifest-unknown-only, where the #2579
        # coalesced push=true sweep is the right repair. (Dispatching a build for
        # a resolved-pin lag is what fired the #2996 loop: DEFAULT_CPU_ONLY
        # engines like vllm have GPU cells structurally absent from every
        # matrix/sweep, so the dispatched repair was green-but-useless.)
        for ref, (engine, variant) in tags.items():
            if ref not in resolved:
                continue  # already NOT PUBLISHED and selected above
            alias_ref = f"{ref.rpartition(':')[0]}:{variant}"
            ad, aerr = probe(alias_ref)
            if ad and ad == resolved[ref][2]:
                print(f"[pins] ALIAS OK {alias_ref}")
            elif not ad and ei.registry_unreachable(aerr):
                # Issue #5014: an alias the registry would not answer for is not a lag — no
                # registry-side manifest move is asserted for a ref nobody probed successfully.
                inconclusive.append(alias_ref)
                print(f"[pins] ALIAS-UNREACHABLE {alias_ref} ({aerr})")
            else:
                if not ad:
                    reason = "alias resolves no manifest"
                else:
                    reason = f"alias {ad} != committed {resolved[ref][2]}"
                if pending:
                    # Issue #3051: the lane's producer moves the :<variant> alias in the SAME run
                    # that publishes the unique tag, so mid-lane it lags by construction.
                    deferred.append(alias_ref)
                    print(f"[pins] ALIAS-PENDING {alias_ref} ({reason}) behind committed {ref}")
                else:
                    lagged.append(alias_ref)
                    print(f"[pins] ALIAS LAG {alias_ref} ({reason}) behind committed {ref}")
                    # Issue #2996 routing: a lag against a RESOLVED committed pin is a
                    # registry-side manifest move, not a build — emit the [aliasmove]
                    # heal line and never a [select] (dispatching a build for a lag is
                    # the #2996 fire-loop).
                    print(f"[aliasmove] {engine} {variant} "
                          f"{exact_tags(engine, variant).split(':')[-1]} {resolved[ref][2]}")
            # Issue #2988: the engine's `:latest` belongs to its CANONICAL variant
            # cell only — `engine_image.engine_latest_variant` (issue #638), the
            # exact rule `publish_refs` uses to append `:latest`, so publisher and
            # gate never disagree about ownership. Probe `:latest` once per engine,
            # from that cell's iteration; a lag or an absent manifest is an alias
            # lag, and the #2996 routing applies to it too: the `[aliasmove]` line
            # names the canonical cell whose manifest move heals both `:<variant>`
            # and `:latest`.
            if variant != ei.engine_latest_variant(ei.resolve(engine, None, variant)):
                continue  # a non-canonical cell never owns the engine's :latest
            latest_ref = f"{ref.rpartition(':')[0]}:latest"
            ld, lerr = probe(latest_ref)
            if ld and ld == resolved[ref][2]:
                print(f"[pins] LATEST OK {latest_ref}")
            elif not ld and ei.registry_unreachable(lerr):
                # Issue #5014: same rule as the variant alias.
                inconclusive.append(latest_ref)
                print(f"[pins] LATEST-UNREACHABLE {latest_ref} ({lerr})")
            else:
                if not ld:
                    reason = "latest resolves no manifest"
                else:
                    reason = f"latest {ld} != committed {resolved[ref][2]}"
                if pending:
                    deferred.append(latest_ref)
                    print(f"[pins] ALIAS-PENDING {latest_ref} ({reason}) behind committed {ref}")
                else:
                    lagged.append(latest_ref)
                    print(f"[pins] ALIAS LAG {latest_ref} ({reason}) behind committed {ref}")
                    print(f"[aliasmove] {engine} {variant} "
                          f"{exact_tags(engine, variant).split(':')[-1]} {resolved[ref][2]}")
    if ages:
        oldest_age, oldest = max(ages)
        print(f"[pins] publish age: {len(ages)} {what} cell(s) measured against the "
              f"{PUBLISH_FRESHNESS_DAYS}-day window; oldest {oldest_age}d ({oldest}) "
              f"(issue #5873)")
    if aged:
        # Report-only: an aged cell is published, so the gate is not red — it is a
        # cell whose image predates the freshness window and needs a rebuild.
        print(f"[pins] {len(aged)} {what} cell(s) published outside the "
              f"{PUBLISH_FRESHNESS_DAYS}-day freshness window: the [aged] lines name "
              f"them for a coalesced engine-build push=true sweep (issue #5873)")
    if missing:
        print(f"[pins] FAIL {len(missing)} {what} image(s) are not published "
              f"(of {len(tags)} checked): dispatch engine-build with push=true, "
              f"then re-run this check (issue #1622)", file=sys.stderr)
        return 1
    if lagged:
        print(f"[pins] FAIL {len(lagged)} {what} alias(es) lag the committed pin tags "
              f"(of {len(tags)} checked): move each lagging cell's alias with the "
              f"emitted [aliasmove] line (registry-side manifest move, no build — "
              f"issues #2987/#2988/#2996), then re-run this check", file=sys.stderr)
        return 1
    if inconclusive:
        # Issue #5014: an inconclusive gate is not a publish gap and must not be dressed as one.
        print(f"[pins] INCONCLUSIVE {len(inconclusive)} {what} ref(s) the registry could not "
              f"answer for (of {len(tags)} checked): no publish gap is asserted, no tracking "
              f"issue is filed and no build is dispatched for them — re-run the check once the "
              f"registry is reachable", file=sys.stderr)
        return 1
    if deferred:
        # Issue #3051: DEFERRED is not green-by-accidence — the refs are named, the reason names
        # the lane's own producer job, and the green exit means the battery ran after that
        # producer had its window (see `make engine-pins-await` in the CI lane). On main the same
        # finding is the hard failure issue #178 requires.
        print(f"[pins] PINS DEFERRED {len(deferred)} {what} ref(s) await this lane's own "
              f"producer (engine-build-pr-trigger); on main the same finding is a failure "
              f"(issue #3051)")
        return 0
    print(f"[pins] every {what} engine image ({len(tags)}) is published"
          + (" and every arch alias and engine :latest matches its committed tag"
             if alias_check else ""))
    return 0


def check(base: str, root: Path | None = None,
          digest: Callable[[str], tuple[str, str]] | None = None,
          registry: str | None = None,
          pending_mode: bool | None = None,
          alias_check: bool | None = None) -> int:
    """Exit 0 when every repinned engine's exact tag resolves a manifest.

    In a PR lane an unresolved tag THIS change repins is `PINS-PENDING`, not a failure: the
    lane's own producer job (`engine-build-pr-trigger`, a separate workflow the unit battery
    cannot order after) is what publishes it, so demanding its manifest mid-lane measures the
    race instead of the code (issue #3051). `pending_mode=None` reads `ENGINE_PINS_PR_PENDING`
    with a `GITHUB_EVENT_NAME == pull_request` fallback; a `push`/`main` run keeps the hard
    requirement issue #178 states. `alias_check=None` reads the same `ENGINE_PINS_ALIAS` knob
    `check_committed` reads (issue #2987) — unset keeps today's tag-only semantics, and with it
    on a repinned cell's lagging `:<variant>` / `:latest` alias is `ALIAS-PENDING` in a PR lane
    (the producer moves the alias in the same run that publishes the tag) instead of a failure.
    `check_committed` (the `--all` sweep) never defers.
    """
    registry = registry if registry is not None else ei.REGISTRY
    probe = digest if digest is not None else ei.probe_digest
    ids = repinned_engine_ids(base, root)
    if not ids:
        print("[pins] no engine this change repins; nothing to check")
        return 0
    pending = pr_pending_mode() if pending_mode is None else pending_mode
    if alias_check is None:
        alias_check = os.environ.get("ENGINE_PINS_ALIAS", "0").strip().lower() in ("1", "true")
    return _probe([(e, v) for e in ids
                   for v in _enabled_variants(e)], probe, registry, "repinned",
                   alias_check=alias_check, pending=pending)


def check_committed(digest: Callable[[str], tuple[str, str]] | None = None,
                    registry: str | None = None, root: Path | None = None,
                    cells: list[tuple[str, str]] | None = None,
                    patience_seconds: float | None = None,
                    alias_check: bool | None = None,
                    age_check: bool | None = None,
                    sleep: Callable[[float], None] = time.sleep,
                    clock: Callable[[], float] = time.monotonic,
                    age_fetch: Callable[[str], list[dict]] | None = None,
                    age_clock: Callable[[], datetime.datetime] | None = None) -> int:
    """Exit 0 only when EVERY committed enabled engine cell's tag resolves a manifest.

    The committed set, not the repin diff: a cell whose committed tag is absent
    from GHCR is a publish-gap a fresh install hits whether or not a PR moved it
    (issue #2190). `cells` injects the set for tests.

    `patience_seconds=None` reads the knob from `ENGINE_PINS_PATIENCE_SECONDS`
    (issue #2973): `ci-hf-live` sets it to the main CI image-push window so a pin
    whose image lands mid-battery resolves green; every other caller leaves the env
    unset and stays immediate-red. A non-numeric knob value warns and stays 0.

    `alias_check=None` reads the knob from `ENGINE_PINS_ALIAS` (issue #2987):
    `registry-liveness` sets `1` so a committed pin whose `:<variant>` arch alias
    still points at an older digest selects the cell for the moving push; every
    other caller (PR lanes, `ci-hf-live`) leaves it unset and keeps the tag-only
    semantics. `1`/`true` turn it on, `0`/`false`/empty turn it off, anything else
    warns on stderr and stays off. With the knob on the SAME check also gates the
    engine-level `:latest` alias of each engine's canonical variant cell (issue
    #2988, `engine_image.engine_latest_variant` ownership): no second knob exists.
    """
    registry = registry if registry is not None else ei.REGISTRY
    probe = digest if digest is not None else ei.probe_digest
    scope = cells if cells is not None else committed_cells(root)
    if patience_seconds is None:
        raw = os.environ.get("ENGINE_PINS_PATIENCE_SECONDS", "0")
        try:
            patience_seconds = max(0.0, float(raw))
        except ValueError:
            print(f"[pins] WARN ENGINE_PINS_PATIENCE_SECONDS={raw!r} is not a number; "
                  "staying impatient (issue #2973)", file=sys.stderr)
            patience_seconds = 0.0
    if alias_check is None:
        raw = os.environ.get("ENGINE_PINS_ALIAS", "0")
        norm = raw.strip().lower()
        if norm in ("1", "true"):
            alias_check = True
        elif norm in ("", "0", "false"):
            alias_check = False
        else:
            print(f"[pins] WARN ENGINE_PINS_ALIAS={raw!r} is neither on nor off; "
                  "staying without the alias check (issue #2987)", file=sys.stderr)
            alias_check = False
    if age_check is None:
        # Issue #5873: registry-liveness turns the age probe on so an aged published
        # cell is named for a rebuild. Every other lane leaves it off: age never
        # reddens a gate, so no other gate needs the extra registry reads.
        age_raw = os.environ.get("ENGINE_PINS_AGE", "0").strip().lower()
        if age_raw in ("1", "true"):
            age_check = True
        elif age_raw in ("", "0", "false"):
            age_check = False
        else:
            print(f"[pins] WARN ENGINE_PINS_AGE={age_raw!r} is neither on nor off; "
                  "staying without the age check (issue #5873)", file=sys.stderr)
            age_check = False
    if age_fetch is None and age_check:
        age_fetch = _live_version_index
    if not scope:
        print("[pins] no committed engine cells; nothing to check")
        return 0
    return _probe(scope, probe, registry, "committed", patience_seconds, sleep,
                  clock, alias_check=alias_check, age_fetch=age_fetch,
                  age_clock=age_clock)


def _enabled_variants(engine: str) -> list[str]:
    params = json.loads((REPO / "containers" / "engines" / "params" / f"{engine}.json").read_text())
    return [v for v in sorted(params["variants"]) if not ei.disabled(engine, v)]




def report(base: str) -> int:
    ids = repinned_engine_ids(base)
    print(f"[pins] {len(ids)} repinned engine(s) vs {base}: {', '.join(ids) or '-'}")
    return 0


def git_ref_pins(root: Path | None = None) -> list[dict]:
    """Committed params that pin engine SOURCE by git ref: engine, repo, ref, pinned.

    A params file without both `repo` and `pinned` (prebuilt-wheel engines) pins no
    source and is never probed (issue #3529).
    """
    root = root or REPO
    out: list[dict] = []
    for path in sorted((root / "containers" / "engines" / "params").glob("*.json")):
        try:
            params = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError):
            continue
        repo, pinned = params.get("repo"), params.get("pinned")
        if repo and pinned:
            out.append({"engine": params.get("id", path.stem), "repo": repo,
                        "ref": params.get("ref", ""), "pinned": pinned})
    return out


def _github_api(path: str) -> tuple[int | None, str]:
    """Anonymous GET of an api.github.com path -> (status, body); None status = no answer."""
    url = f"https://api.github.com/{path.lstrip('/')}"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "llgenie-engine-pins (issue #3529)"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, resp.read().decode(errors="replace")
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode(errors="replace") if exc.fp is not None else ""
    except (urllib.error.URLError, OSError) as exc:
        return None, f"upstream unreachable: {exc}"


def github_commit_exists(repo: str, ref: str, pinned: str) -> tuple[bool | None, str]:
    """Does the upstream repo still have the pinned source? (#3529; probe-injectable.)

    Accepts the repo as a full URL or a bare `owner/name`. (True, "") resolves,
    (False, reason) is a gone commit AND a gone ref, and (None, reason) means
    upstream never answered (rate limit, 5xx, dropped connection): an inconclusive
    probe asserts neither a dangling pin nor a clean one. The commits endpoint
    answers an annotated-tag pin with 422 "No commit found for SHA" — the sha is
    the tag OBJECT, not a commit — so every miss is checked against the ref itself
    (git/refs/tags/<ref>) before it is called dangling. Measured: sgl-project/sglang
    v0.5.23's pinned tag object 422s on /commits and 200s on git/refs/tags. The
    anonymous endpoint needs no token, matching how `_digest_http` probes the
    registry without one.
    """
    if repo.startswith("https://github.com/"):
        owner_name = repo[len("https://github.com/"):].strip("/")
    elif "/" in repo:
        owner_name = repo.strip("/")
    else:
        return None, f"no upstream probe defined for {repo!r} (issue #3529)"
    status, _ = _github_api(f"repos/{owner_name}/commits/{pinned}")
    if status == 200:
        return True, ""
    if status in (404, 422):
        if ref:
            ref_status, ref_body = _github_api(f"repos/{owner_name}/git/refs/tags/{ref}")
            if ref_status == 200:
                try:
                    obj = json.loads(ref_body)
                except (json.JSONDecodeError, TypeError):
                    obj = {}
                if obj.get("sha") == pinned or obj.get("object", {}).get("sha") == pinned:
                    return True, "tag ref still resolves"
        return False, f"HTTP {status}: neither the pinned commit nor its ref exists upstream"
    return None, f"HTTP {status if status is not None else 'no answer'}: upstream did not answer"


def check_sources(pins: list[dict],
                  probe: Callable[[str, str, str], tuple[bool | None, str]] = github_commit_exists) -> int:
    """Exit 1 when a git-ref pin names a source upstream no longer has (issue #3529).

    Each distinct (repo, pinned) is probed once, even when several cells fork the
    same engine. A transient failure is INCONCLUSIVE — it never reddens and never
    claims the pin is verified.
    """
    if not pins:
        print("[pins] no git-ref pins in scope; nothing to check")
        return 0
    seen: set[tuple[str, str]] = set()
    dangling = 0
    for pin in pins:
        key = (pin["repo"], pin["pinned"])
        if key in seen:
            continue
        seen.add(key)
        ok, err = probe(pin["repo"], pin["ref"], pin["pinned"])
        upstream = pin["repo"].removeprefix("https://github.com/")
        where = f"{upstream}@{pin['ref']}" if pin["ref"] else upstream
        if ok:
            print(f"[pins] SOURCE OK {pin['engine']} pinned {pin['pinned'][:12]} ({where})")
        elif ok is False:
            dangling += 1
            print(f"[pins] SOURCE DANGLING {pin['engine']} ref={pin['ref'] or '-'} "
                  f"pinned {pin['pinned']} ({where}) — {err} (issue #3529)")
        else:
            print(f"[pins] SOURCE UNREACHABLE {pin['engine']} pinned {pin['pinned'][:12]} "
                  f"({where}): {err} — not asserting a dangling pin (issue #3529)")
    if dangling:
        print(f"[pins] FAIL {dangling} git-ref pin(s) name a commit upstream no longer "
              "has: re-pin the engine to a commit that exists, or the next rebuild dies "
              "mid-clone (issue #3529)", file=sys.stderr)
        return 1
    print(f"[pins] {len(seen)} git-ref pin(s) probed against upstream (issue #3529)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("check", "check-sources", "report"), nargs="?", default="check")
    ap.add_argument("--base", default="")
    ap.add_argument("--all", action="store_true",
                    help="verify EVERY committed enabled engine cell's tag, not just engines this change repins")
    args = ap.parse_args(argv)
    base = base_ref.resolve_base(explicit=args.base, quiet=True)
    if args.cmd == "report":
        return report(base)
    if args.cmd == "check-sources":
        all_pins = git_ref_pins()
        if args.all:
            return check_sources(all_pins)
        scope = set(repinned_engine_ids(base))
        return check_sources([p for p in all_pins if p["engine"] in scope])
    if args.all:
        # The `ALL=1` fleet gate (#2190) and the dispatch step's `[select]`/`[aged]`
        # contract both come from the committed sweep. Routing `--all` into the
        # repin-diff instead makes every scheduled fleet gate vacuously green, which
        # is how publish gaps stop being swept at all (issue #5873).
        return check_committed()
    return check(base)


if __name__ == "__main__":
    sys.exit(main())

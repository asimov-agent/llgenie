#!/usr/bin/env python3
"""Is each `~/bin/llgenie-engine-*` launcher the one the committed params say it should be?

`make engine-launchers` WRITES those scripts, and each embeds a content-addressed image
tag `:<pin[:8]>-<params_hash8>-<variant>`. Nothing compared that tag with the committed
params afterwards, so an engine pin could move and a launcher keep naming the old image:
the host then runs last month's engine and `--version` reports it happily, or a fresh
install fails hard on a tag nobody pushed, with the error pointing at the registry
instead of at the pin drift (issue #842; the same class as #178's "invariant with no
gate").

The tag hashes FOUR inputs, not just the params: the variant's params, its committed
Dockerfile, `containers/engines/entrypoint.sh` and `scripts/engine_runner.py`
(`engine_skills._image_inputs`). A checkout that differs in any of them — a branch editing the
runner, an uncommitted params edit — computes a different tag, so compare against the tree you
intend to install from and expect every launcher to look stale on a branch that touches the
runner.

**The expected tag comes from the launcher writer itself** — `install_engine_launchers.
install_plan()`, the one place that builds the (engine, variant, tag) list `install`
uses. A second copy of the tag formula would agree today and disagree later, which is
exactly the defect this check exists to catch.

Outcomes per engine:
  OK        launcher present and naming the expected tag
  STALE     launcher present and naming a different tag  -> FAIL, both tags and both pins
  MISSING   no launcher in the bin dir
              -> informational: a host may legitimately have none, CI has none (a fresh
                 checkout has no launchers at all), so a missing launcher NEVER reds by
                 itself. But see REQUIRED below — the launcher a host has already adopted.
  REQUIRED  a CORE launcher that the host has already opted into llgenie for but is missing
            -> FAIL. Discrimination: on a host with ZERO launchers (CI, an uninstalled
            machine) every missing launcher is informational and the check exits 0; once the
            bin dir holds even one launcher, the CORE pair `make install` always writes
            (llama.cpp, llama.cpp-prism) becomes REQUIRED, and a partial install missing them
            is a real defect. The contract is named per row by `required_for`.
  NOT PUBLISHED  with --check-registry: no manifest resolves for the expected tag -> FAIL

The REQUIRED/informational split exists so the check's exit code means something: `check` on a
fresh host (CI, an uninstalled machine) must exit 0 — every missing launcher is informational
there — while a host that has opted into llgenie and is missing the default launcher pair is a
broken install. A stale launcher still reds everywhere.

No container is started and the default run touches no network. `--check-registry` is
the only thing that talks to a registry, and it is opt-in so CI never depends on GHCR.

Usage:
    python3 scripts/check_engine_launchers.py check            # exit 1 on a stale launcher
    python3 scripts/check_engine_launchers.py check --check-registry
    python3 scripts/check_engine_launchers.py check --arch all --check-registry
    python3 scripts/check_engine_launchers.py report           # print what it compares
    python3 scripts/check_engine_launchers.py drift            # HOST gate: name old -> committed
                                                              # tag per stale launcher, check GHCR,
                                                              # exit 1 on drift (issue #3172)

`drift` is the host-side serving-drift gate (`make check-engine-serving-drift`): unlike the CI
`check` step, it is meant to be run ON a machine that has launchers installed, and it prints each
stale launcher's exact old tag and expected committed tag to stdout so the drift is reportable.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import engine_image as ei  # noqa: E402
import install_engine_launchers as iel  # noqa: E402  (the launcher WRITER: one formula)

#: The writer emits `IMAGE="${LLGENIE_IMAGE:-<tag>}"`; read exactly that default.
_IMAGE_LINE = re.compile(r'^\s*IMAGE="\$\{LLGENIE_IMAGE:-([^}]+)\}"\s*$', re.MULTILINE)


def launcher_path(bindir: Path, engine: str) -> Path:
    return bindir / iel.script_name(engine)


def launcher_tag(path: Path) -> str:
    """The tag the launcher script carries in its `IMAGE=` default, or '' when absent."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return ""
    match = _IMAGE_LINE.search(text)
    return match.group(1) if match else ""


def tag_parts(tag: str) -> tuple[str, str, str]:
    """(pin, params-hash, variant) of `llgenie/x:<pin8>-<hash8>-<variant>`; blanks when'."""
    tail = tag.rsplit(":", 1)[-1] if tag else ""
    parts = tail.split("-")
    return (parts[0], parts[1], "-".join(parts[2:])) if len(parts) >= 3 else (tail, "", "")


def tag_pin(tag: str) -> str:
    """The engine pin a content-addressed tag names."""
    return tag_parts(tag)[0]


def expected(arch: str) -> list[dict]:
    """The (engine, variant, tag) list `install` would write — from the writer itself."""
    return [e for e in iel.install_plan(arch, ["all"]) if e.get("variant")]


def required_for(arch: str) -> set[str]:
    """The launchers a host that has opted into llgenie MUST have on this backend — the CORE
    pair `make install` always writes (`iel.CORE_ENGINES`), intersected with the rows that
    actually have an image for `arch`. Every other engine's launcher is informational: it is
    pulled on demand, so a host may legitimately have none. Named per row so the contract lives
    in one place and the sweep's exit code is checked against it (issue #2296).
    """
    rows = expected(arch)
    core_ids = set(iel.CORE_ENGINES)
    return {r["engine"] for r in rows if r["engine"] in core_ids}


def _runtime_manifest(ref: str) -> tuple:
    """(digest, reason) from the container runtime's manifest inspect, never a pull."""
    r = subprocess.run([ei.RUNTIME, "manifest", "inspect", ref], capture_output=True, text=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    if r.returncode == 0:
        # The runtime reached the registry and found the manifest. Its body is the digest
        # when it prints one; a bare success still means the tag resolves (issue #5014).
        return (getattr(r, "stdout", "") or "").strip() or "manifest present", ""
    err = (getattr(r, "stderr", "") or "").strip()
    if "not found" in err.lower() or "manifest unknown" in err.lower():
        return "", f"{ei.MANIFEST_UNKNOWN} ({err[:120]})"
    # Issue #5014: a runtime that errored without saying the manifest is absent did not
    # answer — that is a reachability failure, not evidence of a missing tag.
    return "", f"{ei.UNREACHABLE}: {err or f'manifest inspect exited {r.returncode}'}"[:200]


def manifest_probe(tag: str) -> tuple:
    """(digest, reason) for a launcher tag's registry manifest. Never pulls, never builds.

    The reason is classified (issue #5014): only `manifest unknown` is a publish gap; a
    runtime that errored without naming an absent manifest is `registry unreachable` and
    is retried before any verdict. `manifest_resolves` kept the bool for callers that only
    care about "did it resolve".
    """
    if not ei.REGISTRY:
        return "", f"{ei.UNREACHABLE}: LLGENIE_REGISTRY is not set"
    return ei.probe_digest(f"{ei.REGISTRY}/{tag}", digest=_runtime_manifest)


def manifest_resolves(tag: str) -> bool:
    """Does a registry manifest resolve for this tag? Never pulls, never builds."""
    return bool(manifest_probe(tag)[0])


def _host_opted_in(bindir: Path, arch: str) -> bool:
    """True when the host has installed at least one of the CORE launchers `make install` always
    writes — the signal that it opted into the DEFAULT install set (vs a machine that only
    pulled an on-demand engine, or CI / an uninstalled host where none is expected). Once the
    CORE pair is partially present, the other half is REQUIRED (issue #2296)."""
    if not bindir.exists():
        return False
    required = required_for(arch)
    return any(launcher_path(bindir, engine).exists() for engine in required)


def check(bindir: Path, arch: str, check_registry: bool = False, name_drift: bool = False) -> int:
    rows = expected(arch)
    if not rows:
        print(f"[launchers] no engine params for {arch}: nothing to compare")
        return 0
    if name_drift:
        print(f"[serving-drift] bin {bindir} arch {arch}: comparing installed launchers "
              "with committed engine params")
    required = required_for(arch)
    opted_in = _host_opted_in(bindir, arch)
    stale, unpublished, required_missing = [], [], []
    inconclusive = []
    ok = missing = 0
    for row in rows:
        engine, want = row["engine"], row["tag"]
        path = launcher_path(bindir, engine)
        if not path.exists():
            missing += 1
            # informational when the host has no launchers at all (CI, a fresh machine), or when
            # the engine is an on-demand one; REQUIRED when a host that HAS opted into the CORE
            # pair is missing the other half — a partial default install it cannot serve.
            req = engine in required and opted_in
            bucket = "REQUIRED" if req else "informational"
            print(f"[launchers] no launcher for {engine} ({path}) - {bucket}: "
                  f"{'an opted-in host is missing a CORE launcher `make install` always writes' if req else 'a host may legitimately have none, CI has none'}")
            if req:
                required_missing.append((engine, want))
            continue
        have = launcher_tag(path)
        if not have:
            stale.append((engine, "", want))
            if name_drift:
                print(f"[serving-drift] SERVING DRIFT {engine} '' -> {want}")
            print(f"[launchers] STALE {engine}: {path} carries no IMAGE= line; expected {want}")
            continue
        if have != want:
            stale.append((engine, have, want))
            if name_drift:
                print(f"[serving-drift] SERVING DRIFT {engine} {have} -> {want}")
            print(f"[launchers] STALE {engine}: launcher tag {have} (pin {tag_pin(have)}) != "
                  f"expected {want} (pin {tag_pin(want)}): re-run `make engine-launchers "
                  f"ENGINES={engine}`")
            continue
        ok += 1
        print(f"[launchers] OK {engine} -> {want}")
    if check_registry:
        for row in rows:
            digest, reason = manifest_probe(row["tag"])
            if digest:
                continue
            if ei.registry_unreachable(reason):
                # Issue #5014: the registry never answered. No publish gap is asserted and no
                # tracking issue is filed for a ref nobody successfully probed.
                inconclusive.append((row["engine"], row["tag"]))
                print(f"[launchers] UNREACHABLE {row['engine']}: {row['tag']} - the registry "
                      f"never answered ({reason})")
            else:
                unpublished.append((row["engine"], row["tag"]))
                print(f"[launchers] NOT PUBLISHED {row['engine']}: {row['tag']} resolves no manifest "
                      f"({ei.REGISTRY or 'no registry'})")
    summary = f"[launchers] {ok} ok, {len(stale)} stale, {missing} missing"
    if required_missing:
        summary += f" ({len(required_missing)} REQUIRED)"
    if check_registry:
        summary += f", {len(unpublished)} not published"
        if inconclusive:
            summary += f", {len(inconclusive)} inconclusive (registry unreachable)"
    print(summary + (f" (arch {arch})" if rows else ""))
    if name_drift:
        print(f"[serving-drift] {len(stale)} stale, {len(unpublished)} not published, "
              f"{len(required_missing)} REQUIRED missing (arch {arch})")
    if inconclusive:
        print(f"[launchers] {len(inconclusive)} tag(s) the registry could not be reached for: "
              f"{', '.join(f'{e}:{t}' for e, t in inconclusive)} - the gate cannot certify them, "
              f"so it reports red without claiming a publish gap (issue #5014)", file=sys.stderr)
    if stale or unpublished or required_missing or inconclusive:
        for engine, have, want in stale:
            hp, hh, hv = tag_parts(have)
            wp, wh, wv = tag_parts(want)
            what = ("an older pin" if hp != wp else "other params (same pin)" if hh != wh
                    else "another variant")
            print(f"[launchers] stale launcher names {what}: {engine} launcher "
                  f"pin={hp or '(none)'} params={hh or '(none)'} variant={hv or '(none)'} -> "
                  f"expected pin={wp} params={wh} variant={wv}", file=sys.stderr)
        for engine, _want in required_missing:
            print(f"[launchers] REQUIRED missing: {engine} launcher is absent on a host that has "
                  f"installed llgenie launchers; run `make engine-launchers ENGINES={engine}`",
                  file=sys.stderr)
        return 1
    return 0


def report(bindir: Path, arch: str) -> int:
    rows = expected(arch)
    print(f"[launchers] host arch {arch}; {len(rows)} engine(s) with an image for it")
    for row in rows:
        path = launcher_path(bindir, row["engine"])
        have = launcher_tag(path) if path.exists() else "(no launcher)"
        mark = "ok" if have == row["tag"] else ("missing" if not path.exists() else "STALE")
        print(f"  {row['engine']:<28} [{row['variant']:<6}] {mark:<8} expected {row['tag']}")
        if have != "(no launcher)":
            print(f"  {'':<28} {'':<8} {'':<8} launcher {have}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("cmd", choices=("check", "report", "drift"), nargs="?", default="check")
    ap.add_argument("--bin", default=os.environ.get("BIN") or str(Path.home() / "bin"),
                    help="the bin dir the launchers live in (default: ~/bin, or $BIN)")
    ap.add_argument("--arch", default="",
                    help="cpu|cuda|rocm|vulkan|all (default: this host's; all sweeps every backend of one engine)")
    ap.add_argument("--check-registry", action="store_true",
                    default=os.environ.get("CHECK_REGISTRY", "") not in ("", "0", "false"),
                    help="also fail a tag no registry manifest resolves (default: no network)")
    args = ap.parse_args(argv)
    bindir = Path(args.bin).expanduser()
    arches = list(ei.CI_VARIANTS) if args.arch == "all" else [args.arch or iel.detected_arch()]
    if args.cmd == "report":
        return max(report(bindir, a) for a in arches)
    # `drift` is the HOST gate (`make check-engine-serving-drift`): a host verdict that never
    # consults GHCR cannot prove the committed tags are actually servable (issue #3172).
    registry = args.check_registry or args.cmd == "drift"
    return max(check(bindir, a, registry, args.cmd == "drift") for a in arches)


if __name__ == "__main__":
    sys.exit(main())

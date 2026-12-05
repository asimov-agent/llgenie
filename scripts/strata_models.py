#!/usr/bin/env python3
"""Strata's own model map, vendored as data/strata_models.json (OpenSpec
fix-engine-model-download-map).

Strata (github.com/Niko1221/Strata) runs only the GGUF files its setup.py names:
MODELS (the sizes), FAMILIES (who publishes them, the repo and the shard file
pattern) and HF_REVISIONS (the pinned Hub revision of each repo). llgenie must
download exactly those files, so it reads this copy instead of guessing from a
quant name. The copy is made by importing setup.py at the engine's pinned commit
(the skill's `pinned`), never edited by hand:

  strata_models.py sync        [--src DIR]  clone the pinned ref (or use DIR); resolve its setup.py
                                             at the root or under terminal/ (#3044), write the json
                                             AND vendor the file it read into data/vendor/strata/
                                             (+ manifest with its checkout-relative source_path)
  strata_models.py check       [--out F] [--vendor DIR]
                                             hermetic (issue #519): exit 1 when the json
                                             differs from the VENDORED pinned setup.py;
                                             never runs git, never reaches the network
  strata_models.py check-live  [--src DIR]  the explicit upstream audit: clone the pinned
                                             ref (or use DIR) and compare the LIVE setup.py

The split is the recorded answer to #519: `make ci-unit`'s `make check-strata-models`
used to shallow-fetch the pinned commit every lane run, so a GitHub hiccup reddened the
gate while the tree was fine — the #437 failure walking back in through a sibling step.
The fetch survives as `make check-strata-models-live` (`check-live`), a named target a
human or a bump lane runs on purpose.

Stdlib only.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import inspect
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "data" / "strata_models.json"
VENDOR = REPO / "data" / "vendor" / "strata"
SKILL = REPO / "skills" / "engines" / "strata" / "SKILL.md"
HF_URL = re.compile(r"^https?://[^/]+/(?P<repo>[^/]+/[^/]+)/resolve/(?P<rev>[0-9a-f]{40})/(?P<sub>.*)$")

# Strata moved its model map out of the checkout root in v0.2.16 (issue #3044): the map is at
# terminal/setup.py from there on. Both layouts are live in the wild — the committed pin may still
# carry the root file while an engine bump re-clones at a newer pin — so the source is RESOLVED,
# never assumed. The vendor flattens whichever file was read to its canonical setup.py name.
SETUP_CANDIDATES = ("setup.py", "terminal/setup.py")


def setup_path(src: Path) -> Path:
    """The model-map setup.py in a Strata checkout, root first then terminal/."""
    tried = []
    for rel in SETUP_CANDIDATES:
        candidate = src / rel
        if candidate.is_file():
            return candidate
        tried.append(str(candidate))
    raise SystemExit(f"[strata-models] no Strata setup.py in {src}: tried {', '.join(tried)}; "
                     "Strata moved the model map to terminal/setup.py from v0.2.16")


def module_roots(src: Path) -> list[Path]:
    """Where setup.py's sibling imports live: its own directory first, checkout root as fallback."""
    roots = [setup_path(src).parent]
    if roots[0].resolve() != src.resolve():
        roots.append(src)
    return roots


def pinned() -> tuple[str, str, str]:
    """(repo url, ref, pinned sha) of the Strata skill."""
    text = SKILL.read_text()
    get = lambda k: re.search(rf"^{k}:\s*(\S+)", text, re.M).group(1)  # noqa: E731
    return get("repo"), get("ref"), get("pinned")


def checkout(dest: Path) -> Path:
    """Strata at the skill's pinned commit in `dest` (a shallow fetch of that sha)."""
    url, _ref, sha = pinned()
    if not (dest / ".git").exists():
        subprocess.run(["git", "init", "-q", str(dest)], check=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    subprocess.run(["git", "-C", str(dest), "fetch", "-q", "--depth", "1", url, sha], check=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    subprocess.run(["git", "-C", str(dest), "checkout", "-q", sha], check=True)  # proc-allow: direct subprocess call site, tracked remainder for issue #797 (migrate onto scripts/proc.py in a per-module batch)
    return dest


def load_setup(src: Path):
    """Import Strata's setup.py as a module (it only runs main() as __main__).

    Two disciplines the vendored hermetic check (#519) needs: the directory holding the setup.py we
    found goes on `sys.path` (from v0.2.16 that is `terminal/`, whose sibling imports are
    `terminal/strata_control/*`), with the checkout root only as a fallback, and the previous
    run's `strata_control` is evicted from `sys.modules` first, so a fixture tree, the live
    checkout and the vendor each import their own copy instead of reusing whoever imported first.
    No bytecode is written: the vendor tree must stay exactly the committed file set.
    """
    roots = module_roots(src)
    spec = importlib.util.spec_from_file_location("strata_setup", setup_path(src))
    mod = importlib.util.module_from_spec(spec)
    stale = [k for k in sys.modules if k == "strata_control" or k.startswith("strata_control.")]
    for k in stale:
        del sys.modules[k]
    for root in reversed(roots):  # first root ends up at sys.path[0]
        sys.path.insert(0, str(root))
    no_bc = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = no_bc
        for root in roots:
            sys.path.remove(str(root))
    return mod


def _plain(v):
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v


def _positive_int(v) -> bool:
    """A context length is a positive int; `True`/`1.0`/`"262144"` are not one."""
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def trained_window(mod, src: Path) -> int:
    """The context length the pinned setup.py says the model was TRAINED for (#243).

    Read from the source, never from a llgenie literal: a module-level constant if the
    pin has one, otherwise the `trained` default of the rope-extension functions — the
    very code that decides when a context needs scaling, so it is the number the engine
    itself treats as the trained length (`CONTEXTS` is the ladder, `trained` is its ceiling).
    A pin that names no trained length is a loud failure, not a guessed default: a map
    with a made-up window would let a launch ask for a context the model never saw.
    """
    for name in ("TRAINED_CONTEXT", "MODEL_TRAINED", "TRAINED"):
        v = getattr(mod, name, None)
        if _positive_int(v):
            return v
    for fn_name in ("derived_factor", "resolve_rope"):
        fn = getattr(mod, fn_name, None)
        if not callable(fn):
            continue
        param = inspect.signature(fn).parameters.get("trained")
        if param is not None and isinstance(param.default, int) and not isinstance(param.default, bool) and param.default > 0:
            return param.default
    raise SystemExit(f"[strata-models] {src} names no trained context window: it carries no "
                     f"TRAINED_CONTEXT constant and neither derived_factor nor resolve_rope "
                     f"takes a trained length; run `make sync-strata-models` against the pin "
                     f"whose setup.py names one")


def context_ladder(mod) -> list[int]:
    """The context sizes the pinned setup.py offers, as it lists them (order kept)."""
    return [c for c in getattr(mod, "CONTEXTS", []) or [] if _positive_int(c)]


def extract(src: Path) -> dict:
    """The download-relevant part of setup.py's tables, with each family's hf URL split
    into repo / revision / subfolder template (`{q}` = the size), and each family's served
    context window (#243) taken from the same source."""
    s = load_setup(src)
    trained = trained_window(s, setup_path(src))
    ladder = context_ladder(s)
    fams = {}
    for name, fam in s.FAMILIES.items():
        hf = fam.get("hf")
        if hf is None:
            # A family with no Hub URL is legitimate — a vendor-hosted or download-free family
            # (Strata's `nvfp4` carries mmproj_sha256 / ready instead). Demanding an `hf` here
            # made EVERY Strata bump die on `KeyError: 'hf'` the moment upstream added one
            # (issue #416). Describe it as not Hub-downloadable, so the runtime can skip it.
            fams[name] = {"title": fam.get("title", name), "hub": False,
                          "file": fam.get("file"), "shards": fam.get("shards", 2),
                          "experimental": bool(fam.get("experimental")),
                          "context": fam.get("context", trained),
                          "context_options": ladder}
            continue
        m = HF_URL.match(str(hf))
        if not m:
            raise SystemExit(f"[strata-models] FAMILIES[{name}].hf is not a pinned Hub URL: {hf}")
        # The key order is the committed file's order: `check` compares TEXT, so a reordering
        # would red `make check-strata-models` at the current pin for no data reason.
        fams[name] = {"title": fam.get("title", name), "repo": m["repo"], "revision": m["rev"],
                      "subdir": m["sub"], "file": fam.get("file"),
                      "shards": fam.get("shards", 2),
                      "experimental": bool(fam.get("experimental")),
                      "context": fam.get("context", trained),
                      "context_options": ladder}
    models = {}
    for size, d in s.MODELS.items():
        models[size] = {"download_gb": d["download_gb"], "ram_gb": d["ram_gb"],
                        "families": list(d.get("families", ("qwen", "swift"))),
                        "experimental": bool(d.get("experimental")),
                        **({"file": d["file"]} if d.get("file") else {}),
                        **({"shards": d["shards"]} if d.get("shards") else {}),
                        # v0.2.15 added per-model Hub overrides: `quant` is the name the files
                        # and folder carry on the Hub when it differs from the catalog name
                        # (setup.py model_quant; UNSLOTH_V31_IQ4_XS's catalog name is
                        # UD-IQ4_XS-v31 but its shards live in UD-IQ4_XS/), and `revision` is
                        # the commit they live at when it is not the family's pinned one
                        # (setup.py model_url; the v31 set sits at UNSLOTH_V31_REVISION).
                        # Dropping them made llgenie build names for a directory the Hub does
                        # not have, for a set that does not exist at the family revision.
                        **({"quant": d["quant"]} if d.get("quant") else {}),
                        **({"revision": d["revision"]} if d.get("revision") else {})}
    url, ref, sha = pinned()
    return {"_generated_by": "make sync-strata-models (scripts/strata_models.py) - do not edit",
            "source": f"{url}/blob/{sha}/setup.py", "ref": ref, "pinned": sha,
            "hf_revisions": _plain(s.HF_REVISIONS), "families": fams, "models": models}


def family_shape_problems(families: dict) -> list[str]:
    """Every way a family table breaks "Hub-hosted unless explicitly not-Hub".

    A family is either Hub-hosted — a `repo`, its `revision` and its `subdir`, and no `hub` key at
    all — or explicitly not-Hub: `hub` is `False` and there is no repo/revision/subdir to build a
    URL from. Never both, never neither. WHICH families land in the second shape is the pinned
    setup.py's decision (`nvfp4` has no `hf` at v0.2.4 and none at v0.1.43), so the set is read from
    the map, never from a list here. Returns the problems by family name; empty means well-formed.
    """
    problems = []
    for name, fam in families.items():
        if fam.get("hub") is False:
            if fam.get("repo"):
                problems.append(f"{name}: marked not-Hub (`hub: false`) but carries a repo")
            for key in ("revision", "subdir"):
                if key in fam:
                    problems.append(f"{name}: marked not-Hub (`hub: false`) but carries `{key}`")
        elif "hub" in fam:
            problems.append(f"{name}: carries a `hub` key but is Hub-hosted "
                            "(only `hub: false` is ever written)")
        elif not fam.get("repo"):
            problems.append(f"{name}: neither a repo nor `hub: false`")
        else:
            # `subdir` may be "" (a family published at the repo root — Strata's `swift` is) but
            # it must be PRESENT: an absent one means the URL was never split.
            for key in ("revision", "subdir"):
                if key not in fam:
                    problems.append(f"{name}: Hub-hosted but no `{key}`")
            if not fam.get("revision"):
                problems.append(f"{name}: Hub-hosted but its `revision` is empty")
    return problems


def family_window_problems(families: dict) -> list[str]:
    """Every way a family table loses the context window it was generated with (#243).

    A family MUST carry `context`, a positive integer: the trained window the pinned
    setup.py names. A missing or non-positive one means the map was hand-edited, generated
    from a source that names no window, or left behind by a bump — all of which are drift
    the check exists to catch. `context_options`, when present, MUST be a list of positive
    integers (the ladder the engine offers); its contents are the pin's business, its shape
    is the check's.
    """
    problems = []
    for name, fam in families.items():
        ctx = fam.get("context")
        if ctx is None:
            problems.append(f"{name}: carries no `context` (the trained window the source names)")
        elif not _positive_int(ctx):
            problems.append(f"{name}: `context` is {ctx!r}, not a positive integer")
        opts = fam.get("context_options")
        if opts is not None:
            if not isinstance(opts, list) or not all(_positive_int(c) for c in opts):
                problems.append(f"{name}: `context_options` is not a list of positive integers")
    return problems


def _src(arg: str | None, tmp: str) -> Path:
    return Path(arg) if arg else checkout(Path(tmp) / "strata")


def _copy_module(roots: list[Path], vendor_dir: Path, name: str) -> bool:
    """Copy one importable module (or package `__init__`) from the resolved source dirs.

    A pinned setup.py puts its own directory AND `tools/` on `sys.path` (v0.2.28's
    `import download_source` comes from `terminal/tools/download_source.py`, issue #3543),
    so a sibling is looked for in both places, not just beside setup.py.
    """
    rel = Path(name.replace(".", "/"))
    for root in roots:
        for base in (root, root / "tools"):
            mod_f, pkg_init = base / f"{rel}.py", base / rel / "__init__.py"
            if mod_f.exists():
                (vendor_dir / f"{rel}.py").parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(mod_f, vendor_dir / f"{rel}.py")
                return True
            if pkg_init.exists():
                (vendor_dir / rel).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(pkg_init, vendor_dir / rel / "__init__.py")
                return True
    return False


def _under_root(path: str, roots: list[Path]) -> bool:
    """Is this path inside one of the given roots?"""
    try:
        p = Path(path).resolve()
    except (OSError, ValueError):
        return False
    return any(p.is_relative_to(root) for root in roots)


def _installed_dirs() -> list[Path]:
    """Every directory the interpreter's own libraries live in (venv, base python, site-packages)."""
    dirs = [Path(sys.prefix), Path(sys.base_prefix)]
    try:
        import site
        dirs.extend(Path(p) for p in site.getsitepackages())
    except (ImportError, AttributeError):
        pass
    return [d for d in dirs if d]


_INSTALLED = _installed_dirs()


def _isolate_vendor_modules(vendor_dir: Path) -> None:
    """Leave only the vendor's own modules importable, so the probe proves the vendor.

    `sync` reads the map from the checkout first, and the pinned setup.py puts its own `tools/`
    on `sys.path` (issue #3543) - an entry that stays on the path after `load_setup` returns. Any
    project-local module already in `sys.modules` (from the checkout, or from an earlier fixture)
    would let this probe pass on a vendor that never received the file; the hermetic `check` then
    reds in a clean process on exactly the module `sync` never copied (#519). The interpreter's
    own libraries are left in place: the vendor imports them, and dropping them would purge
    `warnings` out from under the running test runner.
    """
    here = Path(__file__).resolve()
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None)
        if f is None or name == "__main__" or Path(f).resolve() == here:
            continue
        if _under_root(f, [vendor_dir]) or _under_root(f, _INSTALLED):
            continue
        del sys.modules[name]


def vendor(src: Path, vendor_dir: Path) -> None:
    """Commit the very source the map was derived from, plus the manifest that pins it.

    Written only by `sync`. The vendored pair is the source and the proof together: the map
    must derive from EXACTLY these bytes, and `check` can prove "these bytes are the skill pin's
    bytes" from the manifest alone — same pin, every file hashes to its recorded sha256.

    The vendor is not just `setup.py`: the pinned setup.py imports its sibling package at module
    level (`from strata_control import acquisition, tls, netpolicy, atomic` — #3722 TLS pinning),
    so importing it needs that import surface. The map file itself is RESOLVED (root `setup.py` else
    `terminal/setup.py`, #3044) and copied from wherever it was found, flattened to the vendor's
    canonical `setup.py`; the manifest records its checkout-relative `source_path`. `sync`
    discovers the import surface by importing the vendored setup.py from the vendor dir alone,
    copying whatever module the interpreter asks for next from the resolved source directories,
    until the import succeeds. That keeps the vendor the MINIMAL tree that reproduces the map,
    and a stale/tampered vendor fails the check loudly rather than quietly importing from
    somewhere else.
    """
    url, ref, sha = pinned()
    setup_p, roots = setup_path(src), module_roots(src)
    if vendor_dir.exists():
        shutil.rmtree(vendor_dir)
    vendor_dir.mkdir(parents=True)
    shutil.copyfile(setup_p, vendor_dir / "setup.py")
    for _ in range(200):  # a bounded convergence, not a fallback: exhaustion is a loud failure
        # Only the vendor may satisfy the import: the checkout's own `tools/` is still on
        # sys.path from the map read, and a module left in sys.modules by an earlier import
        # would let this probe pass on a vendor that never received the file (issue #3543).
        sys.path[:] = [p for p in sys.path if not _under_root(p, roots)]
        _isolate_vendor_modules(vendor_dir)
        try:
            extract(vendor_dir)
            break
        except ModuleNotFoundError as exc:
            missing = exc.name or str(exc)
            if not _copy_module(roots, vendor_dir, missing):
                raise SystemExit(f"[strata-models] sync cannot vendor the import surface setup.py "
                                 f"needs: {missing!r} is not importable from {roots}")
        except ImportError as exc:
            m = re.search(r"cannot import name '(\w+)' from '([\w.]+)'", str(exc))
            if not m or not _copy_module(roots, vendor_dir, f"{m[2]}.{m[1]}"):
                raise SystemExit(f"[strata-models] sync cannot vendor the import surface setup.py "
                                 f"needs: {exc}")
    else:
        raise SystemExit("[strata-models] sync: the vendored import surface did not converge; "
                         "setup.py's module-level imports need more than 200 modules")
    files = sorted(p.relative_to(vendor_dir).as_posix()
                   for p in vendor_dir.rglob("*") if p.is_file())
    (vendor_dir / "manifest.json").write_text(json.dumps({
        "_generated_by": "make sync-strata-models (scripts/strata_models.py) - do not edit",
        "url": url, "ref": ref, "pinned": sha,
        "source_path": setup_p.relative_to(src).as_posix(),
        "files": {f: hashlib.sha256((vendor_dir / f).read_bytes()).hexdigest() for f in files},
    }, indent=2) + "\n")


def hermetic_src(vendor_dir: Path) -> Path | None:
    """The vendor chain `check` reads instead of fetching (#519), or None + the named failure.

    Four assertions, each naming `make sync-strata-models` as the repair: the pair exists; its
    manifest pin equals the skill's pin (a bump that forgot to re-vendor is a stale vendor, not
    a green check); every recorded file hashes to its sha256 (a hand-edit of a vendored file is
    a tamper, not a source); and the tree carries no file the manifest did not record (an extra
    module could smuggle an import the pinned source never ran).
    """
    _url, _ref, sha = pinned()
    setup_p, man_p = vendor_dir / "setup.py", vendor_dir / "manifest.json"
    if not setup_p.exists() or not man_p.exists():
        print(f"[strata-models] FAIL {vendor_dir} carries no committed setup.py/manifest; "
              "run `make sync-strata-models`", file=sys.stderr)
        return None
    try:
        man = json.loads(man_p.read_text())
    except ValueError as exc:
        print(f"[strata-models] FAIL {man_p} is not valid json ({exc}); "
              "run `make sync-strata-models`", file=sys.stderr)
        return None
    if man.get("pinned") != sha:
        print(f"[strata-models] FAIL the vendor was made for pin {man.get('pinned')!r} but "
              f"{SKILL.relative_to(REPO)} pins {sha!r}; the bump did not re-run "
              "`make sync-strata-models`", file=sys.stderr)
        return None
    recorded = man.get("files") or {}
    if "setup.py" not in recorded:
        print(f"[strata-models] FAIL {man_p} records no setup.py; run `make sync-strata-models`",
              file=sys.stderr)
        return None
    for name, want_sha in sorted(recorded.items()):
        f = vendor_dir / name
        if not f.is_file():
            print(f"[strata-models] FAIL the vendored {name} named by the manifest is missing; "
                  "run `make sync-strata-models`", file=sys.stderr)
            return None
        if hashlib.sha256(f.read_bytes()).hexdigest() != want_sha:
            print(f"[strata-models] FAIL the vendored {name} does not hash to the manifest sha256 "
                  f"({want_sha!r}); the vendor was edited after `make sync-strata-models` wrote it",
                  file=sys.stderr)
            return None
    extra = sorted(p.relative_to(vendor_dir).as_posix()
                   for p in vendor_dir.rglob("*")
                   if p.is_file() and p.relative_to(vendor_dir).as_posix() not in recorded
                   and p.name != "manifest.json")
    if extra:
        print(f"[strata-models] FAIL {vendor_dir} carries files the manifest never recorded: "
              f"{', '.join(extra)}; run `make sync-strata-models`", file=sys.stderr)
        return None
    return vendor_dir


def _verify_against(out: Path, want: str) -> int:
    """The shared verdict of both compare paths: committed-map shape first, then identity."""
    have = out.read_text() if out.exists() else ""
    # A hand-edited map is named by what is wrong with it, not left to a 100-line diff: the
    # family shapes are the invariant every consumer relies on (#416 made one shape optional).
    try:
        families = json.loads(have)["families"]
        problems = family_shape_problems(families) + family_window_problems(families)
    except (ValueError, KeyError, TypeError):
        problems = [f"not a Strata map (cannot read `families` from {out})"]
    if problems:
        for p in problems:
            print(f"[strata-models] FAIL {p}", file=sys.stderr)
        print(f"[strata-models] FAIL {out} is malformed; run `make sync-strata-models`",
              file=sys.stderr)
        return 1
    if have != want:
        print(f"[strata-models] FAIL {out} differs from Strata's setup.py at the pinned commit; "
              "run `make sync-strata-models`", file=sys.stderr)
        return 1
    print(f"[strata-models] {out} matches Strata's setup.py at the pinned commit")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=("sync", "check", "check-live"))
    ap.add_argument("--src", help="a Strata checkout at the pinned commit (sync/check-live; "
                                  "default: fetch it). `check` NEVER fetches: without --src it "
                                  "reads the vendored copy named by --vendor.")
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--vendor", default=str(VENDOR),
                    help="the vendored setup.py/manifest pair (default: data/vendor/strata/) "
                         "that `check` compares against and `sync` writes")
    a = ap.parse_args(argv)
    out, vendor_dir = Path(a.out), Path(a.vendor)

    if a.cmd == "check":
        # Hermetic (#519): the committed vendor IS the pinned upstream source. This branch
        # makes no git call and opens no socket, ever.
        src = Path(a.src) if a.src else hermetic_src(vendor_dir)
        if src is None:
            return 1
        return _verify_against(out, json.dumps(extract(src), indent=2) + "\n")

    if a.cmd == "check-live":
        # The explicit upstream audit — the only CHECK path that fetches.
        with tempfile.TemporaryDirectory(prefix="strata-check-live-") as tmp:
            src = _src(a.src, tmp)
            return _verify_against(out, json.dumps(extract(src), indent=2) + "\n")

    with tempfile.TemporaryDirectory() as tmp:
        # setup.py's own order is kept: its default family is the first, its default size the first
        src = _src(a.src, tmp)
        want = json.dumps(extract(src), indent=2) + "\n"
        vendor(src, vendor_dir)
    have = out.read_text() if out.exists() else ""
    if have == want:
        print(f"[strata-models] {out} unchanged")
        return 0
    out.write_text(want)
    print(f"[strata-models] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

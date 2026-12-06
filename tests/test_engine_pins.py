"""The engine install-string dependency pins are inventoried into the scan (issue #1282).

The pins a cell actually installs (`torch==2.14.0`, `litert-lm==0.20.1`, `ziglang==0.17.0`, the
`--index-url` for the rocm/cpu/cuda wheels) are JSON strings inside `containers/engines/params/*.json`,
which no scanner parses as a dependency declaration. This module walks the committed install lines,
writes the pins as a requirements-shaped artifact the SAME Trivy/Syft pass scans, and `make
check-security-scan` fails when the pins are absent (a blind spot the engine runtime deps would
hide in). Proven on fixtures + the real committed tree — no Docker and no network.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
import scripts.engine_pins as ep  # noqa: E402

#: The installer detector for the INDEPENDENT raw-surface enumerator below (issue #3494).
#: Deliberately local: a `_EBUILD_SKIP` filter reintroduced in ep.installer_lines() must
#: make the coverage test red, not quietly shrink the denominator it is measured against.
_RAW_INSTALLER = re.compile(r"(?:\bpip\b|\buv\b).*?(?:install|--index-url|--no-deps)")


def _params(tmp_path: Path, install_lines: list[str]) -> Path:
    """A single-variant params fixture in the real parameters dir shape."""
    d = tmp_path / "params"
    d.mkdir(exist_ok=True)
    p = d / "engine.json"
    p.write_text(json.dumps({
        "engine": "Fixture",
        "variants": {"cpu": {"install": install_lines, "env": {}}},
    }, indent=2), encoding="utf-8")
    return p


def test_the_documented_engine_pin_classes_are_inventoried(tmp_path, monkeypatch):
    """Every `--index-url` install line with an explicit `name==version` pin is seen, bound to its
    committed source + variant. We assert classes (a pinned torch + index, a pinned litert, a pinned
    ziglang), never exact versions — the pins churn with each engine bump."""
    monkeypatch.setattr(ep, "PARAMS", REPO / "containers" / "engines" / "params")

    rows = ep.inventory()
    pins = {(r["package"], r["version"]) for r in rows}
    by_needle = {
        r["package"]: (r["pin"], r["index_url"]) for r in rows
    }

    # The three documented fixed-version classes reach the scan set.
    assert "torch" in by_needle, f"no pinned torch install inventoried in {rows}"
    assert "litert-lm" in by_needle, "litert-lm pin not inventoried"
    assert "ziglang" in by_needle, "ziglang pin not inventoried"
    # Every index-url the cell pins to is carried, not dropped.
    idx = [r["index_url"] for r in rows]
    assert any("rocm" in u for u in idx), f"no rocm index-url: {idx}"
    assert any("cu" in u for u in idx), f"no cuda index-url: {idx}"
    assert any("cpu" in u for u in idx), f"no cpu index-url: {idx}"
    # Every inventoried pin has an explicit, non-empty version (Exact version, not a bare name).
    assert all(r["version"] for r in rows), "a pin was inventoried with an empty version"
    # Every row is bound to its committed source + variant (nothing rationalised by hand).
    assert all(r["source"].startswith("containers/engines/params/") for r in rows)
    # No pin is double-counted at the same source/variant.
    keys = [(r["source"], r["variant"], r["pin"]) for r in rows]
    assert len(keys) == len(set(keys)), "a pin was inventoried twice for one variant"


def test_the_requirements_artifact_carries_the_pins_sha_bound(tmp_path, monkeypatch):
    """`make engine-pins` writes a scan-consumable requirements file + a manifest naming the head."""
    p = _params(tmp_path,
                ["uv pip install --system torch==2.5.0 --index-url https://x.example/whl/cu"])
    monkeypatch.setattr(ep, "PARAMS", p.parent)
    monkeypatch.setattr(ep, "REPORTS", tmp_path)

    rc = ep.write_inventory(tmp_path)

    assert rc == 0
    req = (tmp_path / "engine-pins" / "requirements.txt").read_text(encoding="utf-8")
    assert "torch==2.5.0" in req and "--index-url https://x.example/whl/cu" in req
    manifest = json.loads((tmp_path / "engine-pins" / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["count"] == 1
    assert manifest["pins"][0]["package"] == "torch" and manifest["pins"][0]["version"] == "2.5.0"
    # the sha-bound annotation: the manifest names a head sha for the in-repo case.
    assert manifest["head_sha"]


def test_the_real_tree_inventory_includes_a_requirements_shape(tmp_path, monkeypatch):
    """The committed tree's engine pins produce a non-empty requirements file whose lines are
    `name==version` (plus the source/variant comment and any index-url), the shape Trivy/Syft read."""
    monkeypatch.setattr(ep, "PARAMS", REPO / "containers" / "engines" / "params")
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(ep, "REPORTS", reports)

    rc = ep.write_inventory(reports)

    assert rc == 0
    req = (reports / "engine-pins" / "requirements.txt").read_text(encoding="utf-8").splitlines()
    assert req, "the committed tree produced no engine-pin requirements lines"
    for line in req:
        pin = line.split("  #")[0].strip()
        assert re.match(r"^[A-Za-z0-9_.-]+==[A-Za-z0-9_.\-*]+$", pin), f"bad requirements line: {line!r}"


def test_check_fails_when_no_pins_are_inventoried(tmp_path, monkeypatch):
    """`make check-security-scan` cannot pass with the engine runtime deps out of the scan set:
    a params dir with no pinned install is a blind spot the gate must refuse."""
    empty = tmp_path / "params"
    empty.mkdir()
    (empty / "blah.json").write_text(json.dumps({"variants": {"cpu": {"install": ["echo hi"]}}}),
                                     encoding="utf-8")
    monkeypatch.setattr(ep, "PARAMS", empty)
    monkeypatch.setattr(ep, "REPORTS", tmp_path / "never")

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ep.check()
    assert rc == 1
    assert "blind spot" in buf.getvalue()


def test_check_fails_when_an_inventoried_pin_is_absent_from_the_sbom(tmp_path, monkeypatch):
    """The SBOM is the artifact trivy/grype match: an engine pin absent from it must red the gate."""
    p = _params(tmp_path,
                ["uv pip install --system torch==2.5.0 --index-url https://x.example/whl/cu"])
    monkeypatch.setattr(ep, "PARAMS", p.parent)
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(ep, "REPORTS", reports)
    (reports / "sbom.cdx.json").write_text(json.dumps({
        "components": [{"purl": "pkg:pypi/requests@2.0"}],
    }), encoding="utf-8")

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ep.check()
    assert rc == 1
    assert "torch" in buf.getvalue() and "sbom.cdx.json" in buf.getvalue()


def test_check_passes_when_every_pin_is_present_in_the_sbom(tmp_path, monkeypatch):
    """Once the SBOM covers the invented engine pins, `make check-security-scan` is green."""
    p = _params(tmp_path,
                ["uv pip install --system torch==2.5.0 --index-url https://x.example/whl/cu"])
    monkeypatch.setattr(ep, "PARAMS", p.parent)
    reports = tmp_path / "reports"
    reports.mkdir()
    monkeypatch.setattr(ep, "REPORTS", reports)
    (reports / "sbom.cdx.json").write_text(json.dumps({
        "components": [{"purl": "pkg:pypi/torch@2.5.0"}],
    }), encoding="utf-8")

    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ep.check()
    assert rc == 0


def _empty_declarations(tmp_path: Path) -> Path:
    """A declaration file with no exceptions — a fixture tree must not borrow real ones."""
    path = tmp_path / "pin_exceptions.json"
    path.write_text(json.dumps({"schema": 1, "exceptions": []}), encoding="utf-8")
    return path


def _raw_install_lines(params_dir: Path, source_root: Path) -> set[tuple[str, str, str]]:
    """Every pip/uv installer line in a params tree, whatever its prefix (#3494).

    Independent of ep.installer_lines(): no skip tokens, no shared filter. A prefixed
    installer that the gate drops is still in this set, so containment goes red.
    """
    out: set[tuple[str, str, str]] = set()
    for path in sorted(params_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        for variant_id, variant in (data.get("variants") or {}).items():
            if not isinstance(variant, dict):
                continue
            for line in variant.get("install") or []:
                if isinstance(line, str) and _RAW_INSTALLER.search(line):
                    try:
                        source = str(path.relative_to(source_root))
                    except ValueError:
                        source = str(path)
                    out.add((source, variant_id, line))
    return out


def _check_output(monkeypatch, params: Path, reports: Path, declarations: Path) -> tuple[int, str]:
    import io
    from contextlib import redirect_stdout

    monkeypatch.setattr(ep, "PARAMS", params)
    monkeypatch.setattr(ep, "REPORTS", reports)
    monkeypatch.setattr(ep, "DECLARATIONS", declarations)
    buf = io.StringIO()
    with redirect_stdout(buf):
        rc = ep.check()
    return rc, buf.getvalue()


def test_every_committed_install_line_is_classified(tmp_path, monkeypatch):
    """# Given the committed engine params at the fixing head.
    # When engine_pins.check() classifies every pip/uv install line.
    # Then all lines fall inside the exact-pin inventory or the tracked declaration subset,
    # and the OK line names the classified/total count (no 6-of-27 silent green)."""
    lines = ep.installer_lines()
    assert len(lines) >= 27, f"expected the full committed installer set, got {len(lines)}"
    declared, err = ep.load_declarations()
    assert err == "", err
    inv = {(r["source"], r["variant"], r["pin"]) for r in ep.inventory()}
    for item in lines:
        key = ((item["source"], item["variant"], item["pin"]) if item["pin"]
               else (item["source"], item["variant"], item["line"]))
        assert key in inv or key in declared, f"unclassified committed line: {item}"
    rc, out = _check_output(monkeypatch, REPO / "containers" / "engines" / "params",
                            tmp_path / "never", ep.DECLARATIONS)
    assert rc == 0, out
    assert f"{len(lines)}/{len(lines)} install line(s) classified" in out, out


def test_every_raw_install_line_is_classified(tmp_path, monkeypatch):
    """The denominator must be the raw pip/uv surface, not a skip-filtered subset (#3494)."""
    params = REPO / "containers" / "engines" / "params"

    # Given every pip/uv installer line in the committed params, enumerated without the gate's filters
    raw = _raw_install_lines(params, REPO)
    assert len(raw) >= 27, f"expected the full raw installer surface, got {len(raw)}"

    # When the gate's own surface and its two classification sources are read
    by_line = {(i["source"], i["variant"], i["line"]): i["pin"]
               for i in ep.installer_lines()}
    pins = {(i["source"], i["variant"], i["pin"]) for i in ep.installer_lines() if i["pin"]}
    declared, err = ep.load_declarations()
    assert err == "", err

    # Then every raw line is visible to the gate and carried by a pin or an owned declaration
    assert raw <= set(by_line), f"lines hidden from the gate: {raw - set(by_line)}"
    for key in raw:
        pin = by_line.get(key)
        classified = (key[0], key[1], pin) in pins if pin else key in declared
        assert classified, f"unclassified raw installer line: {key}"

    # And the gate reports the full raw count as its denominator, not a filtered 21
    rc, out = _check_output(monkeypatch, params, tmp_path / "never", ep.DECLARATIONS)
    assert rc == 0, out
    assert f"{len(raw)}/{len(raw)} install line(s) classified" in out, out


def test_unlisted_install_line_reds_the_gate_with_cell_and_line(tmp_path, monkeypatch):
    """# Given a params cell with one new install line that is neither inventoried nor declared.
    # When the real check() runs on that fixture tree.
    # Then it exits 1 naming that params file, variant and exact line."""
    line = "uv pip install --system --break-system-packages newly-unlisted-package"
    params = _params(tmp_path, [line]).parent
    rc, out = _check_output(monkeypatch, params, tmp_path / "never",
                            _empty_declarations(tmp_path))
    assert rc == 1, out
    assert "unclassified engine install line" in out, out
    assert f"engine.json/cpu: {line}" in out, out


def test_cd_prefixed_unlisted_install_line_reds_the_gate(tmp_path, monkeypatch):
    """A cd /opt prefix must not hide an otherwise unclassified installer (#3494)."""
    bare = "uv pip install --system --break-system-packages newly-unlisted-prefixed-package"

    # Given the same unclassified installer verbatim, prefixed as the six skipped lines were
    prefixed = f"cd /opt/llgenie/src/probe && {bare}"
    params = _params(tmp_path, [prefixed])
    declarations = _empty_declarations(tmp_path)

    # When the real check() runs with no declaration covering either line
    prefix_rc, prefix_out = _check_output(monkeypatch, params.parent,
                                          tmp_path / "never", declarations)
    params.write_text(json.dumps({
        "engine": "Fixture", "variants": {"cpu": {"install": [bare], "env": {}}},
    }), encoding="utf-8")
    bare_rc, bare_out = _check_output(monkeypatch, params.parent,
                                      tmp_path / "never", declarations)

    # Then both controls red with the same verdict — the prefix cannot suppress the finding
    assert prefix_rc == 1, prefix_out
    assert "unclassified engine install line" in prefix_out, prefix_out
    assert f"engine.json/cpu: {prefixed}" in prefix_out, prefix_out
    assert bare_rc == 1, bare_out
    assert "unclassified engine install line" in bare_out, bare_out
    assert f"engine.json/cpu: {bare}" in bare_out, bare_out


def test_removing_an_exact_pin_reds_the_gate(tmp_path, monkeypatch):
    """# Given a params cell whose exact == pin is later removed by an engine edit.
    # When check() runs before and after that removal.
    # Then the pinned tree is green and the unpinned tree reds, naming the cell and line."""
    params = _params(tmp_path, ["uv pip install --system torch==2.5.0"])
    declarations = _empty_declarations(tmp_path)
    reports = tmp_path / "never"
    rc, out = _check_output(monkeypatch, params.parent, reports, declarations)
    assert rc == 0, out

    bare = "uv pip install --system torch"
    params.write_text(json.dumps({
        "engine": "Fixture", "variants": {"cpu": {"install": [bare], "env": {}}},
    }), encoding="utf-8")
    rc, out = _check_output(monkeypatch, params.parent, reports, declarations)
    assert rc == 1, out
    assert f"engine.json/cpu: {bare}" in out, out


def test_subset_accepts_new_pin_or_declaration(tmp_path, monkeypatch):
    """# Given a fixture tree where one line gains an exact pin and another gains a declaration.
    # When check() asserts coverage.
    # Then containment is green — a new pin or a new exception never needs a test edit."""
    pinned = "uv pip install --system torch==2.5.0"
    declared_line = "uv pip install --system wheel"
    params = _params(tmp_path, [pinned, declared_line]).parent
    declarations = tmp_path / "pin_exceptions.json"
    # Fixture paths are absolute; key the declaration to the same source shape the gate reads.
    declarations.write_text(json.dumps({"schema": 1, "exceptions": [{
        "source": str(params / "engine.json"), "variant": "cpu", "line": declared_line,
        "reason": "Bare wheel resolved at image build time; explicitly out of SBOM scope.",
        "owner": "fixture/cpu image",
    }]}), encoding="utf-8")
    rc, out = _check_output(monkeypatch, params, tmp_path / "never", declarations)
    assert rc == 0, out
    assert "2/2 install line(s) classified (1 exact pin(s) + 1 declared exception(s))" in out, out


def test_declarations_are_tracked_and_name_the_unpinned_lines(tmp_path, monkeypatch):
    """# Given the tracked declaration file under containers/engines/.
    # When the gate loads it and the committed tree is classified.
    # Then it is in git (not a gitignored report), covers every unpinned line with a reason
    # and owner, and explicitly scopes setuptools / wheel / setuptools-scm out of the SBOM."""
    import subprocess

    rel = "containers/engines/pin_exceptions.json"
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", rel], cwd=REPO,
                             capture_output=True, text=True, check=False)
    assert tracked.returncode == 0, f"{rel} is not tracked: {tracked.stderr.strip()}"
    declared, err = ep.load_declarations()
    assert err == "", err
    assert len(declared) >= 21, f"expected the 21 declared lines, got {len(declared)}"
    unpinned = {(i["source"], i["variant"], i["line"]) for i in ep.installer_lines() if not i["pin"]}
    assert unpinned <= declared, f"undeclared unpinned lines: {unpinned - declared}"
    raw = (REPO / rel).read_text(encoding="utf-8")
    for package in ("setuptools", "wheel", "setuptools-scm"):
        assert package in raw, f"{package} has no explicit out-of-SBOM declaration"

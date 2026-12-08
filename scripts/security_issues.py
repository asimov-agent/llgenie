#!/usr/bin/env python3
"""Findings become TAGGED issues, idempotently (issue #716, parent #713).

A scan that only writes SARIF leaves the work invisible: nobody is assigned it, nothing survives in
the tracker, and the remediation bot (#717) has nothing to read. This module turns the reports
`make security-scan-all` writes into one issue per (advisory, package) — never one per scan run.

The lookup key is an HTML comment marker in the body, so the lookup needs no local state:

    <!-- security-finding: trivy:CVE-2024-1234:numpy -->

An advisory reported by several scanners is ONE issue carrying one such line per scanner: the
board groups on `(advisory, package)`, never on the scanner (issue #5066).

Re-running against the same reports **updates** that issue (last-seen, current → fixed, the run
link) and never opens a duplicate; a finding that is no longer reported is commented with the run
that cleared it and closed. Nothing is closed while a remediation PR is open (the bot comments on
it instead — #717 owns that half).

Commands (driven by make, never by hand):

    plan    print what would be created / updated / cleared, mutating nothing   make security-issues DRY=1
    apply   do it through `gh`                                                  make security-issues
    check   the label roster + the policy are sane                              make check-security-issues

`--repo` defaults to `$GITHUB_REPOSITORY`; `--reports` defaults to `security-reports`.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import issue_body  # noqa: E402
import issue_batch  # noqa: E402  (issue #6549: one umbrella per reporting leg)
import security_scan as ss  # noqa: E402
from proc import run_ok  # noqa: E402  the subprocess policy seam (issue #797)

REPORTS = Path(os.environ.get("SECURITY_REPORTS") or (REPO / "security-reports"))
#: Every tracker call this step makes is bounded (issue #5892). The filing loop runs hundreds of
#: `gh` calls; an unbounded one that stalls consumes the job's whole ceiling, which is how run
#: 47270596227 was cancelled with reconcile/bumps/SARIF/SBOM/verdict never reached.
GH_CALL_TIMEOUT = float(os.environ.get("SECURITY_ISSUE_CALL_TIMEOUT") or 60)
MARKER = "<!-- security-finding: {source}:{advisory}:{package} -->"
MARKER_RE = re.compile(r"<!--\s*security-finding:\s*([^:\s]+):([^:\s]+):([^>\s]+)\s*-->")
#: The acceptance line that turns an issue's close into an evidence round-trip. The security loop
#: only closes an issue by posting this clearing comment on a genuine completed scan (issue #1693):
#: a merged-PR bare `closes #N` closes the issue by reference WITHOUT that evidence, and Git's
#: merge-close must never be treated as satisfying a scan-evidence acceptance box.
SCAN_EVIDENCE_ACCEPTANCE = "the next scan closes this issue with the run that cleared it"
#: The comment the pipeline's own clear loop posts. Its ABSENCE on a closed scan-evidence issue is
#: the distinguishing signal that the issue was closed by a merged PR's reference, not by a scan.
CLEAR_COMMENT = "No longer reported by the latest scan"
#: An advisory with NO fixed version is real exposure but must never promise a bot fix (issue #3319).
#: It is tracked under this label, never under `auto-fixable`; `security_bumps.py` applies
#: `require_fix` to the same reports independently, so no floor is derived from it.
NOFIX_LABEL = "no-fix-available"
#: The idempotency marker of the ONE rollup issue that carries every no-fix scan ever recorded.
#: It is a CLASS (issue #6558): no per-scan value, so a new scan appends a row instead of filing a
#: new rollup. The historical SHA-named form below is the per-scan marker each row keeps inside the
#: umbrella, so a scan's own report is still findable and the leg's dedupe read is unchanged (#3319).
ROLLUP_CLASS_MARKER = "<!-- security-nofix-rollup -->"
ROLLUP_MARKER = "<!-- security-nofix-rollup: {sha} -->"
#: The claim a lane posts on an orphaned severity:high finding, naming its republish vehicle.
OWNERSHIP_MARKER = "<!-- security-ownership-claim: {sha}:{number} -->"
#: The labels every issue carries, and the colour/description each is created with.
LABELS: dict[str, tuple[str, str]] = {
    "security": ("b60205", "A vulnerability or a supply-chain finding"),
    "vulnerability": ("d93f0b", "An advisory with a known fix or a tracked exposure"),
    "severity:critical": ("b60205", "Scanner severity: critical"),
    "severity:high": ("e99695", "Scanner severity: high"),
    "severity:medium": ("fbca04", "Scanner severity: medium"),
    "component:python": ("1d76db", "A Python dependency (requirements*.in / tools/)"),
    "component:container": ("5319e7", "A container image or a Dockerfile base"),
    "component:code": ("0e8a16", "Application code, SAST or IaC (a file rule, not a dependency pin)"),
    "auto-fixable": ("0e8a16", "The scanner names a fixed version the bot can apply"),
    NOFIX_LABEL: ("d876e3", "A reported advisory with no fixed version — tracked, not bot-fixable"),
}


@dataclass
class Finding:
    """One advisory about one component, as the tracker sees it."""

    advisory: str
    package: str
    current: str
    fixed: str
    severity: str
    source: str
    component: str = ""
    #: The exact `ref@sha256:<64 hex>` when the finding came from a published-image scan
    #: (issue #2706); empty for a tree-scan finding.
    image: str = ""
    labels: list[str] = field(default_factory=list)

    @property
    def marker(self) -> str:
        return MARKER.format(source=self.source, advisory=self.advisory, package=self.package)

    @property
    def key(self) -> str:
        return f"{self.source}:{self.advisory}:{self.package}"

    @property
    def dedupe_key(self) -> str:
        """One finding is ONE issue: the scanner is provenance, not identity (issue #5066).

        The full `key` keeps the source for the marker line; the board groups on this pair so
        trivy and grype reporting the same advisory+package update one issue, not two.
        """
        return f"{self.advisory}:{self.package}"

    @property
    def title(self) -> str:
        return f"security({self.severity}): {self.advisory} in {self.package} ({self.source})"


def component_of(package: str, source: str, image: str = "") -> str:
    """Which component a finding belongs to — the label a reviewer filters on.

    SAST findings are code by definition. A finding seen inside a published image is a container
    finding whatever the package family is: the defect is in the built artifact, not in a pin the
    tree ships (published-image scan, issue #2706). Otherwise a package named in the container
    images is a container one; anything else the Python scanners report is a Python dependency.
    """
    if source not in ("trivy", "grype"):
        # anything that is not a CVE scanner over packages is a rule over source
        return "component:code"
    if image:
        return "component:container"
    container_markers = ("openssl", "libc", "wolfi", "debian", "ubuntu", "libssl", "zlib", "glibc")
    if any(marker in package.lower() for marker in container_markers):
        return "component:container"
    return "component:python"


def labels_for(severity: str, component: str, fixable: bool) -> list[str]:
    labels = ["security", "vulnerability", f"severity:{severity}", component]
    # A no-fix advisory is TRACKED, never offered to the bot: the label is the promise, so the two
    # are mutually exclusive (issue #3319). `require_fix` still governs bump floors elsewhere.
    if fixable:
        labels.append("auto-fixable")
    else:
        labels.append(NOFIX_LABEL)
    return labels


def issue_findings(reports: Path = REPORTS, policy: dict | None = None) -> list[Finding]:
    """Every finding that must become an issue: severity in `issue_severities`.

    `require_fix` no longer hides a finding (issue #3319): it decides the bump floor in
    `security_bumps.py`, while this module tracks the exposure under `no-fix-available`.
    """
    pol = policy or ss.policy()
    wanted = {str(s).lower() for s in pol.get("issue_severities") or ["critical", "high"]}
    out: list[Finding] = []
    seen: set[str] = set()
    for item in ss.findings(reports):
        if item["severity"] not in wanted:
            continue
        # A committed credential, a SAST finding and an IaC misconfiguration are always actionable
        # (a secret's fix is removal and rotation; a semgrep finding's is editing the matched code; a
        # misconfig finding's is editing the matched IaC), so `require_fix` must not suppress them
        # from the tracker either (issues #1283, #1554, #2234).
        # An advisory with no fixed version is still real exposure (issue #3319). `require_fix`
        # governs the BUMP FLOORS, which `security_bumps.py` derives from these same reports with
        # its own check; it must never make a detected advisory invisible to the tracker. The
        # labels_for() below gives it `no-fix-available` and withholds `auto-fixable`, so this
        # visibility does not widen the gate or promise a bot fix.
        advisory = item.get("id") or "unknown"
        package = item.get("package") or "unknown"
        finding = Finding(
            advisory=str(advisory), package=str(package), current=str(item.get("current") or ""),
            fixed=str(item.get("fixed") or ""), severity=item["severity"], source=item["source"],
            image=str(item.get("image") or ""),
        )
        finding.component = component_of(finding.package, finding.source, finding.image)
        finding.labels = labels_for(finding.severity, finding.component, bool(finding.fixed))
        if finding.key in seen:  # the same scanner reporting the same pair twice
            continue
        seen.add(finding.key)
        out.append(finding)
    return sorted(out, key=lambda f: (f.severity, f.advisory, f.package))


def _technical(finding: Finding, run_url: str) -> list[str]:
    """The `## Technical` section — shared verbatim by both body shapes.

    The marker, advisory id, severity, component and run link are the reader's traceability to the
    scan, so they are identical whether the finding is a code defect or a package advisory: the body
    prose is presentation, the idempotency key and the scan provenance are the memory (issue #1560).
    """
    return [
        f"**Advisory:** `{finding.advisory}` — scanner: `{finding.source}`",
        f"**Affected package:** `{finding.package}`",
        *([f"**Image:** `{finding.image}` (published-image scan, issue #2706 — the finding "
          "lives in the built artifact named by this digest)"] if finding.image else []),
        f"**Current → fixed:** `{finding.current}` → `{finding.fixed or '(none named)'}`",
        f"**Severity:** `{finding.severity}`",
        f"**Component:** `{finding.component}`",
        f"**Scan run:** {run_url or '(local `make security-scan-all`)'}",
        "**Idempotency:** the marker on line 1 is the lookup key — `make security-issues` "
        "updates this issue on the next scan, never files a second one for the same "
        "(advisory, package).",
    ]


def _code_body(finding: Finding, run_url: str) -> str:
    """The body for a `component:code` finding (SAST or committed secret) — edit-the-code.

    A code finding has no `fixed` version: its remediation is editing the matched source, never a
    bump in `requirements*.txt`. The `## How we fix it` and `## Acceptance criteria` therefore tell
    the reader the present-tense action that clears it — fix the matched region, commit, let the next
    scan confirm — and never name the generated requirements pin path the CVE template uses.
    """
    return issue_body.render(
        marker=finding.marker,
        problem=(
            f"`{finding.source}` reports `{finding.advisory}` against the matched region "
            f"`{finding.current}` in `{finding.package}`, which this repository ships as a "
            f"{finding.component} finding. Severity: {finding.severity}."
        ),
        why=(
            "The defect is in source code this repository ships, so every build carries it and the "
            "scan re-reports it on every run until the matched code is edited — no package pin "
            "exists that can make it go away by itself."
        ),
        how=[
            f"Edit the matched region in `{finding.package}` so it no longer triggers "
            f"`{finding.advisory}` — fix the code, never try to pin a dependency: a "
            "`component:code` finding lives in a file, not in a dependency pin.",
            "Commit the source fix and let the pipeline re-scan: the next run of the security "
            "pipeline reports whether the matched region still triggers the rule.",
            "Close the loop without a human: when no scanner reports this finding any more, the "
            "next run comments the run that cleared it and closes this issue.",
        ],
        benefit=(
            f"A shipped source defect stops existing at `{finding.severity}` severity, the scan "
            "that reported it has a run it can point at as the clearing run, and the work is "
            "tracked in the issue the remediation path closes instead of in a SARIF file nobody "
            "reads."
        ),
        acceptance=[
            f"`{finding.package}` no longer matches the rule — the matched region is fixed in "
            "source",
            f"`make security-scan TOOL={finding.source}` no longer reports `{finding.advisory}` for "
            f"`{finding.package}`",
            "the next scan closes this issue with the run that cleared it",
        ],
        technical=_technical(finding, run_url),
        not_covered=[
            "Other occurrences of the same rule in other files are separate findings: each gets its "
            "own issue with its own advisory id.",
            "A scanner that could not run (its report is absent) is not a clean result for this "
            "file: `make security-verdict` refuses instead of passing.",
        ],
    )


def _container_body(finding: Finding, run_url: str) -> str:
    """The body for a finding seen INSIDE a published image — change the image, not a pin (#3036).

    A tree finding is fixed by moving a dependency through the generated `tools/requirements*.in` ->
    `requirements*.txt` path. A finding the image scan reported has no such pin: the package lives in
    the built artifact, and the only file that can change it is the `owner` named by the
    `containers/scanned-images.json` entry that put the image on the scan list. Naming the pin path
    here is what made #3025 unsatisfiable — its acceptance criterion asked for a `requirements*.txt`
    entry for a Go module that no requirements file in this repository contains.
    """
    entry = ss.image_owner(finding.image) or {}
    owner = str(entry.get("owner") or "")
    name = str(entry.get("name") or "")
    named = finding.image.split("@", 1)[0]
    if owner:
        fix_first = (
            f"Change the owner of the image this finding lives in — `{owner}` — so the build installs "
            f"`{finding.package}` at `{finding.fixed or '(a version with no such advisory)'}` or "
            "later, or drops it. That file, not a dependency pin, is what ships this package."
        )
        ac_first = (
            f"`{owner}` no longer builds `{finding.package}` `{finding.current}` into "
            f"`{named}` — the rebuilt image reports `{finding.fixed or 'no such package'}` or later"
        )
    else:
        fix_first = (
            f"The allow-list entry for `{named}` names no owner yet: add the `owner` (its Dockerfile "
            "or params file) to `containers/scanned-images.json` so the image this finding lives in "
            "has a file that can be changed."
        )
        ac_first = (
            f"`containers/scanned-images.json` names an `owner` for `{named}`, and that owner no "
            f"longer builds `{finding.package}` `{finding.current}` into the image"
        )
    return issue_body.render(
        marker=finding.marker,
        problem=(
            f"`{finding.source}` reports `{finding.advisory}` against `{finding.package}` "
            f"`{finding.current}` inside the published image `{finding.image}` — a "
            f"{finding.component} finding in a built artifact, not a dependency pin this checkout "
            f"compiles. Severity: {finding.severity}."
        ),
        why=(
            "The advisory is in a package this repository publishes inside a container image, so every "
            "run of that image carries a known-vulnerable component and the scan re-reports it on "
            "every run until the image is rebuilt. No `requirements*.txt` in this repository contains "
            "this package, so a dependency-bump lane has nothing to move: filed as a dependency issue "
            "it is unsatisfiable and the owner who could change it is never named."
        ),
        how=[
            fix_first,
            "Rebuild and republish that image, then let the pipeline re-scan: the published-image "
            "scan of the new digest reports whether the advisory is gone.",
            "Close the loop without a human: when no scanner reports this advisory any more, the "
            "next run comments the run that cleared it and closes this issue.",
        ],
        benefit=(
            f"The vulnerability is identified as an image vulnerability: its issue names the artifact "
            f"it lives in ({'the ' + name + ' entry, ' if name else ''}`{named}`) and the file that "
            "can change it, so the owner of the image can act instead of a dependency bot that has "
            "nothing to pin, and the next scan has a digest it can point at as the cleared one."
        ),
        acceptance=[
            ac_first,
            f"`make security-scan TOOL={finding.source}` no longer reports `{finding.advisory}` for "
            f"`{finding.package}` in `{named}`",
            "the next scan closes this issue with the run that cleared it",
        ],
        technical=_technical(finding, run_url),
        not_covered=[
            "Rebuilding and republishing the image is that image's own publish lane's action; this "
            "issue records what the scan measured and which file owns it.",
            "Other packages in the same image are separate findings: each gets its own issue with its "
            "own advisory id.",
            "A scanner that could not run (its report is absent) is not a clean result for this "
            "image: `make security-verdict` refuses instead of passing.",
        ],
    )


def body_for(finding: Finding, run_url: str = "", extra_markers: list[str] | None = None) -> str:
    """The issue body: the shape every issue in this repository carries (issue #745).

    The marker stays the first line (`MARKER_RE` reads it back, so a re-scan updates this issue
    instead of opening a duplicate); the advisory detail lives in `## Technical`, where a reviewer
    verifies it, and the four readable sections say what is wrong and what fixing it buys.
    `extra_markers` are the markers of the OTHER scanners reporting the same (advisory, package):
    they ride directly after the first line, so every scanner's own key finds this issue and
    neither re-files the pair (issue #5066).

    The remediation narrative branches on the finding's component (issue #1560): a `component:code`
    finding (a SAST or committed-secret finding) gets the *edit-the-code* body — the matched source is
    the defect and fixing it is the action; a finding the published-image scan reported gets the
    *change-the-image* body, which names the artifact and its allow-list owner instead of a pin path
    (issue #3036); every other finding keeps the *bump-the-pin* template.
    The branch reuses `component_of` (source not in the CVE scanners' vocabulary) so the body matches
    the component label and the verdict's `require_fix` classification.
    """
    if finding.component == "component:code":
        body = _code_body(finding, run_url)
    elif finding.image:
        body = _container_body(finding, run_url)
    else:
        body = issue_body.render(
            marker=finding.marker,
            problem=(
                f"`{finding.source}` reports `{finding.advisory}` against `{finding.package}` "
                f"`{finding.current}`, which this repository ships as a {finding.component} "
                f"dependency. Severity: {finding.severity}."
            ),
            why=(
                "The advisory is in a version this repository actually ships, so every build "
                "carries a known-vulnerable dependency and the scan re-reports it on every run "
                "until the pin moves. Nothing in the product can make it go away by itself."
            ),
            how=[
                f"Move `{finding.package}` from `{finding.current}` to "
                f"`{finding.fixed or '(no fixed version named)'}` — or drop the dependency — "
                "through the generated `tools/requirements*.in` -> `requirements*.txt` path, "
                "never by editing a compiled file.",
                "Let the pipeline re-scan: the next run of the security pipeline reports whether "
                "the advisory is gone.",
                "Close the loop without a human: when no scanner reports this advisory any more, "
                "the next run comments the run that cleared it and closes this issue.",
            ],
            benefit=(
                f"A shipped dependency stops being known-vulnerable at `{finding.severity}` "
                "severity, the scan that reported it has a run it can point at as the clearing "
                "run, and the work is tracked in the issue the remediation path closes instead "
                "of in a SARIF file nobody reads."
            ),
            acceptance=[
                f"`{finding.package}` is pinned at `{finding.fixed or '(no fixed version named)'}` "
                "or later in the compiled `requirements*.txt`",
                f"`make security-scan TOOL={finding.source}` no longer reports `{finding.advisory}` "
                f"for `{finding.package}`",
                "the next scan closes this issue with the run that cleared it",
            ],
            technical=_technical(finding, run_url),
            not_covered=[
                "Transitive dependencies this advisory pulls in are separate findings: each gets "
                "its own issue with its own advisory id.",
                "A scanner that could not run (its report is absent) is not a clean result for "
                "this package: `make security-verdict` refuses instead of passing.",
            ],
        )
    if extra_markers:
        head, _, rest = body.partition("\n")
        body = head + "\n" + "\n".join(extra_markers) + "\n" + rest
    return body


def _gh(args: list[str], repo: str) -> subprocess.CompletedProcess:
    cmd = ["gh", *args, "--repo", repo]
    print(f"[security-issues] $ {' '.join(cmd)}")
    # policy: run_ok — the caller inspects rc (issue #797, scripts/proc.py is the one seam).
    # The call is BOUNDED (issue #5892): the filing step makes hundreds of tracker calls, and an
    # unbounded one that stalls eats the job's ceiling instead of failing, which is how run
    # 47270596227 died with steps 13-17 never reached.
    try:
        return run_ok(cmd, timeout=GH_CALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"[security-issues] {' '.join(cmd)} did not answer within "
                         f"{GH_CALL_TIMEOUT}s — a tracker call is bounded so a stalled one cannot "
                         f"strand the lane (issue #5892)")


def _gh_api(args: list[str]) -> subprocess.CompletedProcess:
    """`gh api` takes no `--repo` — the full path is the repository, so this runs bare."""
    cmd = ["gh", "api", *args]
    print(f"[security-issues] $ {' '.join(cmd)}")
    # policy: run_ok — the caller inspects rc (issue #797, scripts/proc.py is the one seam).
    try:
        return run_ok(cmd, timeout=GH_CALL_TIMEOUT)
    except subprocess.TimeoutExpired:
        raise SystemExit(f"[security-issues] {' '.join(cmd)} did not answer within "
                         f"{GH_CALL_TIMEOUT}s — a tracker call is bounded so a stalled one cannot "
                         f"strand the lane (issue #5892)")


def labels_of(repo: str, number: int) -> set[str]:
    """The labels the issue ACTUALLY carries, read back from the tracker."""
    res = _gh_api([f"repos/{repo}/issues/{number}/labels", "--jq", ".[].name"])
    if res.returncode != 0:
        raise SystemExit(f"[security-issues] cannot read the labels of #{number}: "
                         f"{res.stderr.strip()}")
    return {name.strip() for line in (res.stdout or "").splitlines()
            for name in line.split(",") if name.strip()}


def set_labels(repo: str, number: int, labels: list[str]) -> None:
    """Label the issue explicitly and PROVE it stuck.

    `gh issue create --label <name>` is silently dropped on the runner path (measured: the
    registry-sync change issues, #724; then again on the four security issues this pipeline filed
    from run 40693161435, #781-#784 — every one of them arrived with zero labels). An issue that
    exists but carries no label is invisible to `security_bot.pick`, which selects on labels, so
    the finding is filed where nobody looks. Two writes (create flag dropped, then this POST) and a
    read-back that FAILS the step instead of warning.
    """
    args = ["-X", "POST", f"repos/{repo}/issues/{number}/labels"]
    for label in labels:
        args += ["-f", f"labels[]={label}"]
    res = _gh_api(args)
    if res.returncode != 0:
        raise SystemExit(f"[security-issues] could not label #{number}: {res.stderr.strip()}")
    have = labels_of(repo, number)
    missing = [label for label in labels if label not in have]
    if missing:
        raise SystemExit(
            f"[security-issues] #{number} is missing {', '.join(missing)} after the label write — "
            "an unlabelled security issue is invisible to the bot that fixes it, so the step fails")
    # The label set is RECONCILED, not only added (issue #3036). A finding that arrives with a
    # different component than the open issue already carries — the measured case is an agent-image
    # finding first filed untagged as `component:python` (#3025) — must not keep routing to the lane
    # that has nothing to move. `component:*` and the two mutually-exclusive fix-promise labels
    # are the only families this removes; the marker and severity labels are never stripped here.
    stale = sorted(lab for lab in have if lab.startswith("component:") and lab not in labels)
    # The fix promises are reconciled too (issue #3319). An advisory that once named a fixed
    # version but no longer does must lose `auto-fixable`, or the bot keeps selecting an issue it
    # cannot place; conversely a newly fixable finding must lose `no-fix-available`.
    for promise in ("auto-fixable", NOFIX_LABEL):
        if promise in have and promise not in labels:
            stale.append(promise)
    stale = sorted(set(stale))
    for label in stale:
        res = _gh_api(["-X", "DELETE", f"repos/{repo}/issues/{number}/labels/{label}"])
        if res.returncode != 0:
            raise SystemExit(f"[security-issues] could not remove the stale `{label}` from "
                             f"#{number}: {res.stderr.strip()}")
    if stale:
        after = labels_of(repo, number)
        still = [label for label in stale if label in after]
        if still:
            raise SystemExit(f"[security-issues] #{number} still carries {', '.join(still)} after the "
                             "label removal — a stale component label routes the issue to the wrong "
                             "owner, so the step fails (issue #3036)")
        print(f"[security-issues] re-labelled #{number}: removed {', '.join(stale)}")
    print(f"[security-issues] labelled #{number}: {', '.join(labels)}")


#: The tracker is walked PAGE by PAGE. One newest-first page is blind: with 1,049 open findings
#: the clear loop never sees the older ones (so a finding a scan no longer reports stays open),
#: and every finding beyond row 200 looks new and is re-filed (issue #5003). Pagination mirrors
#: `scripts/bot_claims.py::paginate_open_issues`.
BOARD_PAGE = 100


def _board_rows(repo: str, state: str, label: str = "security") -> list[dict]:
    """Every issue carrying `label` in `state`, read page by page (issue #5003).

    A run that stops at the newest page cannot tell a new advisory from one it filed last week,
    so the loop keeps paging until a page comes back short of `BOARD_PAGE`.
    """
    rows: list[dict] = []
    page = 1
    while True:
        # `gh issue list` has no `--page` flag (measured, gh 2.106.1: "unknown flag: --page"),
        # so the page-by-page read of issue #5004 must go through the REST endpoint, which
        # accepts `page` — the CLI form crashed the real lane instead of paginating it.
        res = _gh_api([f"repos/{repo}/issues?state={state}&labels={label}"
                       f"&per_page={BOARD_PAGE}&page={page}"])
        if res.returncode != 0:
            raise SystemExit(f"[security-issues] cannot list {state} issues (page {page}): "
                             f"{res.stderr.strip()}")
        try:
            batch = json.loads(res.stdout or "[]")
        except json.JSONDecodeError as exc:
            raise SystemExit(f"[security-issues] page {page} of the {state} board is not JSON: {exc}")
        if not isinstance(batch, list):
            raise SystemExit(f"[security-issues] page {page} of the {state} board is not a list")
        rows.extend(batch)
        if len(batch) < BOARD_PAGE:
            return rows
        page += 1


def _marker_keys(body: str) -> list[tuple[str, str, str]]:
    """Every `(source, advisory, package)` marker in a body.

    A merged issue carries one marker per scanner (issue #5066), so the clear loop and the
    reconcile guard must read ALL markers, not just the first.
    """
    return [(m.group(1), m.group(2), m.group(3)) for m in MARKER_RE.finditer(body or "")]


def _body_dedupe_key(body: str) -> str | None:
    """The `(advisory, package)` an issue tracks — the scanner name is NOT part of the key.

    `trivy:CVE-1:numpy` and `grype:CVE-1:numpy` are the SAME finding (issue #5066): keying the
    board on the source is what filed one advisory in one package as two open issues.
    """
    m = MARKER_RE.search(body or "")
    return None if m is None else f"{m.group(2)}:{m.group(3)}"


def board_index(repo: str, label: str = "security") -> tuple[dict[str, dict], dict[str, list[dict]]]:
    """`{dedupe key: canonical issue}, {dedupe key: [duplicate rows]}` for the open board.

    The canonical issue is the LOWEST number carrying the key: a key filed twice is one finding,
    and the extra rows are what the un-paginated read re-created (issue #5003) or what the
    second scanner filed for the same advisory+package (issue #5066).
    """
    index: dict[str, dict] = {}
    extras: dict[str, dict[int, dict]] = {}
    for issue in _board_rows(repo, "open", label):
        key = _body_dedupe_key(issue.get("body") or "")
        if key is None:
            continue
        number = int(issue.get("number") or 0)
        if key not in index:
            index[key] = issue
        elif number < int(index[key].get("number") or 0):
            extras.setdefault(key, {})[int(index[key].get("number") or 0)] = index[key]
            index[key] = issue
        else:
            extras.setdefault(key, {})[number] = issue
    return index, {key: sorted(rows.values(), key=lambda r: int(r.get("number") or 0))
                   for key, rows in extras.items()}


def existing_issues(repo: str, label: str = "security") -> dict[str, dict]:
    """`{dedupe key: {number, body, labels}}` for every open security issue, the whole board."""
    return board_index(repo, label)[0]


def _closed_scan_evidence(repo: str) -> list[dict]:
    """CLOSED security issues whose acceptance is a scan-evidence round-trip.

    `apply` only ever reconciles open issues (`existing_issues` filters `--state open`), so an
    issue a merged PR's bare `closes #N` auto-closed disappears from the tracker — and comes back
    as a DUPLICATE on the next scan while the finding persists, or closes silently without the run
    id/sha evidence comment when it has gone. This reads the live tracker (never a blob or a grep)
    for exactly those issues so the guard can reconcile them (issue #1693).
    """
    out: list[dict] = []
    for issue in _board_rows(repo, "closed"):
        body = issue.get("body") or ""
        if MARKER_RE.search(body) and SCAN_EVIDENCE_ACCEPTANCE in body:
            out.append(issue)
    return out


def _has_pipeline_clear(repo: str, number: int) -> bool:
    """Whether the issue was closed by the pipeline's own loop (it posted CLEAR_COMMENT).

    The clear loop (apply) closes with the `No longer reported by the latest scan` comment, so its
    presence is the single reliable marker of a genuine pipeline clear — everything else (a merged
    PR's `closes #N`, a manual close) closed it without the evidence round-trip the acceptance box
    demands (issue #1693).
    """
    res = _gh_api([f"repos/{repo}/issues/{number}/comments", "--jq",
                   "[.[].body] | join(\"\\n\")"])
    if res.returncode != 0:
        raise SystemExit(f"[security-issues] cannot read the comments of #{number}: "
                         f"{res.stderr.strip()}")
    return CLEAR_COMMENT in (res.stdout or "")


def reconcile(findings: list[Finding], repo: str, run_url: str = "", sha: str = "",
              dry: bool = False) -> int:
    """Never treat a merged-PR `closes #N` as satisfying a scan-evidence acceptance box (issue #1693).

    The security pipeline is honest on its own path: it only closes when the next scan no longer
    reports the finding and it comments the run that cleared it. Git's merge-close-by-reference
    bypasses that loop entirely — a PR merged with a bare `closes #N` closes the issue with zero
    scan evidence, so the box reads 'cleared' on a run that never ran.

    For every CLOSED scan-evidence issue that lacks the pipeline's own clearing comment:

      * the finding is STILL in this scan's reports -> the merge-close was premature: reopen it
        (a live finding must not drop off the board and be re-filed as a duplicate) and flag that
        a merged PR's `closes #N` does not clear a scan-evidence box;
      * the finding has genuinely gone -> post the honest clearing comment naming run id + sha,
        the #1646 round-trip the merge-close skipped (the box is now satisfied by a real scan).

    A closed issue that DOES carry the pipeline's clearing comment is a genuine pipeline clear and
    is left untouched (no behaviour change to the honest loop).
    """
    keys = {f.dedupe_key for f in findings}
    reopened: list[str] = []
    evidenced: list[str] = []
    for issue in _closed_scan_evidence(repo):
        number = int(issue["number"])
        if _has_pipeline_clear(repo, number):
            continue  # the honest loop already closed it with evidence — untouched
        if not _marker_keys(issue.get("body") or ""):
            # unreachable: _closed_scan_evidence requires the marker — fail loudly
            raise SystemExit(f"[security-issues] #{number} has no scan-finding marker: "
                             f"{issue.get('body') or ''!r}")
        key = _body_dedupe_key(issue.get("body") or "")
        # ANY scanner still reporting the (advisory, package) means the finding lives (issue #5066).
        if key in keys:
            if dry:
                reopened.append(f"#{number} ({key})")
                continue
            # `gh issue edit` has NO --state flag (issue #2621: the daily reconcile
            # crashed for 6 runs on `unknown flag: --state`). Reopen is its own subcommand.
            res = _gh(["issue", "reopen", str(number)], repo)
            if res.returncode != 0:
                raise SystemExit(f"[security-issues] cannot reopen #{number}: {res.stderr.strip()}")
            _gh(["issue", "comment", str(number), "--body",
                 "A merged PR's bare `closes #N` does not satisfy a scan-evidence acceptance box; "
                 "the latest scan still reports this finding, so it stays OPEN until a real scan "
                 f"clears it ({run_url or 'local run'})."], repo)
            reopened.append(f"#{number} ({key})")
        else:
            if dry:
                evidenced.append(f"#{number} ({key})")
                continue
            _gh(["issue", "comment", str(number), "--body",
                 f"CLEARED by a genuine scan — {CLEAR_COMMENT} {run_url or 'local run'} at "
                 f"`{sha or 'this head'}`."], repo)
            evidenced.append(f"#{number} ({key})")
    if reopened:
        print(f"[security-issues] reopened merge-closed scan-evidence issue(s): {', '.join(reopened)}")
    if evidenced:
        print(f"[security-issues] posted clearing evidence for merge-closed issue(s): "
              f"{', '.join(evidenced)}")
    if not reopened and not evidenced:
        print("[security-issues] reconcile: no merge-closed scan-evidence issue needs action")
    return 0


def dedupe(repo: str, dry: bool = False) -> int:
    """One-off merge of the duplicate pairs already on the board (issue #5066).

    For every `(advisory, package)` carried by more than one open issue: fold every extra's
    markers into the canonical body (the lowest number), comment each extra with the merge link,
    and close it with `state_reason=duplicate`. Idempotent: with no duplicate groups it does
    nothing.
    """
    index, duplicates = board_index(repo)
    if not duplicates:
        print("[security-issues] dedupe: the board has no duplicate (advisory, package) group")
        return 0
    merged = closed = 0
    for key, rows in sorted(duplicates.items()):
        canonical = index[key]
        number = int(canonical["number"])
        body = canonical.get("body") or ""
        seen = set(_marker_keys(body))
        markers = set(seen)
        for dup in rows:
            markers.update(_marker_keys(dup.get("body") or ""))
        extra = sorted(markers - seen)
        if extra and not dry:
            head, _, rest = body.partition("\n")
            new_body = head + "\n" + "\n".join(
                MARKER.format(source=s, advisory=a, package=p) for (s, a, p) in extra) + "\n" + rest
            res = _gh(["issue", "edit", str(number), "--body", new_body], repo)
            if res.returncode != 0:
                raise SystemExit(f"[security-issues] dedupe could not merge markers into #{number}: "
                                 f"{res.stderr.strip()}")
            merged += 1
        for dup in rows:
            dup_no = int(dup["number"])
            if dry:
                print(f"[security-issues] dedupe (dry): #{dup_no} -> #{number} ({key})")
                continue
            res = _gh(["issue", "close", str(dup_no), "--reason", "duplicate", "--comment",
                       f"Duplicate filing of the same finding ({key}). The canonical issue is "
                       f"#{number}, which now carries every scanner's marker."], repo)
            if res.returncode != 0:
                print(f"[security-issues] dedupe WARN: could not close duplicate #{dup_no}: "
                      f"{res.stderr.strip()}")
            else:
                closed += 1
    print(f"[security-issues] dedupe: merged markers into {merged} canonical issue(s), "
          f"closed {closed} duplicate issue(s)")
    return 0


def _pair_markers(finding: Finding, findings: list[Finding]) -> list[str]:
    """Markers of the OTHER scanners that reported this same (advisory, package) in this scan.

    A merged issue answers every scanner's own marker key, so neither re-files the pair on the
    next run (issue #5066).
    """
    others = {(f.source, f.advisory, f.package) for f in findings
              if f.dedupe_key == finding.dedupe_key}
    others.discard((finding.source, finding.advisory, finding.package))
    return [MARKER.format(source=s, advisory=a, package=p) for (s, a, p) in sorted(others)]


def plan(findings: list[Finding], existing: dict[str, dict]) -> dict[str, list]:
    """What apply would do: create new findings, update known ones, clear vanished keys.

    One finding per (advisory, package): when both scanners report the same pair, exactly one
    finding takes the create/update slot — the one naming a fixed version — and the other's
    marker rides into the merged body (issue #5066).
    """
    keys = {f.dedupe_key for f in findings}
    chosen: dict[str, Finding] = {}
    for f in findings:
        key = f.dedupe_key
        current = chosen.get(key)
        if current is None or (not current.fixed and f.fixed):
            chosen[key] = f
    return {
        "create": [f for key, f in chosen.items() if key not in existing],
        "update": [f for key, f in chosen.items() if key in existing],
        "clear": [key for key in existing if key not in keys],
    }


def apply(findings: list[Finding], repo: str, run_url: str = "", sha: str = "") -> int:
    existing, duplicates = board_index(repo)
    actions = plan(findings, existing)
    for label, (colour, description) in LABELS.items():
        _gh(["label", "create", label, "--color", colour, "--description", description,
             "--force"], repo)
    for finding in actions["create"]:
        body = body_for(finding, run_url, _pair_markers(finding, findings))
        args = ["issue", "create", "--title", finding.title, "--body", body]
        for label in finding.labels:
            args += ["--label", label]
        res = _gh(args, repo)
        if res.returncode != 0:
            raise SystemExit(f"[security-issues] create failed for {finding.dedupe_key}: {res.stderr.strip()}")
        number = res.stdout.strip().rstrip("/").rsplit("/", 1)[-1]
        if not number.isdigit():
            raise SystemExit(f"[security-issues] create for {finding.dedupe_key} printed no issue number: "
                             f"{res.stdout.strip()!r}")
        # The `--label` flags above are not trusted: they are dropped on the runner path (#724,
        # #781-#784). The POST + read-back is what makes the issue routable.
        set_labels(repo, int(number), finding.labels)
        print(f"[security-issues] created: {finding.key} -> {res.stdout.strip()}")
    for finding in actions["update"]:
        issue = existing[finding.dedupe_key]
        # One issue stands for every scanner that reports this (advisory, package): merge the
        # markers of the current canonical body, of this scan's other findings for the pair,
        # and of every duplicate row, so no scanner re-files on the next run (issue #5066).
        markers = set(_marker_keys(issue.get("body") or ""))
        for other in findings:
            if other.dedupe_key == finding.dedupe_key:
                markers.add((other.source, other.advisory, other.package))
        for dup in duplicates.get(finding.dedupe_key, []):
            markers.update(_marker_keys(dup.get("body") or ""))
        markers.discard((finding.source, finding.advisory, finding.package))
        extra = [MARKER.format(source=s, advisory=a, package=p) for (s, a, p) in sorted(markers)]
        res = _gh(["issue", "edit", str(issue["number"]), "--body",
                   body_for(finding, run_url, extra)], repo)
        if res.returncode != 0:
            raise SystemExit(f"[security-issues] update failed for #{issue['number']}: {res.stderr.strip()}")
        # An existing issue that lost its labels is re-labelled, not left unroutable (#724).
        set_labels(repo, int(issue["number"]), finding.labels)
        print(f"[security-issues] updated: {finding.dedupe_key} -> #{issue['number']} "
              f"(markers: {len(extra) + 1})")
    for key in actions["clear"]:
        issue = existing[key]
        # The close names the scan that cleared it — run URL and measured sha — so a closed
        # finding is auditable back to the report that no longer reports it (issue #5003).
        res = _gh(["issue", "close", str(issue["number"]), "--comment",
                   f"{CLEAR_COMMENT} ({run_url or 'local run'}) at {sha or 'this head'}."], repo)
        if res.returncode != 0:
            # A remediation PR may still reference it (#717); report, never crash the run.
            print(f"[security-issues] WARN: could not close #{issue['number']}: {res.stderr.strip()}")
    # One (advisory, package) is one finding: the extra issues are the duplicates a single-page
    # read re-created (#5003) or the second scanner's separate filing (#5066), and they close
    # with a pointer to the canonical one.
    for key, rows in duplicates.items():
        canonical = existing[key]["number"]
        for dup in rows:
            number = int(dup["number"])
            res = _gh(["issue", "close", str(number), "--comment",
                       f"Duplicate filing of the same finding ({key}). The canonical issue is "
                       f"#{canonical}, which carries every scanner's marker; {CLEAR_COMMENT} "
                       f"it on the next run ({run_url or 'local run'})."], repo)
            if res.returncode != 0:
                print(f"[security-issues] WARN: could not collapse duplicate #{number}: "
                      f"{res.stderr.strip()}")
    print(f"[security-issues] created={len(actions['create'])} updated={len(actions['update'])} "
          f"cleared={len(actions['clear'])} duplicates-closed="
          f"{sum(len(rows) for rows in duplicates.values())}")
    return 0


def dry(findings: list[Finding]) -> int:
    """Print the plan and mutate nothing — the shape a reviewer reads before `apply` runs."""
    for finding in findings:
        print(f"CREATE {finding.title}")
        print(f"       labels: {', '.join(finding.labels)}")
        print(f"       marker: {finding.marker}")
        print(f"       {finding.current} -> {finding.fixed}")
    print(f"[security-issues] DRY: {len(findings)} issue(s) would be created or updated; nothing written")
    return 0


def nofix_findings(reports: Path = REPORTS, policy: dict | None = None) -> list[Finding]:
    """The no-fixed-version advisories that need a tracked, non-gating presence (#3319)."""
    return [f for f in issue_findings(reports, policy) if not f.fixed]


def scan_row(findings: list[Finding], sha: str) -> dict:
    """The ONE umbrella row this scan records, carrying its own SHA marker (issue #6558).

    The sha stays in the row so a scan's own report is still searchable; the umbrella itself is
    keyed on the class marker, which is what stops every scan filing a new rollup.
    """
    detail: list[str] = []
    for finding in findings[:12]:
        owner = ss.image_owner(finding.image) or {}
        owner_file = str(owner.get("owner") or "NO OWNER in containers/scanned-images.json")
        detail.append(f"`{finding.advisory}`/`{finding.package}` in "
                      f"`{finding.image or 'the working tree'}` (owner: {owner_file})")
    if len(findings) > 12:
        detail.append(f"... and {len(findings) - 12} more in the report")
    return {
        "marker": ROLLUP_MARKER.format(sha=sha or "unknown-sha"),
        "line": (f"- {date.today().isoformat()} scan `{(sha or 'local')[:10]}`: "
                 f"{len(findings)} no-fix advisory/advisories — " + "; ".join(detail)),
    }


def rollup_body(findings: list[Finding], run_url: str = "", sha: str = "") -> str:
    """The one backfill issue: every no-fix advisory with the image and the file that owns it."""
    rows: list[str] = []
    for finding in findings:
        owner = ss.image_owner(finding.image) or {}
        owner_file = str(owner.get("owner") or "NO OWNER in containers/scanned-images.json")
        rows.append(
            f"{finding.advisory} / `{finding.package}` `{finding.current}` in "
            f"`{finding.image or 'the working tree'}` — owner: {owner_file}")
    return issue_body.render(
        marker=ROLLUP_CLASS_MARKER,
        problem=(f"{len(findings)} no-fixed-version HIGH/CRITICAL advisories were detected but "
                 "the old `require_fix=true` filter kept them off the tracker (issue #3319)."),
        why=("A detected advisory with no upstream fix is still exposure in the image this "
             "repository publishes. Invisible, it can never be accepted, rebased onto a patched "
             "base or republished by an owner."),
        how=[
            "Read each row's owner file (the `containers/scanned-images.json` entry of the image "
            "the scan measured) and decide: rebuild from a patched base, drop the package, or "
            "record an explicit acceptance.",
            "Republish the image and let the next daily scan re-measure the digest named on each "
            "row; the rollup is a backfill of the historical report, not a scanner verdict.",
            "New no-fix advisories are filed by `make security-issues` with the "
            "`no-fix-available` label — tracked, never `auto-fixable`, never a bump floor.",
        ],
        benefit=("Every detected no-fix advisory is visible with an owning file, while "
                 "`make security-bumps-plan` still derives floors only from advisories that name "
                 "a fixed version."),
        acceptance=[
            f"all {len(findings)} advisories below appear in the tracker with an owning image/file",
            "the next published digest no longer reports them, or an owner records acceptance",
            "no gate was widened: `fail_on`, `pr_fail_on` and `enforce_events` are unchanged",
        ],
        technical=[
            f"**Run:** {run_url or '(local `make security-scan-all`)'}",
            f"**Measured sha:** `{sha or 'unknown'}`",
            f"**Count:** {len(findings)} no-fix advisories in this report",
            # The scan's own marker rides in the umbrella body, so a report is still findable by
            # its sha even though the umbrella is keyed on the class (#3319, #6558).
            issue_batch.row_line(scan_row(findings, sha)),
            *rows,
        ],
        not_covered=[
            "The syft registry root cause of the aborted image scan is #2967, not this rollup.",
            "Advisories with a fixed version are filed individually and are the only bump inputs.",
        ],
    )


def rollup(findings: list[Finding], repo: str, run_url: str = "", sha: str = "",
           dry: bool = False) -> int:
    """Record this scan in the ONE rollup umbrella; never closes anything (the daily `apply` still does).

    The rollup was keyed on the scan sha, so every scan filed a fresh issue - the per-scan storm
    issue #6558 names. The umbrella is keyed on the CLASS marker; each scan appends a row carrying
    its own sha, so a scan's own report stays findable and the leg's dedupe read is unchanged.
    """
    if not findings:
        print("[security-issues] no no-fix advisory to record; nothing to write")
        return 0
    row = scan_row(findings, sha)
    if dry:
        print(rollup_body(findings, run_url, sha))
        print(issue_batch.row_line(row))
        print(f"[security-issues] DRY: rollup of {len(findings)} no-fix advisory/advisories; "
              "nothing written")
        return 0
    reason, on_record = issue_batch.file_batch(
        repo,
        marker=ROLLUP_CLASS_MARKER,
        title="security(no-fix): the rollup of advisories with no fixed version",
        problem="", why="", how=[], benefit="", acceptance=[], technical=[],
        rows=[row], heading="Scans on record",
        body=rollup_body(findings, run_url, sha),
    )
    if reason:
        raise SystemExit(f"[security-issues] rollup write failed: {reason}")
    for label, (colour, description) in LABELS.items():
        _gh(["label", "create", label, "--color", colour, "--description", description,
             "--force"], repo)
    number = issue_batch.umbrella_number(repo, ROLLUP_CLASS_MARKER)
    if number is None:
        raise SystemExit("[security-issues] the rollup umbrella carries no number — its label "
                         "cannot be applied, so the advisories would be invisible (issue #724)")
    set_labels(repo, number, ["security", "vulnerability", "severity:high",
                              "component:container", NOFIX_LABEL])
    print(f"[security-issues] rollup #{number} records scan {(sha or 'local')[:10]}: "
          f"{len(findings)} no-fix advisory/advisories, {len(on_record)} scan marker(s) on record")
    return 0


def _comment_bodies(repo: str, number: int) -> str:
    res = _gh_api([f"repos/{repo}/issues/{number}/comments", "--jq",
                   "[.[].body] | join(\"\\n\")"])
    if res.returncode != 0:
        raise SystemExit(f"[security-issues] cannot read comments of #{number}: "
                         f"{res.stderr.strip()}")
    raw = (res.stdout or "").strip()
    try:
        parsed = json.loads(raw) if raw else ""
    except json.JSONDecodeError:
        return raw
    if isinstance(parsed, list):
        return "\n".join(str(c.get("body") or "") for c in parsed)
    return str(parsed)


def _open_high(repo: str) -> list[dict]:
    query = f'repo:{repo} is:issue is:open label:"severity:high"'
    res = _gh_api(["-X", "GET", "search/issues", "-f", f"q={query}", "-f", "per_page=100",
                   "--jq", "{total_count: .total_count, items: [.items[] | "
                           "{number, title, comments, milestone, pull_request, labels: [.labels[].name]}]}"])
    if res.returncode != 0:
        raise SystemExit(f"[security-issues] cannot search OPEN severity:high issues: "
                         f"{res.stderr.strip()}")
    return list(json.loads(res.stdout or "{}").get("items") or [])


def ownership(repo: str, vehicle: str, sha: str = "", dry: bool = False) -> tuple[list[dict], int]:
    """Observe OPEN HIGH findings with no comment/PR/milestone and claim each with its fix path.

    The observation is the tracked artefact (#3319): an orphan is not merely counted, it is
    claimed with the concrete republish vehicle so the next reader has a fix path. Idempotent by
    the SHA+issue marker in an existing comment. (`dry` reads the tracker and prints, never writes.)
    """
    if not vehicle:
        raise SystemExit("[security-issues] ownership requires --vehicle (an issue/PR URL)")
    orphans = [i for i in _open_high(repo)
               # a no-fix ROLLUP is not a finding: it carries severity:high only so a reader can
               # find it, and already names every advisory's owner (#3319).
               if NOFIX_LABEL not in (i.get("labels") or [])
               and not i.get("comments") and not i.get("milestone") and not i.get("pull_request")]
    claimed = 0
    for issue in orphans:
        number = int(issue["number"])
        marker = OWNERSHIP_MARKER.format(sha=sha or "unknown-sha", number=number)
        if marker in _comment_bodies(repo, number):
            print(f"[security-issues] #{number} already claimed at {sha or 'unknown sha'}")
            continue
        body = "\n".join([
            marker,
            "",
            f"**CLAIM @ `{sha or 'unknown sha'}`** — this OPEN `severity:high` finding had "
            "zero comments, no linked PR and no milestone when observed.",
            f"**Fix path:** the finding lives in a published image; republish that image from its "
            f"owning file (`containers/agent/Dockerfile` for the agent cell) after the package is "
            f"patched, then let the next scan judge the new digest.",
            f"**Republish vehicle:** {vehicle}",
            "",
            "Re-measure: `gh api 'search/issues?q=repo:" + repo +
            "+is:issue+is:open+label:%22severity:high%22'` and read each issue's "
            "`comments`/`pull_request`/`milestone`.",
        ])
        if dry:
            print(f"[security-issues] DRY claim #{number}: {issue.get('title') or ''}")
            continue
        res = _gh(["issue", "comment", str(number), "--body", body], repo)
        if res.returncode != 0:
            raise SystemExit(f"[security-issues] cannot claim #{number}: {res.stderr.strip()}")
        claimed += 1
        print(f"[security-issues] claimed #{number} with vehicle {vehicle}")
    print(f"[security-issues] ownership: {len(orphans)} orphan(s) observed, {claimed} claimed"
          + (" (DRY)" if dry else ""))
    return orphans, claimed


def check() -> int:
    """The label roster and the policy must be sane before an issue is filed."""
    problems: list[str] = []
    pol = ss.policy()
    severities = {str(s).lower() for s in pol.get("issue_severities") or []}
    if not severities:
        problems.append("security-policy.json: `issue_severities` is empty — no finding becomes an issue")
    if not severities <= {str(s).lower() for s in pol.get("fail_on") or []}:
        problems.append("security-policy.json: `issue_severities` is not a subset of `fail_on`")
    for severity in severities:
        if f"severity:{severity}" not in LABELS:
            problems.append(f"LABELS has no `severity:{severity}`: the issue cannot be filtered")
    for component in ("component:python", "component:container", "component:code"):
        if component not in LABELS:
            problems.append(f"LABELS has no `{component}`")
    if "auto-fixable" not in LABELS:
        problems.append("LABELS has no `auto-fixable`: the remediation bot has nothing to select")
    if NOFIX_LABEL not in LABELS:
        problems.append(f"LABELS has no `{NOFIX_LABEL}`: a no-fix advisory would be invisible "
                        "(issue #3319)")
    if "auto-fixable" in labels_for("high", "component:container", False):
        problems.append("a finding with no fixed version is labelled `auto-fixable` — the bot "
                        "would promise a fix it cannot apply (issue #3319)")
    if ROLLUP_CLASS_MARKER not in rollup_body(
            [Finding(advisory="CVE-1", package="runc", current="1", fixed="", severity="high",
                     source="trivy", image="ghcr.io/o/r/agent:latest@sha256:" + "ab" * 32)],
            "https://github.com/o/r/actions/runs/1", "abc123"):
        problems.append("the rollup umbrella does not carry its class marker (issues #3319, #6558)")
    if ROLLUP_MARKER.format(sha="abc123") not in issue_batch.row_line(
            scan_row([Finding(advisory="CVE-1", package="runc", current="1", fixed="",
                              severity="high", source="trivy")], "abc123")):
        problems.append("the per-scan rollup row does not carry its own sha marker, so a scan "
                        "cannot tell it is already on record (issue #6558)")
    # The marker is the idempotency key: it must round-trip through MARKER_RE.
    # A semgrep SAST finding's package is `path:line`; the marker holds it like any other package.
    for source, advisory, package in (("trivy", "CVE-1", "numpy"), ("grype", "GHSA-1", "openssl"),
                                      ("semgrep", "sqlalchemy-execute-raw-query", "app.sql.py:5")):
        text = MARKER.format(source=source, advisory=advisory, package=package)
        m = MARKER_RE.search(text)
        if not m or (m.group(1), m.group(2), m.group(3)) != (source, advisory, package):
            problems.append(f"the marker does not round-trip for {source}:{advisory}:{package}")
    # Issue #5003: the board is only reconciled if the read walks every page. A single
    # newest-first page silently re-files findings past row 200 and can never clear them.
    # Issue #5066: the page parameter has to ride the REST endpoint — `gh issue list`
    # rejects `--page` outright.
    src = Path(__file__).read_text()
    if "page=" not in src or "BOARD_PAGE" not in src:
        problems.append("the tracker board is read as one newest-first page again — findings past "
                        "that page are re-filed and cleared findings never close (issue #5003)")
    # Issue #5066: the grouping key is (advisory, package); the scanner is provenance, not identity.
    if _body_dedupe_key(MARKER.format(source="grype", advisory="GHSA-2", package="openssl")) \
            != "GHSA-2:openssl":
        problems.append("the board dedupe key still carries the scanner — trivy and grype would "
                        "file the same advisory as two issues (issue #5066)")
    merged = body_for(Finding(advisory="CVE-9", package="numpy", current="1.0", fixed="1.1",
                              severity="high", source="trivy"),
                      "https://github.com/o/r/actions/runs/1",
                      extra_markers=[MARKER.format(source="grype", advisory="CVE-9", package="numpy")])
    groups = {m.groups() for m in MARKER_RE.finditer(merged)}
    if {("trivy", "CVE-9", "numpy"), ("grype", "CVE-9", "numpy")} - groups:
        problems.append("the extra scanner markers do not round-trip through MARKER_RE "
                        "(issue #5066)")
    if not merged.startswith(MARKER.format(source="trivy", advisory="CVE-9", package="numpy")):
        problems.append("a merged body's first line is no longer its own marker (issues #745, #5066)")
    if problems:
        print(f"[security-issues] {len(problems)} problem(s):")
        for item in problems:
            print(f"  - {item}")
        return 1
    print(f"[security-issues] OK: {len(LABELS)} labels, issue_severities={sorted(severities)}, "
          "marker round-trips")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=("plan", "apply", "check", "reconcile", "dedupe",
                                        "rollup-nofix", "ownership"))
    ap.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    ap.add_argument("--reports", default=str(REPORTS))
    ap.add_argument("--run-url", default=os.environ.get("SECURITY_RUN_URL", ""))
    ap.add_argument("--sha", default=os.environ.get("GITHUB_SHA", ""),
                    help="the head sha the scan ran at — named in the clearing comment (issue #1693)")
    ap.add_argument("--dry", action="store_true", help="print what a write would do, mutate nothing")
    ap.add_argument("--vehicle", default=os.environ.get("SECURITY_VEHICLE", ""),
                    help="issue/PR URL that owns the republish, for the `ownership` claim")
    args = ap.parse_args(argv)
    if args.command == "check":
        return check()
    if args.command == "dedupe":
        if not args.repo:
            raise SystemExit("[security-issues] set --repo (or $GITHUB_REPOSITORY) to dedupe the board")
        return dedupe(args.repo, dry=args.dry)
    if args.command == "rollup-nofix":
        findings = nofix_findings(Path(args.reports))
        if not args.repo:
            raise SystemExit("[security-issues] set --repo (or $GITHUB_REPOSITORY) to file a rollup")
        return rollup(findings, args.repo, args.run_url, args.sha, dry=args.dry)
    if args.command == "ownership":
        if not args.repo:
            raise SystemExit("[security-issues] set --repo (or $GITHUB_REPOSITORY) to observe the tracker")
        ownership(args.repo, args.vehicle, args.sha, dry=args.dry)
        return 0
    findings = issue_findings(Path(args.reports))
    if args.command == "plan":
        return dry(findings)
    if not args.repo:
        raise SystemExit("[security-issues] set --repo (or $GITHUB_REPOSITORY) to file issues")
    if args.command == "reconcile":
        return reconcile(findings, args.repo, args.run_url, args.sha, dry=args.dry)
    return apply(findings, args.repo, args.run_url, args.sha)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

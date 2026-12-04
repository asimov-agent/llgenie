# Git-ref engine pin reachability (issue #3529)

Date: 2026-12-04. Issue: #3529 (own-domain audit finding, marker
`<!-- audit-finding: engine-gitref-pin-existence-never-revalidated @222e346f... -->`
— never auto-closed by a scanner run). OpenSpec change: `gitref-pin-reachability`.

## What was verified against the spec

- `scripts/check_engine_pins_published.py` gained `git_ref_pins(root)` (params with
  both `repo` and `pinned`), `_github_api(path)` (anonymous, token-free like
  `_digest_http`), `github_commit_exists(repo, ref, pinned)` and `check_sources(...)`.
  Verdicts: `SOURCE OK`, `SOURCE DANGLING` (names engine, repo, ref, full sha, exit 1),
  `SOURCE UNREACHABLE` (inconclusive: never red, never claimed verified).
- Annotated-tag pitfall, measured live: `sgl-project/sglang@v0.5.23`'s pinned sha
  `7df5dd09bc2f...` is a TAG OBJECT sha, so the commits endpoint answers
  `422 "No commit found for SHA"`. `git ls-remote` shows the tag ref resolves to
  exactly that object. The probe therefore checks `git/refs/tags/<ref>` on every
  commit miss before declaring a pin dangling.
- Wiring: `make check-engine-pins-published` (repin scope) runs `check` then
  `check-sources` on the same scope; `make check-engine-pins-valid` sweeps `--all`
  of both. The manifest probe is never replaced.

## Key decisions

- Non-200 answers other than 404/422 (rate limit, 5xx, dropped connection) are
  inconclusive by design — a transient upstream never reddens a PR, and an
  unanswered probe never claims a pin is verified.
- Each distinct `(repo, pinned)` is probed once even when fork-cells share it.
- Pinless params (prebuilt-wheel engines) pin no source and are never probed.

## Status

`pytest tests/test_check_engine_pins_published.py` rc=0 (67 passed, including the
annotated-tag and gone-commit hermetic controls). Live
`make -s check-engine-pins-valid` rc=0: all 15 committed git-ref pins
`SOURCE OK` (issue #3529's audit at `222e346f` said "no live dangle"; the gate now
proves it on every run instead of assuming it).

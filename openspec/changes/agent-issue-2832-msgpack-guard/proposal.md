# Proposal — agent-issue-2832-msgpack-guard (#2832)

## Why

The daily published-image scan (run 46146210282, 2026-11-28T12:50Z) filed GHSA-6v7p-g79w-8964 against `msgpack` 1.1.2 in `ghcr.io/asimov-agent/llgenie/agent:latest@sha256:ac87c72d…`. The issue names `containers/agent/Dockerfile` as the file that ships the package, but at freshly fetched `origin/main` `c374a55671aa1311d8845451c1bd6a86401b7fef` neither the tree nor its history spells `msgpack` in that Dockerfile or a requirements file.

A pinned-trivy scan of the currently published `agent:latest@sha256:1254e6caf54c…` (2026-11-28T23:32Z) still reports BOTH GHSA-6v7p-g79w-8964 and CVE-2026-114613 for `msgpack` 1.1.2. Extracting the layer trivy attributes the finding to showed the actual source: `pip/_vendor/msgpack/__init__.py` with `__version__ = 1.1.2` inside the two bundled Python 3.14 toolchains (`pip` 26.2.2). The image's `/usr/local` Python 3.11 has `pip` 26.3 and vendors `msgpack` 1.2.4 — it is not reported. The finding is therefore a pip-vendored copy, not a uv wheel or a repo dependency pin.

Patching a throwaway container by upgrading pip to 26.3 in those interpreters removed both advisories in a pinned-trivy re-scan of the patched image. That is the fix to land in the Dockerfile.

## What Changes

1. `containers/agent/Dockerfile` gains a build step that upgrades pip to `>=26.3` in every interpreter the image ships — the Hermes tools Python, both uv-managed CPython installs and `/usr/local/bin/python3` — and asserts at BUILD time that `pip._vendor.msgpack` is at least 1.2.1. `--break-system-packages` is needed for the PEP-668-marked uv installs.
2. The same Dockerfile gains a secondary cache guard (`ARG MSGPACK_GUARD_ROOTS`, default `/home/agent /usr/local /opt`) that refuses a leftover 1.1.2 wheel/dist-info, so a future rebuild cannot reintroduce the package by a different path. Nothing is suppressed and no scanner pin moves.
3. `tests/test_agent_image_refresh.py` gains two behavioural regressions that read the shipped steps out of the real Dockerfile: one executes the cache guard against a temporary tree (1.1.2 refused, 1.2.3 accepted), the other executes the shipped vendored-version assertion against a fabricated `pip._vendor.msgpack` (1.1.2 refused, 1.2.1/1.2.4 accepted).
4. Docs: an `agent-wiki` entry, a `docs/changes.d/` fragment and its generated `CHANGES.md` row, naming #2832.

## Impact

- The Dockerfile is an agent-image hash input (`ci_images.tag`), so the image tag moves and the publish lane rebuilds on its normal trigger. No PR job pulls the agent image by content hash, so PR CI is unaffected.
- The scan that clears the advisory is the published-image scan's own pipeline action (issue #2706 / `security-issues`): this change does not hand-close #2832, hand-merge a PR, or dispatch a pipeline of its own.
- Other packages/other advisories in the same image are separate issues and are untouched.

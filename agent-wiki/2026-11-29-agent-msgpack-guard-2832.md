# 2026-11-29 — patching pip's vendored msgpack in the agent image (issue #2832)

The 2026-11-28T12:50Z published-image scan (run 46146210282) filed GHSA-6v7p-g79w-8964 against
`msgpack` 1.1.2 in `ghcr.io/asimov-agent/llgenie/agent:latest@sha256:ac87c72d…`. At freshly fetched
`origin/main` `c374a55671aa1311d8845451c1bd6a86401b7fef` neither the tree nor its history spells
`msgpack` in `containers/agent/Dockerfile` or a requirements file.

## Finding

A pinned-trivy scan of the currently published digest `sha256:1254e6caf54c…` (23:32Z, 2026-11-28)
still reported BOTH `GHSA-6v7p-g79w-8964` and `CVE-2026-114613` for `msgpack` 1.1.2. Extracting the
layer trivy attributed the finding to (`sha256:6a54ae47…`) showed the source:

- `…/tools/python-3.14.9+20261021-linux-x64/lib/python3.14/site-packages/pip/_vendor/msgpack/__init__.py`
- `…/.local/share/uv/python/cpython-3.14{,-9}-linux-x86_64-gnu/lib/python3.14/site-packages/pip/_vendor/msgpack/__init__.py`

Each has `__version__ = "1.1.2"`, shipped by pip 26.2.2. The image's `/usr/local` Python 3.11 has
pip 26.3 and vendors msgpack 1.2.4 and is not reported. The uv wheel cache holds 1.2.3 wheels and
contains no 1.1.2 artifact — so a cache-only guard would NOT have caught this.

## What changed

- `containers/agent/Dockerfile` now upgrades pip to `>=26.3` in every bundled interpreter (Hermes
  tools, both uv-managed CPython installs, `/usr/local/bin/python3`) and executes an inline
  assertion that `pip._vendor.msgpack >= 1.2.1`, failing the build otherwise. `--break-system-packages`
  is required for the PEP-668-marked uv installs.
- A secondary `ARG MSGPACK_GUARD_ROOTS` build guard refuses any leftover `msgpack` 1.1.2
  wheel/dist-info under `/home/agent /usr/local /opt`, closing the other path a future rebuild could
  take.
- `tests/test_agent_image_refresh.py` extracts both shipped `RUN` snippets from the real Dockerfile
  and executes them against fixtures: the cache guard refuses 1.1.2 and accepts 1.2.3; the pip
  assertion refuses 1.1.2 and accepts 1.2.1/1.2.4. `pytest … -q` → 10 passed.

## Verification

- Pinned trivy (`ghcr.io/asimov-agent/llgenie/trivy:0abec50ba0db`), local Docker source, current
  `agent:latest`: 2 msgpack findings (GHSA-6v7p-g79w-8964 + CVE-2026-114613) at 1.1.2.
- Same image with pip upgraded in a throwaway container and committed: 0 msgpack findings. No
  scanner pin, policy or gate was weakened.

## Key decisions

- No phantom re-fix: the issue's premise (the Dockerfile builds msgpack 1.1.2) is wrong; the real
  source is pip's vendored copy, so the fix upgrades pip where the advisory actually lives.
- No scanner policy change, no hand-close, no pipeline dispatch, no hand-merge. The published-image
  pipeline (issue #2706 / `security-issues`) owns the scan that clears the issue.
- The Dockerfile edit moves the agent image content hash (`ci_images.tag`): the publish lane
  rebuilds on its normal trigger and the following daily scan records the cleared digest.

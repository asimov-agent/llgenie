## Why

Registry-liveness run 46931005969 (main, 2026-12-02T17:08Z) reddened the full-fleet
pin gate with two cells:

```
[pins] FAIL 2 committed image(s) are not published (of 29 checked)
[pins] NOT PUBLISHED ghcr.io/asimov-agent/llgenie/ollama:8ae8acb8-ed2893f5-vulkan (Remote end closed connection without response)
[pins] NOT PUBLISHED ghcr.io/asimov-agent/llgenie/sglang:7df5dd09-7da30d41-cuda (Remote end closed connection without response)
```

Both tags resolve a manifest when the same probe is run directly (`scripts/engine_image._digest_http`,
measured 2026-12-02 from this host): `ollama:8ae8acb8-ed2893f5-vulkan` →
`sha256:689adcc5c…`, `sglang:7df5dd09-7da30d41-cuda` → `sha256:95f825123…`. The other 27 cells
in the same run answered fine, so the registry was reachable — the two lookups hit a dropped
connection, and `engine_image._digest_http` returns `("", <exception text>)` for a 404 and for a
socket error alike. The gate therefore asserts a publish gap it never observed.

The same conflation drives the tracking-issue filer, which greps the launcher check for
`NOT PUBLISHED`. It filed #5008 (`llama-cpp-prism:43f31f40-c6a59bc3-cpu`), #5009
(`strata:0a80d5e5-e6e19f91-rocm`) and #5010 (`vllm:0c57b419-ff61d9c3-cpu`) on 2026-12-02 — all
three resolve manifests (measured `sha256:419841852…`, `sha256:aa097cf5c…`, `sha256:1dede60b9…`).
Every one of those false positives also dispatches an `engine-build push=true` sweep for a cell
that is already published.

## What Changes

- The manifest probe answers with a **classified reason**: `manifest unknown` when the registry
  answers 404, `registry unreachable: <error>` when the request itself failed (token fetch,
  dropped connection, any non-404 HTTP status).
- A probe that fails for a reason other than `manifest unknown` is **retried** a bounded number
  of times (3 attempts, 2 s then 4 s backoff) before any verdict; a `manifest unknown` is
  definitive and is never retried.
- Only a `manifest unknown` produces `NOT PUBLISHED`, the `[select]` dispatch contract line, or
  an `[aliasmove]` heal line. A ref the registry could not answer for prints `UNREACHABLE`,
  reddens the check as *inconclusive* (a gate that cannot verify must not report green), and
  files no issue and dispatches no build.
- `scripts/check_engine_launchers.py` judges registry reachability through the same classifier
  instead of a bare container-runtime exit code.
- The `registry-liveness` issue filer names the inconclusive refs explicitly instead of exiting
  with "gate red but no NOT PUBLISHED named".

## Not covered

- The three issues the false positives already filed (#5008, #5009, #5010) are closed by the
  measured probe evidence in the landing comment, not by this code change.

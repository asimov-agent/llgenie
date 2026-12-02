# Change: stop the security-scan lane from re-verifying its own deferral build against the registry

## Why

The daily `security-scan.yml` lane has been red on every run since 2026-11-28 at `mk/security.mk:62 security-scan-images`, on the line:

```
[security-scan] syft: the registry cannot answer for ghcr.io/asimov-agent/llgenie/syft:1844da087d23, so the pinned image sha256:f59cf75c... cannot be verified (issue #2609)
```

`syft:1844da087d23` is not published in GHCR — the publish lane reports `[ci-images] push-check asimov-agent/llgenie/syft: the credential CANNOT push (403): permission_denied: write_package` (run 46754808092). So the SBOM stage builds it locally as a deferral (issue #2518). Later in the same run the image-scan stage resolves the very same ref: `docker image inspect` succeeds because the deferral put it in the daemon, and `ensure_image` then runs the registry verification path (issue #2609) on a ref that was never published, exiting non-zero before any published image is scanned.

Consequence: no container advisories are produced, so the ~1,049 open `security` issues with `component:container` (e.g. #4528) can never be cleared — the reconciler has nothing to match them against.

## What Changes

- `scripts/security_scan.py` records every ref a run builds locally as a deferral, in one set (`_DEFERRAL_BUILT`).
- When the daemon already holds a ref that this run built, `ensure_image` verifies it through the deferral path (issue #2518) instead of querying the registry.
- A ref that comes from the registry is still required to match `digests.json` (issue #2609) — the deferral memory changes nothing for published images.

## Impact

- Affected: `scripts/security_scan.py`, `tests/test_security_scan.py`.
- The image-scan stage runs, so published engine images and the agent image are scanned by digest and the security issues they carry can be reconciled and closed with scan evidence (issue #5005).

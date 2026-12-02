# Security-scan lane: a deferral-built scanner is no longer re-verified against the registry

Issue #5005, #5007.

## Verified against the spec

`openspec/changes/scanner-deferral-reverify/` — requirement "a ref built by this run is verified
against the build, not the registry", with both scenarios covered by tests:
`test_a_deferral_built_ref_is_not_re_verified_against_the_registry` (deferral survives a second
resolution) and the unchanged moved-tag / stale-copy tests (issue #2609 still refuses a published
ref whose digest moved).

## Key decisions

- The failure was not a missing package, it was bookkeeping. Measured on run 46444723557:
  `[security-scan] syft: the registry cannot answer for
  ghcr.io/asimov-agent/llgenie/syft:1844da087d23` — the SBOM stage built that ref locally (issue
  #2518), the image-scan stage then found it in the daemon and re-ran the registry check (issue
  #2609) on a tag that was never published (publish lane, run 46754808092:
  `push-check asimov-agent/llgenie/syft: the credential CANNOT push (403): permission_denied:
  write_package`). The lane exited at `mk/security.mk:62` before any published image was scanned.
- One set, `_DEFERRAL_BUILT`, is the record; nothing else changes the verification contract. A ref
  from the registry still has to match `digests.json`, and a deferral still prints the digest it
  built — no target is skipped (issue #2706).

## Status

Landed in PR #5007; the lane's own verdict is the CI run of `security-scan.yml`, which now has to
reach the image-scan stage. This is what unblocks closing the open `component:container` security
issues, since the reconciler (#5004) can only close findings a scan actually reports.

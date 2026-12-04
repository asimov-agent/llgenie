# Change: Scan every published engine x variant cell in the daily security lane

Issue: #5867 (follow-up to #3157, #3175, #5062)

## Why

`make security-scan-coverage` asserts `published <= scanned`, where `published` comes from the
committed publish matrix and `scanned` comes from the `containers/scanned-images.json` allow-list plus
the `published-scan-*` artifacts the publish lane uploads. Four published cells — sglang/cuda,
sglang/rocm, strata/rocm, tensorrt-llm/cuda — have no publish run carrying a scan artifact anywhere in
a 45-day walk of successful `engine-build.yml` runs, so no lane measures them. Their findings can only
be discovered by a container start (issue #3175), which is exactly the gap #3157 asked to close.

## What Changes

- The daily image-scan step derives its targets from the published census, not only the allow-list:
  every published cell that has no report folded into `security-reports/` this run is scanned by the
  pinned trivy/syft/grype images, addressed by the registry index digest (issue #2706's rule).
- The allow-list keeps its role as the explicit, hand-owned roster; the new targets are additive, so
  `check-scanned-roster` and the subset assertion are unchanged.
- A published cell whose registry ref has no index digest is a hard failure, never a silent skip —
  the same rule `resolve_scan_targets` already enforces.

## Out of Scope

- Making rarely-published cells publish often enough to refresh inside the 30-day artifact window
  (filed as its own issue, #5868).

# published-image-scan-coverage — proposal

Issue: [#3157](https://github.com/asimov-agent/llgenie/issues/3157)

## Why

At `main` `11681f11b4b1d28a79764fdb25c8d13bf228af2e` the publish lane scans **every** engine image it
pushes: `.github/workflows/engine-build.yml`'s `published-image-scan` step runs
`make security-scan-published ENGINE=<id> ARCH=<variant>` with `continue-on-error: true`. Only one
published image (`llama.cpp/cuda`) is also named in `containers/scanned-images.json`, so the daily
lane judges that one. The other published images' Trivy/Syft/Grype reports are written into the
publish cell's workspace and die when its log expires: a HIGH/CRITICAL CVE in a wheel or base layer
of those images is never measured against `data/security-policy.json`, never filed by
`make security-issues`, and never handed to a pin owner. The lane's coverage test
(`test_the_committed_allow_list_and_both_lane_wirings_exist`) only asserted a non-empty allow-list,
so 1 published cell out of the whole matrix passed green. Scanning without keeping the evidence is
not coverage.

## What Changes

- The publish cell writes a `published-scan-<engine>-<variant>.meta.json` beside its normal
  `image-<slug>.*` reports, recording the engine, variant and the exact `ref@sha256:<digest>` it
  scanned (the #3036 attribution contract), and uploads the scan reports as a named artifact
  `published-scan-<engine>-<variant>` with 30-day retention. `continue-on-error: true` stays on the
  scan step: a scanner hiccup still cannot red an already-published, binary-verified cell.
- The daily lane gains `make security-published-reports`: it finds the most recent successful
  `engine-build.yml` runs with `gh`, downloads each `published-scan-*` artifact, and folds the
  reports into `security-reports/` through one digest-validating, deduplicating path. Those reports
  then flow through the existing `security-verdict` policy and `security-issues` filing path, tagged
  with the exact `ref@digest` (#3036), including findings from images not in the allow-list.
- `make security-scan-coverage` asserts a **subset**: every `(engine, variant)` from
  `engine_image.matrix(ci=True)` (DISABLED already excluded) must be covered by the allow-list or by
  a folded publish artifact. It is not an exact count, so adding an engine needs no test edit; a
  removed or unuploaded cell reds it. Both this and the fetch step are captured like the verdict and
  raised by the LAST workflow step, so findings that did arrive are still filed before a gap reds
  the run.
- A negative-control test proves the class is caught: with one published cell missing its report
  the gate is red, covering it passes, and an extra scanned cell is harmless (subset, never equality).
- An unattributed meta (no exact digest-pinned ref) is refused by both the coverage read and the
  fold, so a publish image finding can never be filed as a checkout dependency (#3036).

## Impact

- Affected: `.github/workflows/engine-build.yml`, `.github/workflows/security-scan.yml`,
  `scripts/security_scan.py`, `scripts/fetch_published_scans.py` (new), `mk/security.mk`, `Makefile`,
  `containers/scanned-images.json`, `tests/test_security_scan.py`, plus the note trio.
- No scan is weakened, skipped or replaced: the publish cell still scans every image by digest,
  and the daily lane still scans the allow-list images by digest and runs the known-vulnerable
  fixture proof. Reports travel instead of expiring; no 29-image daily re-scan is added.
- Artifacts expire after 30 days; the daily lane reads the most recent successful publish runs
  (`--limit 20` by default). A live cross-run download cannot be proven by a hermetic unit test and
  is listed under the PR's `Not covered` with the first daily run as the verification point.
- The measured published set at this head is 27 cells (`matrix(ci=True)`; the issue's 29 counted
  the two `vllm` GPU cells that `DEFAULT_CPU_ONLY` excludes). The subset assertion is deliberately
  count-free so both numbers stay honest across param changes.

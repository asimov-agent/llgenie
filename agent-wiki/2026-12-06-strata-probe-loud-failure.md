# 2026-12-06 — the strata verify probe fails loudly on a missing build stamp (issue #6231)

## What was done
- `tests/test_engine_version.py` splits the strata portability probe into two pure pieces:
  `strata_probe_script(src)` builds the shell, `parse_strata_probe(stdout, tag)` turns it into
  `(stamp dict, zmm count)`.
- The stamp check is now first in the chain: `if test -f engine/BUILD.json; then cat ...; else echo
  'MISSING-BUILD-STAMP'; exit 1; fi`. The old chain ended in `|| true`, so a missing stamp exited 0
  with an empty stdout and the return-code assert passed; the real defect surfaced as
  `ValueError: not enough values to unpack (expected 2, got 1)` (measured, run 47591450839, job
  `engine-build-strata-rocm`).
- Two hermetic tests run the exact script through `bash` in a temp directory: one with the stamp
  present, one without, asserting the exit code, the marker, and that the parser names the tag.
- The strata cells not producing `engine/BUILD.json` at all is issue #6230, out of scope here.

## Verified
- `pytest tests/test_engine_version.py -k "probe or strata"` — 3 passed, rc 0.
- `make -s check-docs`, `make -s check-wiring`, `make -s lint`,
  `make -s openspec-validate NAME=strata-probe-loud-failure` — rc 0.
- `make lane-preflight` — `preflight: OK (7 gate(s))`.

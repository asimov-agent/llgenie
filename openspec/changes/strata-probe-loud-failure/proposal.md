## Why

The strata verify cell cannot distinguish "the engine was never built" from "the engine was built
with AVX-512". Measured in run 47591450839 (job `engine-build-strata-rocm`, head `3154ea3bcb57`):
the probe chain is

```
cd /opt/llgenie/engines/strata/src && cat engine/BUILD.json && echo '---' && \
  objdump -d --no-show-raw-insn engine/strata --disassemble=ggml_cpu_init | grep -c zmm || true
```

The trailing `|| true` makes a missing `engine/BUILD.json` exit 0 with an empty stdout, so the
`assert r.returncode == 0` passes and the failure surfaces as
`ValueError: not enough values to unpack (expected 2, got 1)` at `tests/test_engine_version.py:95`.
A reader of the log sees a Python parsing error, not the missing artifact, and the cell's red is
unattributable. The missing stamp itself is its own work item, issue
https://github.com/asimov-agent/llgenie/issues/6230.

## What Changes

- The probe checks the stamp first and exits 1 with `MISSING-BUILD-STAMP` when
  `engine/BUILD.json` is absent, so the exit code carries the verdict.
- The stdout is parsed by `parse_strata_probe(stdout, tag)`, which raises an `AssertionError`
  naming the image tag and the missing file when the separator is absent.
- Both branches are proven hermetically: two tests run the exact probe script through `bash` in a
  temporary directory — one with the stamp, one without.

## Out of Scope

Making the strata cells actually produce `engine/BUILD.json` is issue
https://github.com/asimov-agent/llgenie/issues/6230; building the engine images stays with CI
(owner directive, 2026-11-11).

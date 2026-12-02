# Tasks

- [x] Refresh the vendored registry and quant catalog from the live Hub
  (`make -s sync-registry`, `make -s sync-quant-catalog` — both exit 0; registry
  stamp 2026-11-27T21:39:02Z, 120 models, 93 catalog models / 2159 quant links)
- [x] Re-render the trend matrix and the engine skill gap
  (`make -s render-trend-list-matrix` wrote 81 cases + 100 Hub answers;
  `make -s render-engine-skill-gap` and `make -s skills-validate` exit 0 with
  0 skill errors)
- [x] Prove the re-pin: `make -s check-trend-list-matrix` and
  `make -s check-trend-list-fresh` both pass — 81 cells agree with the live
  trending build, fingerprint `8b5bb053568fd9f1` for registry
  `2026-11-27T21:39:02Z` — the fingerprint the failing `ci-hf-live` run computed
  live (46807885493)
- [x] Re-render the derived VRAM scope view the registry stamp drives
  (`make -s render-vram-scope-view` then `make -s check-vram-scope-view` exit 0;
  the stale `2026-11-17T08:25:02Z` stamp is replaced by `2026-11-27T21:39:02Z`)

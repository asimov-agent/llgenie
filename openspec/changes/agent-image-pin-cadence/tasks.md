# Tasks: agent-image-pin-cadence

- [x] 1. Add `installer_pin`, `pin_findings` and `pin_age_days` to `scripts/fleet_docs_freshness.py`, reading `containers/agent/Dockerfile`'s `ARG HERMES_INSTALL_SCRIPT_SHA` and its `Measured <date> against <url>` stamp.
- [x] 2. Print the pin line (and the `installer-pin-aged` finding past `PIN_MAX_AGE_DAYS`) from `report()`; fold the provenance findings into `findings()` so `check` reddens them.
- [x] 3. Tests in `tests/test_fleet_docs_freshness.py`: young pin GREEN, unstamped pin RED, 30-day pin report-only finding, missing pin RED — `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_fleet_docs_freshness.py -q` → 10 passed rc=0.
- [x] 4. Live replay on this tree: `make -s fleet-docs-freshness-report` prints `installer pin: 834210f073bf44b4 measured 2026-12-07 (0 day(s) ago)` and `make -s check-fleet-docs-freshness` exits 0; `make -s agent-image-installer-sha` independently confirms the pinned sha (rc=0).
- [x] 5. `NAME=agent-image-pin-cadence make -s openspec-validate` passes; `make -s lint`, `make -s check-docs`, `make -s check-wiki-index`, `make -s check-wiki-graph` and `make -s check-wiring` are green on this tree.

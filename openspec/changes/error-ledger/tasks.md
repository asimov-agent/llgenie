## 1. Ledger and gate

- [x] `scripts/error_ledger.py` implements `report` (prints, exits 0) and `check` (fails closed)
- [x] `data/error-ledger.json` seeds the seven measured mistake classes
- [x] `mk/gates.mk` defines `error-ledger-report` and `check-error-ledger` with `.PHONY` entries

## 2. Wiring

- [x] `scripts/ci_unit.py` runs both targets
- [x] `scripts/issue_bot_gates.py` puts `check-error-ledger` in `FAST_GATES` and classifies `error-ledger-report` as deferred
- [x] `make lane-preflight` runs the gate (it reads `FAST_GATES`)

## 3. Documentation and corpus

- [x] `agent-wiki/entities/error-ledger.md` is an entity page per `agent-wiki/SCHEMA.md`
- [x] `agent-wiki/2026-12-08-error-ledger-6551.md` is the dated record and `docs/changes.d/2026-12-08-error-ledger-6551.md` its index row
- [x] `docs/BOTS.md` names both targets in prose and its generated table is regenerated with `make bots-targets-index`

## 4. Tests and gates verified before push

- [x] `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_error_ledger.py -q` passes (rc=0)
- [x] `make error-ledger-report` prints the ledger and exits 0
- [x] `make check-error-ledger` exits 0 on the committed ledger
- [x] `make lane-preflight` reports `preflight: OK`

## 1. The re-seater

- [x] `scripts/reseat_proofs.py` parses clauses, reports stale ones, re-measures before rewriting
      (verified: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_reseat_proofs.py -q` rc=0)
- [x] `make pr-proof-reseat` and `make pr-proof-report` defined in `mk/gates.mk` (verified:
      `make -s pr-proof-report PR=6553` rc=0)
- [x] `docs/BOTS.md` names both targets in prose (verified: `make -s check-docs` rc=0)
- [x] a dated `agent-wiki/` record and its `docs/changes.d` row exist

## 2. Verification before push

- [x] FAST gates green on this head
- [x] `make openspec-validate NAME=proof-reseat` exits 0
- [x] Wire `make check-pr-proofs` into the guard job and `ci-unit`, classify it in `scripts/issue_bot_gates.py`, and document it in `docs/BOTS.md` (issue #6556)

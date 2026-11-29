# Tasks

- [x] Add `claim`, `done` and `claim-check` to `scripts/bot_verdict.py`, with one marker shape shared by producer and gate.
- [x] Re-measure `headRefOid` at write time and refuse a moved head with a head-correction note.
- [x] Refuse a write-back with no claim, a later `bot-done:`, or an expired `ttl=`.
- [x] Add two-direction regression tests (no claim / live / done / expired / moved head / other bot / round trip / CLI).
- [x] Version the rule in the reviewer skill body + reference and document the CLI in `docs/BOTS.md`; the `SOUL.md` paragraph is filed as #3282 (the protected-file write was blocked in this headless session).
- [x] Add the note + index fragment and regenerate CHANGES.md.
- [x] Prove the changed tree locally: `make check-wiring`, `make check-docs`, `make check-claim-reader`, `make openspec-validate NAME=verdict-writeback-claim-3272` and 30 targeted claim tests all exit 0; the CI verdict at the PR head is reported on the PR.

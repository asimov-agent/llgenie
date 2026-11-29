# Tasks

- [x] 1. Extend `CLAIM_RE` with the `verdict` work value and add the `REVIEWER` identity constant (profile id kept verbatim)
- [x] 2. Let `claim_comment()` publish a verdict marker and name the state in its human sentence with the marker's own `ttl=`/`run=`
- [x] 3. Prove with the negative-control test that a live verdict claim holds for a non-reviewer reader and is released only by `bot-done:`, TTL, or run completion
- [x] 4. Negative control REDs on the base claim shape (`claims()` returned no verdict claim) and GREENs after the state change, with quoted CI run ids
- [x] 5. `make check-claim-reader` green and the bot-claims unit tests green; no module outside `scripts/bot_claims.py` re-opens the run-liveness read

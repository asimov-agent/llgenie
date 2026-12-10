# Tasks: hf-throttle-timeout-748

- [x] 1. Pass the expected size so the Hub size lookup never runs in the throttle suite.
- [x] 2. Name the child budget and report a timeout as a stalled child.
- [x] 3. Add a test that proves a stalled child is named (control: the message) and a docs record.
- [x] 4. Pre-push proofs: targeted pytest rc=0, `make openspec-validate NAME=hf-throttle-timeout-748` rc=0, `make lane-preflight` OK, `make test-unit` rc=0.

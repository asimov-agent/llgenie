# 2026-11-29 — the documented exemption count is now a checked claim (#3168)

`docs/SECURITY.md` tells the reader which red runs are deliberately unwatched. At
`origin/main 11681f11b4b1d28a79764fdb25c8d13bf228af2e` the page said "exactly one" was exempt while
`tests/fixtures/workflow-run-exemptions.json` held **35** entries; #3159 corrected the sentence
(#3171) but left it hand-counted, so the next roster edit could silently make the page wrong again.

`scripts/check_workflows.py` now parses the count sentence from `docs/SECURITY.md` and compares it
with `len(json.load(open('tests/fixtures/workflow-run-exemptions.json'))['workflows'])`. The fixture
is the roster of record. A mismatch is a finding at the sentence's real `docs/SECURITY.md:<line>`,
naming both counts; a page with no count sentence is also a finding, so deleting the claim cannot
make the gate pass. The rule is part of `findings()`, so `make check-workflows` carries it.

`tests/test_workflows_valid.py` plants a deliberately wrong count (3 against a 2-entry fixture),
asserts the red finding's line and both counts plus `check` exit 1, asserts a missing sentence
reds, and asserts the correct count gives a completely green tree and `check` exit 0. No exemption,
fixture entry, workflow name or gate was weakened. The work is tracked on #3168 and shipped as PR
#3188.

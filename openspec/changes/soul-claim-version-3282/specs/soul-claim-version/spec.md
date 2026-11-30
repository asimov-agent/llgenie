# Claim-before-write-back versioning specification

## ADDED Requirements

### Requirement: the tree carries the live claim-before-write-back rule
The reviewer profile's tree skill SHALL state the claim-before-write-back rule in
its own body (the nine lines added by #3272), and the tree SHALL carry
`references/verdict-writeback-claim.md`. The tree skill file SHALL be byte-identical
to the live skill file so a `make sync-agent-profile PROFILE=llgenie-pr-reviever`
does not delete a rule that exists only live.

#### Scenario: live-only rule folded
- GIVEN the tree skill and the live skill differ by only the #3272 claim section
- WHEN `cmp` compares the two files after the change
- THEN they are byte-identical and `make check-agent-profiles` reports no `live-longer`, `live-lines-missing` or `live-edited-not-tree` finding for that skill

#### Scenario: reference has a tree home
- GIVEN `references/verdict-writeback-claim.md` exists only in the live profile
- WHEN the change is applied
- THEN the tree carries the same 2242-byte file and `absent-from-tree` no longer names it

### Requirement: the reviewer charter states the duty itself
`agents/llgenie-pr-reviever/SOUL.md` SHALL carry a paragraph in its own voice
stating: the `bot-claim:` marker is posted before a trusted verdict write-back
with the `verdict` work, a `ttl=` deadline and the run/task id; `claim-check --head
<full-sha>` re-measures the head immediately before writing and a moved head is
refused; `bot-done:` releases on landing or abandonment. The paragraph SHALL name
the three commands and point at the skill reference for the worked lifecycle.

#### Scenario: protected-file refusal is handed over, not routed around
- GIVEN a `patch`/`write_file` to the SOUL is refused by the host protected-file guard after a full read
- WHEN the change is prepared for review
- THEN the complete SOUL body is posted verbatim on the PR ready to commit, the refusal is named in the PR and issue, and no alternate write path is used

### Requirement: three surfaces name the same three commands
The skill body, `references/verdict-writeback-claim.md` and `docs/BOTS.md` SHALL
all name `claim`, `claim-check` and `done`, and SHALL NOT contradict the SOUL
paragraph's duty. The documentation SHALL name the SOUL as the rule and the skill
as the procedure.

#### Scenario: command roster
- GIVEN the three surfaces after the change
- WHEN each is searched for the three `scripts/bot_verdict.py` subcommands
- THEN all three are present in each surface and no surface says a write-back may proceed without a live claim

### Requirement: gates are green at the fixing head
`make check-agent-profiles`, `make check-wiring` and `make check-docs` SHALL exit 0
at the fixing head, and the OpenSpec change SHALL validate.

#### Scenario: green at the head
- GIVEN the committed head of this change
- WHEN the four gates run
- THEN each exits 0 and the report quotes each rc with the head sha

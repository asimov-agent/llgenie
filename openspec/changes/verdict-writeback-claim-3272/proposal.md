# Verdict write-back publishes a machine-readable claim (#3272)

The reviewer lane announced an in-flight trusted-verdict write-back only in prose
(`BOT llgenie-pr-reviever · working on #…`) and in a kanban task. Neither is read by
the rebase bot, so a verdict could be written onto a head that had already moved:
the audit saw PR #3262 corrected twice after a rebase. This change makes the
reviewer publish a `bot-claim:` on the PR before the write-back, re-measure
`headRefOid` immediately before writing, and release the claim with a `bot-done:`
when the verdict lands or is abandoned. A gate refuses a write-back without a live
claim or against a moved head. It adds a refusal only — no acceptance tick is
weakened. The claim registry in `scripts/bot_claims.py` and rebase-bot's detector
are sibling issues #3270/#3271 and are not touched here.

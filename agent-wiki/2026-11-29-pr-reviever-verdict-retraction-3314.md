# Machine-readable retraction of a trusted bot verdict (issue #3314)

Finding filed by the empty-queue reviewer audit #1245 @ `41ae8e680`, re-measured at canonical
`origin/main@a708c909c6fb4546dd028b6fc319fcb6a1a71d6e` (fetched ref matched the commits API;
`AGENTS.md` 109563 b / 1602 l). The relevant sources are unchanged between the two shas
(`git diff 41ae8e680 a708c909c -- scripts/bot_verdict.py scripts/auto_merge.py
tests/test_bot_verdict.py` → empty).

## Re-measurement at `a708c909c`

Hermetic probe run from a fresh worktree at that sha, using the head's own module (`sys.path.insert(0,'.')`,
no network, no repo edits):

```
head = 'a' * 40
marker = '<!-- bot-verdict: head=aaaa… run=12345678901 verdict=approve reviewer=andyholst -->'
comments = [approve marker + "\n\nApproved.",
            "I was wrong. The verdict above is WITHDRAWN; do not merge on it."]

bot_verdict.parse(comments[1]['body'])          -> None
bot_verdict.verdict_for_head(comments, head)    -> {'head':'aaaa…','run':'12345678901',
                                                    'verdict':'approve','reviewer':'andyholst', 'author':'andyholst'}
# control: a second marker at the same head clears it
bot_verdict.verdict_for_head(comments + [changes marker run=12345678902], head)
                                                -> {'verdict':'changes','run':'12345678902', …}
```

`verdict_for_head` (`scripts/bot_verdict.py:115-154`) reads only `bot-verdict` marker comments and applies
"last trusted marker at this exact head wins"; a prose retraction is not parsed, so the withdrawn `approve`
stays load-bearing for `scripts/auto_merge.py:229,940,1222`. A second `verdict=changes` marker at the
same head is the safe, authorizes-nothing replacement and already works — it is simply not documented as
the completion step for a retraction.

## Contract to land in the reviewer lane

The reviewer SOUL already says "when you are wrong, retract in the PR, not in a DM" but has no encoding of
the machine-readable half (`grep -icE 'retract|withdraw|withdrawal'` → 2, both from that prose rule; the
tree has no reviewer skill file). The required duty: before a retraction is called complete, post a newer
`bot-verdict` marker for the SAME head with a fresh run id (`verdict=changes` until a dedicated withdrawal
state exists), and cite both run ids in the retraction comment. A marker at a different head clears
nothing; prose alone never changes verdict state.

The exact insertion is carried verbatim in the companion PR comment, ready to commit into
`agents/llgenie-pr-reviever/SOUL.md` after the existing "retract in the PR, not in a DM" paragraph. The
reviewer lane's `patch` write to that protected file was refused by the harness (approval prompt timed
out, no live user) after a full fresh read; the guard was not routed around. Applying the block is the
owner's call or an implementer lane's PR — this vehicle records the hand-over and the measurement only.

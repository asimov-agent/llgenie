# Claim before the write-back (issue #3272)

A trusted-verdict write-back re-pins prose onto a head. A rebase between the review and
the write-back makes that prose describe a commit nobody judged (measured twice on
#3262). Prose `BOT · working on #…` and a kanban task are invisible to rebase-bot;
only a `bot-claim:` on the PR is. So the verdict is not written into a void.

## The three commands

`scripts/bot_verdict.py` is the single producer and reader of the claim:

```bash
# 1. before you start: announce the work on the PR
python3 scripts/bot_verdict.py claim --repo asimov-agent/llgenie --pr <n> \
  --bot llgenie-pr-reviever --ttl 45 --run <run-or-task-id>

# 2. immediately before the write-back: re-measure the head and gate the write
python3 scripts/bot_verdict.py claim-check --repo asimov-agent/llgenie --pr <n> \
  --head <full-sha-the-verdict-judged> --bot llgenie-pr-reviever

# 3. when the verdict lands or is abandoned: release
python3 scripts/bot_verdict.py done --repo asimov-agent/llgenie --pr <n> \
  --bot llgenie-pr-reviever --what done|cancelled|gave-up
```

`claim-check` reads the PR's CURRENT `headRefOid` and exits 2 when it differs from
`--head`, when there is no live `bot-claim:` from `--bot`, when a later `bot-done:`
released it, or when `ttl=` elapsed. It never writes a verdict itself — a non-zero
exit means post a head-correction note, wait for a fresh run at the live head, and
re-claim. Do not work around a refusal by editing the marker or the clock.

The marker is `<!-- bot-claim: <bot> <ts> verdict ttl=<n>m run=<id> -->`; `run=` takes an
Actions run id or a task id (`t_85e4f6f2`). The `verdict` work value is added to the
shared claim registry by sibling issue #3270; rebase-bot's use of the marker is sibling
issue #3271. This module does not edit `bot_claims.py` and never opens the run-liveness
probe fenced by `scripts/claim_reader_guard.py`.

The release is `<!-- bot-done: <bot> <ts> <what> run=<id> -->`: `done` stamps the `run=`
of the claim it closes (read from the thread, or passed with `--run`), which publishes the
run's END state on the PR itself (issue #5030). Without it, a reader that has no kanban
board — every CI lane — cannot age a task-id claim and holds the PR for the whole TTL.

## Head discipline

Measure the head at the START of the review (write it into the BOT line), then pass
that exact sha to `claim-check` at write time. A `DIRTY`/`CONFLICTING` merge state is a
rebase lane's job; a stale-but-clean head is not a reason to rewrite the branch. Never
rebase or push a PR while a run at its head is in progress.

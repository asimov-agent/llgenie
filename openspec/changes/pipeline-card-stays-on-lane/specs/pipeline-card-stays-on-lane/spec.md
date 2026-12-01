# pipeline-card-stays-on-lane

## ADDED Requirements

### Requirement: A runtime block returns a pipeline card to its lane

A blocked card whose title contains `red-head` or `check-pr-` and whose last error matches `elapsed Ns > limit Ns` or `managed_worker_failed` is selected by `ci_failure_requeue.py`. Dry-run changes no status. `--apply` unblocks only the selected cards. A READ-ONLY MIRROR, the owner-only required_status_checks card, and a title with neither token stay blocked.

#### Scenario: a runtime-killed pipeline card is selected

Given a blocked card titled `red-head` or `check-pr-` whose last error is `elapsed 5451s > limit 5400s` or `managed_worker_failed`,
When `selectable` runs,
Then the card is selected.

#### Scenario: a mirror and a docs timeout stay blocked

Given a blocked READ-ONLY MIRROR, the owner-only required_status_checks card, or a docs card with neither title token,
When `plan` runs,
Then those cards are not selected.

#### Scenario: dry-run writes nothing

Given a board with one selected card and two held cards,
When `run(apply=False)` runs,
Then it prints `requeued=0` and calls no unblock.

### Requirement: The churn cap does not retire a pipeline card

`stall_reclaim.py` reclaims a pipeline card that already reached the reclaim cap. A card with no readable title, a mirror title, and any other title still block at that cap.

#### Scenario: a pipeline card at the cap is reclaimed

Given a stalled worker whose title contains `red-head` and `check-pr-` and whose reclaim count is already at the cap,
When `_act_on_stalled` runs,
Then it reclaims the card and does not block it.

#### Scenario: a non-pipeline card at the cap is blocked

Given a stalled worker whose title is empty or is a READ-ONLY MIRROR and whose reclaim count is already at the cap,
When `_act_on_stalled` runs,
Then it blocks the card and does not reclaim it.

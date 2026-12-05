# Change: the agent-image lane fires on every landing, not only on a filtered path

## Why

`publish-agent-image.yml` gained a `push: branches: ["main"]` trigger with the agent wiring as
its paths filter (PR #6146, merge `ee7dfb29d8159819702f5c3866e8e09309a83860`), and that trigger
has produced no run. Measured 2026-12-05 at head `91357167e`: the lane's run list is 45 runs and
every one is `workflow_dispatch`; the newest is 46387492045 from 2026-11-30. Two facts explain it:
GitHub cannot fire a workflow for the push that adds its own trigger, and the last landing that
touched the wiring (`fadb7c4f23e9`, `fix(agents): fold live profile behaviour back into the agents
tree`, 2026-12-05T04:07Z) is *earlier* than the trigger merge. So since the trigger landed, no
merge has qualified, and `ghcr.io/asimov-agent/llgenie/agent:latest` still labels the source of a
tree that is not `main`.

A trigger that has never fired is not a guarantee. The landing gate (#6154) can only report the
verdict; it cannot make the lane run. The lane needs a firing surface that is guaranteed to be
exercised by the very next landing.

## What Changes

- `publish-agent-image.yml` gains a `workflow_run` trigger on the main pipeline (`CI`, on
  `main`, `types: [completed]`) so **every landing onto main fires the lane**.
- The path-filtered `push` trigger and the `workflow_dispatch` override stay: the filter is still
  the agent tag's own input list, and the human override stays the emergency path (issue #2935).
- A firing that changed nothing defers without building: `publish agent` looks the content hash
  tag up, builds nothing when it is already on GHCR, and still moves `:latest` onto it
  (issue #5915's idempotence).
- The lane's header comment states the firing surface the trigger block actually carries, and a
  guard job still precedes every secret read (issue #495/#510 shape).
- Tests pin both halves: the firing surface of the trigger, and the deferral of a firing whose
  hash is already published.

## Benefit

`:latest` stops being an assumption. The next landing onto main provably runs the lane, the lane
republishes only when the wiring hash changed, and the agent legs stop preflighting a container
that is not the tree they are running.

## Not covered

Out-of-scope items are filed as their own issues, not prose here (issue #6151 refreshes the host
launchers once the fleet repin publishes; issue #6149 runs the tag GC with a token that can
delete GHCR versions).

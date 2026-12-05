# Change: Prove the agent-image lane lands, at every landing

## Why

PR #6146 gave `publish-agent-image.yml` a `push: main` trigger, so the merge that changes the agent wiring publishes `llgenie/agent:latest`. Nothing yet *reads back* that the lane landed. Issue #5945 measured the gap at head `8b7bbe177d70241191c16b048c4f60e364df5ede`: `make agent-image-source-check` exits 2 with `the image labels its source 8262097c42cd, this checkout hashes to 81cf9971d8a2` — the published `:latest` still dates to the 2026-11-30 dispatch (run 46387492045) while 26 `agents/`/`.hermes/skills` files and `containers/agent/Dockerfile` landed since. A trigger that no one verifies is a trigger that quietly never fires: every agent-leg preflight keeps running a stale image, and the drift stays invisible until a bot dies mid-run.

## What Changes

- The landing record (`make post-merge-live-check`) gains a **third read**: the `publish-agent-image.yml` lane. It is conditional, not a battery — it is required only when a landing on `main` actually changed an input the agent tag hashes.
- The gate derives the wiring set from `scripts/ci_images.py` (`IMAGES["agent"]` + `IMAGES["test"]`), the same source the tag is hashed from, and finds the newest `main` landing that touched it with `git log`.
- A lane verdict is GREEN when the newest completed `main` publish run of that lane concluded `success` at a head that is the wiring landing or a descendant of it; RED when no such run exists, when the newest run measured a head older than the wiring landing, or when its conclusion is a failure; PENDING while the run is in flight.
- A test locks the workflow's `on.push.paths` filter to the derived wiring set, so the YAML filter and the tag inputs cannot drift (the drift class that hid this gap).

## Impact

A fresh `:latest` becomes evidence rather than an assumption. The landing record names the wiring commit and the publish run id, so a landing that left the agent image stale is caught at the landing, not at the next bot's preflight. No new trigger is added and no privileged publish is dispatched by this change — reading the lane is read-only.

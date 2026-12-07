# Proposal: agent-model-chain-primary-hop

## Why

`make check-agent-model-chain` (issue #6238) exits 1 only when NO declared hop answers the
Hermes-shaped request. That is the wrong referee for the lane that decides whether the agent
image can be published: the fleet boots on `model.default`, so a chain whose PRIMARY hop is dead
still "runs" — Hermes reaches a fallback after three attempts, the smoke's own retry budget burns,
and the publish lane dies later with a bare `hermes exited 2`.

Measured on `main` `7f6b5f0438e21b5801d97f3bef9ca7472aac5ad7` (run 47750766316, job
146402852668): the chain gate printed "4 finding(s), but 1 hop(s) answer as Hermes asks: the chain
runs, its dead members are not fatal" and went GREEN, and three steps later `make hermes-smoke`
failed with "custom didn't answer after 3 attempts ... HTTP 404: This model is no longer
available". The gate knew four hops were dead and called that acceptable.

Issue: #6380.

## What Changes

- The probe names the primary hop explicitly: the member declared at `model.default`.
- `make check-agent-model-chain` (no `--report`) exits 1 when the PRIMARY hop is not live, in
  addition to the existing "no hop answers" rule. A dead hop in the middle or at the end of the
  chain stays a printed finding, never fatal — the chain can still run on it.
- `make chain-probe-report` keeps exiting 0 whatever it finds: it is a census, not a gate.
- The fatal line names the id, where it is declared and the endpoint's reason, so the lane fails
  on the chain, named, before the 40-minute image build.

## Not covered

None — the request-shape defect that makes the primary hop answer only with a `user=` tag is
already owned by #6240.

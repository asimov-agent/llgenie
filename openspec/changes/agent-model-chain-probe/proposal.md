# Proposal: probe the model chain before the agent image is built

## Why

`make hermes-smoke` in the `publish-agent-image` lane is the only place the fleet's model chain is
exercised. When an id the chain pins stops existing at the endpoint, the smoke fails and the lane's whole
verdict is `FAIL: hermes exited 2` plus Hermes's own "every provider in the fallback chain kept failing
over" line. Measured on `main`: runs 47642462109, 47638397384, 47633632331 and 47631149543 all died that
way. Nothing in the lane says which hop is dead or why, and the lane spends a full image build to learn
it. `make check-agent-model` (issue #405 → #2929) referees the chain's *shape* — order, budgets, wiring —
entirely offline, so a chain whose ids are gone is green right up until the smoke.

`make check-agent-model-catalog` (issue #2930) does read the live catalog, but it is a step of the weekly
`registry-sync` RUN lane, so a chain that dies mid-week is invisible until the next cron.

## What changes

- `scripts/agent_model_chain_probe.py` measures, per declared member of `agents/hermes-base-config.yaml`:
  whether the live catalog lists it, whether its declared `context_window` equals the published
  `context_length`, and what a minimal chat request returns.
- `make chain-probe-report` prints the census and always exits 0; `make check-agent-model-chain` exits 1
  when **no** declared hop answers the request Hermes actually sends. The probe asks twice per id — once
  with Hermes's own tag set, then, only if that fails, with the `user=<identity>` tag the Portal
  requires — so a gone id and a rejected request shape are named as different defects (issue #6240). A
  dead hop beside a live one is printed as a finding but is not fatal: the chain still runs.
- `publish-agent-image.yml` runs the gate before `make publish-agent-image`, so a dead chain fails the
  lane on the chain, named, instead of after the build.
- `agents/hermes-base-config.yaml` gains `model.probe_user_tag`, the portal identity the probe asks as:
  the endpoint 400s "missing user tag" for a request with no identity, which would otherwise read as a
  dead chain.

## Out of scope

Choosing the replacement ids for a chain whose free models are gone is issue #6237; this change only makes
the failure legible and where it happens.

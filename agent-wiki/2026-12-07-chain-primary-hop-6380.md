# The chain gate refuses a dead primary hop, not just a dead chain (issue #6380)

## What was verified against the spec (`openspec/changes/agent-model-chain-primary-hop/`)

- **The primary hop is now a named concept.** `scripts/agent_model_chain_probe.py` gained
  `primary_member(members)`: the member whose sources include `model.default`, falling back to the
  first declared member when a config names no default. `render()` prints
  `the fleet boots on <id> (declared at <sources>)` on its census line, so the gate's subject is
  visible in every report.
- **The gate's exit rule moved from "no hop answers" to "the hop the fleet boots on answers".**
  `main()` returns 1 when the primary is not live; a dead hop in the middle or at the end of the
  chain is still printed as a finding and never changes the exit code. `--report`
  (`make chain-probe-report`) remains a census and always returns 0.
- **Measured, before the fix.** Run 47750766316, job 146402852668 (`publish-agent-image`, head
  `fa43755503822cabc21ff7697e2defe845071ee4`) passed `make check-agent-model-chain` with
  "4 finding(s), but 1 hop(s) answer as Hermes asks: the chain runs, its dead members are not
  fatal" and failed three steps later at `make hermes-smoke` with `hermes exited 2` — "custom
  didn't answer after 3 attempts ... HTTP 404: This model is no longer available".
- **Measured, after the fix.** On `origin/main` `32454ea2b479f95620832f6473d581481252764d` with a
  live key the gate now prints `[chain-probe] 1 hop(s) answer as Hermes asks, but the PRIMARY hop
  meituan/longcat-2.5:free does not: the fleet boots on it, so the gate refuses the chain
  (issue #6380)` and exits 1. PR #6361 is the lane that makes that hop live.
- **Tests** (`tests/test_agent_model_chain_probe.py`, 25 passing): a dead primary with a live
  fallback reddens the gate; a dead fallback beside a live primary does not; a primary that
  answers only once a `user=` tag is added (issue #6240) still reddens it; `--report` on a dead
  primary prints the finding and exits 0; `primary_member` picks `model.default` and falls back to
  the first declaration.

## Decisions

- The primary is determined by declaration (`model.default`), not by position in the fallback
  list, because Hermes resolves the chain from `model.default` first.
- The rule is not extended to budget drift: a wrong `context_window` on a live primary is a
  finding, not a fatality — the hop still answers.

## Status

Implemented on `fix/agent-model-chain-primary-hop`, OpenSpec change
`agent-model-chain-primary-hop` validated, probe battery green. Complements PR #6361 (the chain
collapse that makes the primary hop live), issue #6238 (the probe itself) and issue #6240 (the
request-shape defect).

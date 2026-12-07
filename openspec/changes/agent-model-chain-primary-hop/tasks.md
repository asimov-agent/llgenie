# Tasks: agent-model-chain-primary-hop (#6380)

- [x] `scripts/agent_model_chain_probe.py`: `primary_member()` names the member declared at
      `model.default` (first declaration as fallback); the gate exits 1 when that hop is not live;
      `--report` always exits 0; the docstring and exit-code table state the new rule.
- [x] `render()` prints the hop the fleet boots on and a verdict line that distinguishes a dead
      primary from a dead fallback.
- [x] `mk/gates.mk`: `check-agent-model-chain`'s description names the primary-hop rule (#6380).
- [x] Tests: the existing render assertion updated to the new verdict line, plus hermetic cases for
      a dead primary (gate red), a dead fallback beside a live primary (gate green), a
      shape-rejected primary (gate red), `--report` on a dead primary (exit 0), and primary-member
      selection (model.default, first-declaration fallback).
- [x] Pre-push proofs on this tree: the probe test battery, `make check-agent-model`,
      `make check-wiring`, `make lint`, `make openspec-validate`.

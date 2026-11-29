# Proposal: worker-cap-per-lane

## Why

The planner tick parked idle llgenie lanes on a worker cap of 5. That number is a stale sentence in `agents/llgenie-planner/skills/llgenie-bot-orchestration/SKILL.md` ("global worker cap (5 observed)") plus `hermes kanban dispatch --max 5`. The host dispatcher does not have a cap of 5. With `kanban.max_in_progress` unset it derives `clamp(MemTotal / 512 MiB, 2, 8)`, which on this 64 GiB host is 8. The owner requires each lane to be able to run at least 10 workers.

## What Changes

- The orchestration skill states `kanban.max_in_progress_per_profile: 10` and `kanban.max_in_progress: 130` (13 llgenie lanes × 10).
- Dispatch is `hermes kanban dispatch` with no `--max` flag. A `--max 5` call is what made five running cards look like a full board.
- `references/kanban-board-revival.md` uses the same numbers. A `memory_pressure=critical` tick is described as a memory deferral.
- The host `~/.hermes/config.yaml` sets those two keys so the explicit config wins over the derived ceiling of 8. The gateway reads dispatcher settings at process start, so the gateway is restarted after the write. This repository does not contain `config.yaml`.

## Impact

- Affected specs: `worker-cap-per-lane`
- Affected code: planner skill text and `tests/test_worker_cap_skill.py`
- Affected docs: `agent-wiki/`, `docs/changes.d/`

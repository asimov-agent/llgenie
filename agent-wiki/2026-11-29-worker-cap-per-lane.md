# Each llgenie lane may run 10 workers (#3391)

The planner skill told every tick "There is a global worker cap (5 observed)" and to run `hermes kanban dispatch --max 5`. The dispatcher has no key equal to 5. With `kanban.max_in_progress` unset it derives a ceiling of 8. Five running cards then looked like a full board, and the other lanes stayed parked.

The skill and `references/kanban-board-revival.md` now state the host values: `kanban.max_in_progress_per_profile: 10` and `kanban.max_in_progress: 130` (13 lanes × 10). Dispatch is `hermes kanban dispatch` with no `--max` flag. A `memory_pressure=critical` tick still spawns nothing; that is memory, not a cap of 5.

The live host sets those two keys in `~/.hermes/config.yaml`. The gateway reads them when the dispatcher starts, so a gateway restart applies them. Fleet sync from `origin/main` does not install this skill text until the pull request lands, and it must not be forced over a longer live skill.

# How the thirteen llgenie lanes work together (issue #3470)

`docs/BOT-FLEET.md` is the map of the host fleet. `docs/BOTS.md` stays the target
catalog. `README.md` links the new page.

The page names the thirteen profiles in `agents/manifest.json`, the five planner
cron ids (`cc5d2bd4083a`, `71c5192ebdba`, `db0a3e1a3d7c`, `857ee38c40ce`,
`79ab6036c411`), and the order a behind pull request actually moves: rebase onto
the just-fetched `origin/main`, review proof bound to that head, approve only a
concluded-green clean head as the other identity.

It records the 2026-11-30 comparison of live `jobs.json` prompts to `origin/main`
`99077b0f`. Approve and fleet-sync matched. The rebase and tick prompts were
longer on the host. The ci-monitor prompt was shorter on the host.
`make check-tick-prompt` and `make check-cron-drift` are the re-measurement.
`red_head_dispatch.py` is named as host-only, with issue #3430 and pull request
#3431 still the vehicle, and is not described as behaviour of this tree.

No soul was edited. No live prompt was copied onto the tree or shortened.

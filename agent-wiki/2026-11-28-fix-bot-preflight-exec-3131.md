# Fix-bot preflight can no longer die on a missing exec bit (#3131)

`scripts/agent_jev_preflight.sh` was committed `100644` while `mk/bots.mk:300` invoked it directly inside the agent image. Every repair leg therefore died with `scripts/agent_jev_preflight.sh: Permission denied` before Hermes ran; fix-bot run `46147458904` (job `140986548208`) still ended green with no durable diff.

The script is now committed `100755`. `fix-bot.yml` propagates the loop's real exit code (`set -euo pipefail`, captured `rc`, `exit "$rc"`) instead of letting the following `echo` swallow it, and a second step fails the job with an `::error::` when the scrubbed log contains the preflight's `Permission denied` line. A regression test asserts the executable bit, the direct invocation form, and the workflow's rc propagation.

Proof: old tree `2 failed`; patched tree `38 passed`; agent-image replay executes the preflight (`PREFLIGHT_RC=0`, `[jev-preflight] continuing without JEV`) with no `Permission denied`; extracted guard exits `2` on a synthetic bad log; loop shell propagates `126`. No gate weakened, no live run cancelled, no hand merge.

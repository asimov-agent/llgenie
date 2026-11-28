# Fix-bot preflight execution (#3131)

## Why

A direct invocation of a non-executable file in `mk/bots.mk:300` killed every fix-bot repair leg before the agent ran, while the workflow's exit-code handling still reported green with no changes.

## What changes

The preflight script is committed executable. The fix-bot loop propagates its real exit code and an independent guard fails the job when the preflight's `Permission denied` line is present in the redacted transcript.

## Capabilities

- Executable preflight in git.
- Non-success outcome for a genuine preflight failure, with no success or fixed marker.
- Regression coverage for the exec bit, invocation shape and rc propagation.

## Impact

Fix-bot repair legs reach the agent again, and a preflight failure can no longer be mistaken for a green no-op.

# Agent-image checkout skill resolution (#3132)

## Why

Lane profiles were created after the only registration step ran, so `-p <lane> -s <checkout skill>` could not resolve and every bot leg died with `unknown_skill`.

## What changes

The checkout skill tree is a hashed agent-image input, copied to `/repo/.hermes`. Registration runs after provisioning; a build step asserts the exact unfiltered `hermes -p <lane> skills list` shape for every skill the bot legs preload.

## Capabilities

- Hashed, copied checkout skills.
- Post-provision per-profile registration with read-back.
- Build-time failure when a bot `-s` skill is absent.

## Impact

Issue-bot, fix-bot and rebase-bot legs resolve their contracts instead of dying before any model call.

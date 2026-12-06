# The model chain is probed before the image is built (issue #6238)

`make check-agent-model` referees the chain's shape offline. `make chain-probe-report` and
`make check-agent-model-chain` (in `mk/gates.mk`, run by `publish-agent-image.yml` before the build)
ask the live endpoint: is every id the chain declares still in the Nous catalog, is its declared
`context_window` the one the catalog publishes, and does the request Hermes would send get an answer?

- Report always exits 0. The check exits 1 only when **no** declared hop answers the Hermes-shaped
  request; a dead hop beside a live one is a printed finding, not a red lane.
- The first request carries Hermes's own tags (`product=hermes-agent`,
  `client=hermes-client-v0.23.2`). The Portal 400s "missing user tag" for that set (issue #6240), so the
  probe retries with `user=<identity>` — from `model.probe_user_tag` in
  `agents/hermes-base-config.yaml`, or `PROBE_USER` / `LLGENIE_PROBE_USER_TAG`. An id that answers only
  with that tag is a shape finding, not a live hop: the smoke would still fail on it.
- Without a key or an identity the probe measures membership only and says reachability is inconclusive;
  it never calls a member it could not ask dead.
- A 429/5xx is a transport hiccup: printed as inconclusive, never counted as a dead chain.
- A hop that answers while the catalog omits it is drift, not death — the finding says so in those words.

When the check is red, the lane fails before the 40-minute build and names each dead id with the
endpoint's own reason, instead of `[hermes-smoke] FAIL: hermes exited 2` after the image is built.
Choosing replacement ids is a separate work item (#6237); making Hermes send the tag the Portal requires
is #6240.

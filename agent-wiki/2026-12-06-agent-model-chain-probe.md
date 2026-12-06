# 2026-12-06: the model chain is probed before the agent image is built (#6238, PR pending)

**Verified against the spec.** `openspec/changes/agent-model-chain-probe/` (proposal, spec with six
scenarios, tasks) validates: `NAME=agent-model-chain-probe make -s openspec-validate` rc 0.

**Decision.** `make check-agent-model` (issue #405 → #2929) referees the chain's shape offline, so a
chain built on ids the Nous catalog stopped publishing stays green until `make hermes-smoke` fails with
the bare line `[hermes-smoke] FAIL: hermes exited 2`. Four `publish-agent-image` runs on `main` failed
that way (47642462109, 47638397384, 47633632331, 47631149543). `scripts/agent_model_chain_probe.py` now
asks the endpoint directly, in the lane, before the build: catalog membership and published budget from
`GET /v1/models` (no auth, issue #2930), reachability from one minimal `POST /v1/chat/completions` per
id. `make chain-probe-report` prints and exits 0; `make check-agent-model-chain` exits 1 when no declared
hop answers the request Hermes sends.

**Measured on the real endpoint** (2026-12-06, 404 catalog models): the chain declares five ids —
`meituan/longcat-2.5:free`, `tencent/hy4-flash:free`, `stepfun/step-3.7-flash:free`,
`upstage/solar-mini4:free` and `deepseek/deepseek-v4-flash-0731`. Four are absent from the catalog; the
paid hop is listed but answers `insufficient_credits_for_paid_model`; the one id that still answers is
rejected with "missing user tag" until an identity tag is added. Under the gate's rule — the chain is
dead only when **no** hop answers the request Hermes sends — the verdict is "5 finding(s) and no hop that
answers the request Hermes sends: the chain is dead, not the image", rc 1, before any build starts.

**Pitfall found.** The Portal 400s "missing user tag" for a chat request carrying no identity — Hermes
0.23.2's own tag set (`agent/portal_tags.py:85 nous_portal_tags`) sends only `product=`, `client=` and
`conversation=` (issue #6240). Measured: any tag set carrying a `user=` identity answers 200, and the
fleet label `user=llgenie-fleet` is enough — no personal address is needed. So the probe asks twice — Hermes's tag set first, then the identity tag — and records an id that
answers only with the tag as a shape finding rather than a live hop. Without a key or identity it measures
membership only and says reachability is inconclusive, never calling a member it could not ask dead.

**Not done here.** Choosing the replacement ids is issue #6237; this change only makes the failure
legible and moves it earlier.

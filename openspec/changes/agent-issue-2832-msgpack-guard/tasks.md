# Tasks — agent-issue-2832-msgpack-guard (#2832)

- [x] Find the real trivy source at the current digest: pinned trivy reports msgpack 1.1.2 in `pip/_vendor/msgpack` of the bundled Python 3.14 toolchains (pip 26.2.2), not in a uv wheel or a repo pin.
- [x] Add the pip `>=26.3` upgrade with an inline vendored-msgpack >= 1.2.1 assertion for every bundled interpreter in `containers/agent/Dockerfile`.
- [x] Add the `MSGPACK_GUARD_ROOTS` ARG/ENV and secondary cache-artifact RUN guard to `containers/agent/Dockerfile` (GHSA-6v7p-g79w-8964).
- [x] Prove both shipped snippets execute correctly with `pytest tests/test_agent_image_refresh.py -q` (10 passed: 1.1.2 refused, 1.2.1/1.2.3/1.2.4 accepted).
- [x] Verify with the pinned trivy image that the published digest reports GHSA-6v7p-g79w-8964 + CVE-2026-114613 and a pip-patched copy of that same image reports neither.
- [x] Add the docs trio (agent-wiki note, `docs/changes.d/` fragment, generated `CHANGES.md` row) and run `make openspec-validate NAME=agent-issue-2832-msgpack-guard` plus the preflight gates.

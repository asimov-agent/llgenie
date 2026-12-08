# 2026-12-07 - the Obsidian pin is hermetic: the gate has no fetch path

Issue #6345, PR #6346.

CI run 47755648533 reddened `make test-unit` (unit step 1/74) on
`tests/test_network_marker.py::test_no_unmarked_remote_fetch_enters_the_gate`: the pin tests
called `obsidian_cli.main(["verify"])`, and `main` reaches `vendor` -> `fetch_core` ->
`urlopen(github.com)`, so a hermetic scope could reach the hub (issue #1067). The same run
failed `make check-fleet-docs-freshness`: the four fleet documents asserted `origin/main`'s
census (`make-targets=503`) while the branch tree derives 517.

Decision: `verify` dispatches to `verify_gate()`, which hashes against the manifest and never
fetches; the download lives only in `make obsidian-cli-vendor` (`vendor(fetch=True)`). Tests
call `verify_gate()` directly, so the pin stays hermetic without being marked `network`.
Every fleet document is stamped with the census of the head it describes.

Status: `pytest -q tests/test_network_marker.py::test_no_unmarked_remote_fetch_enters_the_gate
tests/test_obsidian_cli_pins.py` rc=0 (11 passed); `make -s check-fleet-docs-freshness` rc=0.

## Links

- [[2026-12-06-obsidian-cli-walk-6345]]
- [[2026-12-07-fleet-docs-freshness-6217]]

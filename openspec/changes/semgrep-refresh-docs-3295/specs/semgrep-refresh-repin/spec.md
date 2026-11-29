## ADDED Requirements

### Requirement: a changed pack is re-pinned with its docs record
The scheduled refresh workflow SHALL write and stage an `agent-wiki/<stem>.md` note and a `docs/changes.d/<stem>.md` row beside `containers/scanners/digests.json` and `containers/scanners/semgrep/rules/default.yml` whenever the captured pack changed. The stem SHALL be derived from the capture date in `digests.json`. `CHANGES.md` SHALL be re-rendered from the fragments. A refresh whose pack did not change SHALL NOT generate a note, a fragment or a re-pin PR.

#### Scenario: a changed pack produces a docs-complete re-pin
- **WHEN** `make semgrep-rules-refresh` changes the pack and `make semgrep-rules-refresh-docs` runs before commit
- **THEN** the re-pin branch contains the two pack files, a `agent-wiki/<captured>-semgrep-rules-refresh.md` note, its `docs/changes.d/<stem>.md` row, the rendered `CHANGES.md` and an updated refresh-attempt record, and `make check-docs` reports no `change->note` problem on that branch

#### Scenario: a no-op refresh stays silent
- **WHEN** the re-resolved pack has the same sha as the committed pack
- **THEN** no docs files are written, no attempt record is appended, and no re-pin PR is opened or edited

### Requirement: a discarded refresh attempt is named before the recency floor
`make check-security-scan` SHALL fail when a recorded refresh attempt has an `attempted_at` date later than the committed `semgrep.rules_captured_at` and is younger than `RULES_BASELINE_DAYS`, and its `rules_sha` is not the committed sha. The failure SHALL name the attempt's date, run id and sha, and the fact that its pack never landed. A tree with no attempt record, or whose latest attempt matches the committed capture, SHALL produce no such finding. The check SHALL use date and sha comparison, not a pinned list of runs or rule ids.

#### Scenario: a re-pin that never landed reds before the 30-day floor
- **WHEN** the committed pack is dated `2026-11-08`, an attempt dated `2026-11-15` (`run 43721534263`, sha `38d0935c...`) is recorded, and the clock reads `2026-11-29`
- **THEN** `scripts/security_scan.py::check()` exits 1 and prints the attempt date, run id and sha, naming the unlanded pack, while `RULES_BASELINE_DAYS` remains 30

#### Scenario: a landed attempt and an older discarded attempt are quiet
- **WHEN** the committed capture is `2026-11-29` and the record contains that attempt plus an older `2026-11-15` attempt with a different sha
- **THEN** the gate produces no unlanded-attempt finding, because no recorded attempt is newer than the committed capture

### Requirement: the existing gates and policy stay byte-identical
`data/security-policy.json`, `RULES_BASELINE_DAYS`, every allowlist, pinned scanner digests, inline `# nosemgrep` carves and the `check-docs` gate itself SHALL be unchanged. No `docs-exceptions.json` entry and no `continue-on-error:` on `check-docs` SHALL be added.

#### Scenario: a docs-only carve is rejected as a fix
- **WHEN** a candidate fix adds a note exemption for `containers/scanners/digests.json`
- **THEN** the change is out of scope for this issue and the gate's `change->note` rule remains in force

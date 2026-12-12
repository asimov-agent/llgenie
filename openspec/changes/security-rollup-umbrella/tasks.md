## Tasks

- [x] `scan_row()` builds the dated, capped row keyed on the scan's sha
- [x] `rollup()` routes through `scripts/issue_batch.py::file_batch` on the class marker
- [x] `data/issue-producer-baseline.json` drops `scripts/security_issues.py`
- [x] `tests/test_security_issues.py`: umbrella creation, append on a second scan, dedupe on the same sha, dry run writes nothing
- [x] `openspec-validate NAME=security-rollup-umbrella` passes in this worktree

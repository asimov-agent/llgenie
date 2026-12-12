# Change: the no-fix security rollup files one umbrella, not one issue per scan

## Why

`scripts/security_issues.py` keys its no-fix rollup on the scan sha: `ROLLUP_MARKER = "<!-- security-nofix-rollup: {sha} -->"`. Every scan that finds a no-fix advisory therefore misses its own dedupe search and files a fresh rollup. That is exactly the shape that filled the board with 27 phantom retirement issues (#6516-#6542, issue #2600), and the survey gate (`make check-issue-producer-survey`, issue #6549) lists this leg as per-scan debt.

Measured 2026-12-08 against `origin/main` `2bd3162c3637c67291b8bf2adf948ea4cd187c67`: the producer's only marker template is `<!-- security-nofix-rollup: {sha} -->`, and the rollup path created an issue whenever the search found nothing.

## What Changes

- The rollup is keyed on a CLASS marker, `<!-- security-nofix-rollup -->`; the per-scan sha marker survives as the key of the ROW the scan appends.
- The write goes through `scripts/issue_batch.py::file_batch`, the shared umbrella pattern, instead of the leg's own create/update branch.
- `data/issue-producer-baseline.json` no longer grandfathers `scripts/security_issues.py`: the survey gate now counts it as paid off (issue #6558).
- Labels are applied to the umbrella through the REST POST and read back, so the advisories stay visible (#724).

## Out of scope

- `scripts/architecture_bot.py` keeps its per-scan marker; that is issue #6559.

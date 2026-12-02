# Tasks

- [x] The open-board read pages through every page instead of one newest-first 200-row page
- [x] The closed scan-evidence read pages through every page
- [x] A marker key with more than one open issue keeps the lowest number and closes the extras with a comment naming it
- [x] `make security-issues` accepts `SHA=<head sha>` and the clearing comment names the run URL and the sha
- [x] `security-scan.yml` passes the head sha to `security-issues`
- [x] `make check-security-issues` fails when the board read is a single newest-first page again
- [x] The unit suite covers the paginated read, the duplicate collapse and the clearing comment
- [x] An `agent-wiki/` note and its `docs/changes.d/` row record the change
- [x] `make lint`, `make check-security-issues`, `make check-docs` and `make openspec-validate NAME=security-tracker-full-window` are green on this tree before the push

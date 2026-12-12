# Tasks

- [x] Split the architecture marker: a class marker for the umbrella, the unchanged stamp marker for each row
- [x] Route `publish()` through `issue_batch.file_batch` instead of `gh issue create`
- [x] Add `allow_closed` to `issue_batch._umbrella`/`umbrella_number` and pass `allow_closed=False` in the architecture leg
- [x] Re-render the umbrella prose for the current scan and re-attach the accumulated rows before ticking
- [x] Extend the `gh` stub with `issue list --search` body search and `api` create/read/PATCH persistence
- [x] Prove: `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_architecture_bot.py tests/test_issue_batch.py tests/test_issue_producer_survey.py -q` (33 passed)
- [x] Empty `data/issue-producer-baseline.json` and run `make check-issue-producer-survey` (rc=0)
- [x] `make openspec-validate NAME=architecture-workitem-survey` passes
- [x] Re-render the derived artifacts and run the FAST gates on this lane's head

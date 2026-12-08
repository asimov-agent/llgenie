## Tasks

- [x] Add a loose `BASE` line detector in `scripts/check_pr_hygiene.py` that matches any line starting `BASE:`
- [x] In `agents_line_findings`, report a malformed `BASE:` line with the offending text instead of "no BASE line"
- [x] Add tests in `tests/test_pr_hygiene_agents_line.py` for the duplicated-annotation and missing-line shapes
- [x] Run `~/llama-gguf-tools/.venv/bin/python3 -m pytest tests/test_pr_hygiene_agents_line.py -q` and record the rc + head sha
- [x] Run `make -s check-pr-agents-line` and `make -s check-docs` and `make -s check-wiki-schema` on this tree, record rc
- [x] Add the dated agent-wiki record naming the issue and the PR

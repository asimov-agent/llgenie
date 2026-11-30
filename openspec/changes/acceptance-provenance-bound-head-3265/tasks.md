# Tasks — bound proof heads, not prose shas (#3265)

- [x] Add `PROVEN_HEAD_REF` + `_bound_proof_heads` to `scripts/check_pr_acceptance.py` so only structured head tokens bind a proof.
- [x] Apply the extractor in both stale-head paths (green-run and command+`rc`+`sha`), leaving #2288 live-conclusion checks intact.
- [x] Negative-control tests: prose live sha reds a stale command proof and a green run at another head; bound `live_head=`/`at head`/`rc=<n> <sha>` stay green. Proved old tree 2 failed / 1 passed, fixed tree 110 passed.
- [x] Add `agent-wiki/<stem>.md` + one-row `docs/changes.d/<stem>.md` + regenerated `CHANGES.md` row (#1123), using `$HOME`, never a literal home path (#2145).
- [x] One atomic commit on a branch from freshly fetched `origin/main`; ready-for-review PR closing #3265; no merge, no push to main, no rebase of another lane's branch.

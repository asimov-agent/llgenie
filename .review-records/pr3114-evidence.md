# PR #3114 / issue #3108 — reviewer evidence at head 9608181783afa19dcda2896cba3a9745fc4db6d6

- Review `6093637502` COMMENTED at exact head (pre/post head re-read unchanged). Author Asimov Agent <support@docondee.com> (allowlisted #840). Diff touches only scripts/check_pr_acceptance.py + tests + docs/notes/OpenSpec — no mk/, .github/, or other scripts/ change (no gate weakening).

## AC verdicts (command + rc + head)
- AC1 PASS — both stale-head paths use `_proven_head_current` with `_is_ancestor_sha` (git merge-base --is-ancestor ^commit). Real-history probe: exact/ancestor True; descendant/unrelated/missing/noncommit False (PROBE_OK).
- AC2 PASS — pytest test_check_pr_acceptance.py 83 passed rc=0; +acceptance_writeback.py +test_pr_body_acceptance_gate.py 112 passed rc=0; check-docs/skills-validate/openspec-validate/openspec-tasks-check rc=0; 5 hygiene rc=0; simulated ticked gate rc=0. Scope check-run 140753954622 completed success at head (run 46071800298). Note implementer's "114 passed" was 112 with the three suites actually present; the earlier scope run 46071800298 first attempt was red on unticked boxes (6 blocking) + 1 benign non-red gate-circular — verdict + write-back + mirror cleared the 6.
- AC3 PASS — #3105 head c8f8e27469c4a3bf682e54618a67380e9b15512c; old proven head 4577eb99 is its ancestor (merge-base rc=0); new checker vs real #3096 body at that head rc=0 "OK"; grype pin still 0.122.1-r0 (no re-pin); no gate weakening.
- AC4 PASS — tests test_ancestor_proven_head_is_clean_after_a_push + test_unrelated_proven_head_still_reds (+ unresolvable + red-run variants) present and green in 83/112 runs.

## Write-back
- `acceptance_writeback.py writeback --issue 3108 --proven 1,2,3,4 --verdict-ref 'reviewer asimov-agent review 6093637502 command pytest tests/test_check_pr_acceptance.py check-docs skills-validate openspec-validate rc=0 head 9608181783afa19dcda2896cba3a9745fc4db6d6'` → PATCHED rc=0.
- On-wire issue #3108: 4 ticks / 0 open, ref 6093637502 x4, head pin x4; gate rc=0.
- PR #3114 body mirror: 4 ticks / 0 open, ref x4; gate rc=0.
- No merge, no arm, no hand-approve, no self-tick.

# Negated close keywords are real closes; reconcile auto-closed issues (#3315)

GitHub's close-on-merge parser ignores negation and parses comma lists after a close keyword. PR
#3312's body said `It does not close #3295, #3268 or #3175; those stay OPEN with the implement queue
owning their fixes.` and its merge commit `a708c909c6fb4546dd028b6fc319fcb6a1a71d6e` auto-closed
#3295 and #3268, leaving #3175 OPEN; no closing comment existed.

The guard now mirrors that parse instead of stripping negated clauses:

- `scripts/check_pr_closing.py` treats `close|closes|closed|fix|fixes|resolve|resolves #N` as a close
  even under an explicit negation, includes the comma-list tail (`close #3295, #3268` closes both),
  and reports `negated-close/#N` as a PR-time RED finding naming the safe wording
  `issue #N stays open`. The `or #3175` tail is not a close, matching GitHub.
- `scripts/check_pr_acceptance.py` derives its linked-issue set from the same shared parse, so a
  negated close still holds an umbrella's unticked criteria.
- `scripts/negated_close_reconcile.py`, wired into `make security-issues-reconcile`, finds CLOSED
  security issues whose close came from a merged PR with a negated close keyword naming them and
  reopens them with a comment naming the PR, merge SHA and close time. A later merged PR that
  affirmatively closes the issue or an independent scan clear proves the closure and leaves the
  issue closed. Scan-evidence acceptance issues stay owned by the #1693 class.

No gate was weakened by an allowlist, severity widening, `require_fix:false` or an inline carve.
#3295/#3268 and PRs #3306/#3277 were not edited by this lane; the reconcile behaviour is proven by
tests using the exact #3312 sentence.

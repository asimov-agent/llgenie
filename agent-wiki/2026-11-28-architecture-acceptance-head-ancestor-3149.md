# 2026-11-28 — the acceptance-head cell states the #3108 equal-or-ancestor rule (#3149)

Measured at `origin/main 0e62f7c4c3537b0a30f0d4d3f19bcf642bf1dade`: the
`check_pr_acceptance.py` cell of the Structural gates table in
`docs/ARCHITECTURE.md` still taught the pre-#3108 exact-head rule — "a
red/unreadable/wrong-head cited run is never ticked". That clause was written
for #2288's acceptance-evidence-honesty change and last edited for the #3099
draft-stub clause (`412b84f02`). #3108 (`548431968`, merged
2026-11-27T22:26:21Z) changed the gate: `_proven_head_current` now accepts a
`(proven: …)` head equal to the measured head **or an ancestor** of it via
`_is_ancestor_sha` (`git merge-base --is-ancestor`), refusing only an
unrelated head, a descendant, a missing/unresolvable object or a non-commit
token. The governing prose was never updated, so a legitimately rebased proof
was described as "wrong-head" and un-tickable.

The change is one cell: it now names #3108 beside #2288 and #3075 and states
the equal-or-ancestor rule, while keeping the red-run, unreadable-run and
draft-stub (`PLACEHOLDER`/`HEADSHA`/`MAINSHA`, #3075/#3078) refusals verbatim.
No gate, test, script or workflow changed — #3108's behaviour ships as-is.

Proof: at baseline `0e62f7c4` the issue's substring probe prints
`mentions_3108=False mentions_ancestor=False` and finds the stale clause; at
the fix head the same probe over the same cell prints
`mentions_3108=True mentions_ancestor=True`, no stale "wrong-head" claim, and
the red/unreadable/draft-stub refusals intact. The probe, run from a clone
whose `origin/main` is the measured head, is:

```bash
cd "$HOME/repository/git/llgenie"
python3 - <<'PY'
import subprocess
show = lambda p: subprocess.check_output(["git","show",f"origin/main:{p}"],text=True)
doc = show("docs/ARCHITECTURE.md")
cell = doc[doc.find("`check_pr_acceptance.py` (the issue-side gate"):][:2200]
print("mentions_3108:", "3108" in cell)
print("mentions_ancestor:", "ancestor" in cell.lower())
PY
```

`make -s check-docs` rc=0 at the fix head with this note, its `docs/changes.d/`
fragment and the rendered `CHANGES.md` row.

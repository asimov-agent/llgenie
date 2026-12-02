"""The stale-ref sweep lists only refs that provably can never land (issue #4993).

Two guards decide an offender: the tip must be off main's chain, and no open pull request
may head the ref. Both are tested against a ref set shaped like the real origin.
"""
from scripts.stale_ref_scan import find_stale_refs, pr_number_from_ref

MAIN = "main-tip"
REAL_TIPS = {MAIN}  # only these shas are ancestors of the main tip


def _ancestor(sha: str) -> bool:
    return sha in REAL_TIPS


def test_tips_off_mains_chain_are_listed():
    refs = [
        ("refs/heads/probe/839-containers", "dead1111"),
        ("refs/heads/sweep-3495", "dead2222"),
        ("refs/heads/tmp-3364", "dead3333"),
        ("refs/heads/agents/2173-impl-fold-4aaac2c1", "dead4444"),
        ("refs/heads/fix/2182-tick-arms", "dead5555"),
    ]
    got = find_stale_refs(refs, MAIN, set(), _ancestor)
    assert [o["ref"] for o in got] == [r[len("refs/heads/"):] for r, _ in refs]
    assert got[0]["sha"] == "dead1111"
    assert got[1]["pr"] == 3495
    assert got[4]["pr"] == 2182
    assert got[0]["pr"] == 839


def test_a_tip_still_on_mains_chain_is_never_an_offender():
    refs = [("refs/heads/chore/engine-bump-strata", MAIN),
            ("refs/heads/sweep-3495", "dead6666")]
    got = find_stale_refs(refs, MAIN, set(), _ancestor)
    assert [o["ref"] for o in got] == ["sweep-3495"]


def test_an_open_pr_head_is_protected_even_when_behind_main():
    refs = [("refs/heads/feat/registry-tag-prune", "dead7777"),
            ("refs/heads/main", "dead8888"),
            ("refs/heads/tmp-4995", "dead9999")]
    got = find_stale_refs(refs, MAIN, {"feat/registry-tag-prune", "main"}, _ancestor)
    assert [o["ref"] for o in got] == ["tmp-4995"]
    assert pr_number_from_ref("refs/heads/main") is None

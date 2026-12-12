# mk/gates.mk — the host / gate / coverage / lint domain of the top Makefile (issue #800 → #2457).
#
# Moved BYTE-IDENTICAL from the top Makefile (issue #800 decomposition): `include mk/gates.mk` in the
# top Makefile brings them back. No recipe changed; only the file that declares each target moved.


bash-check:
	@python3 scripts/check_bash.py "$(SHELL)" $(if $(CHECK_BASH_FORCE),--force,)

# Push-time refusal for dead PR vehicles (issue #3146). The hook is the boundary:
# a raw `git push` cannot bypass the live PR-state read once it is installed.
check-push-target: ## Refuse BRANCH=<name> when its live PR is merged/closed, before any push (issue #3146)
	@test -n "$(BRANCH)" || { echo "Usage: make check-push-target BRANCH=<branch> [REPO=<owner/name>]"; exit 1; }
	python3 scripts/push_target_guard.py --branch "$(BRANCH)" --repo "$(if $(REPO),$(REPO),asimov-agent/llgenie)"

install-push-guard: ## Set core.hooksPath to the repo's pre-push guard in this worktree (issue #3146)
	git config core.hooksPath "$(CURDIR)/.githooks"
	git config --get core.hooksPath

# Put ~/bin on PATH for every recipe so `llama-server` (symlinked there by
# `make install`) resolves even in non-interactive make subprocesses — not just
# in an interactive zsh that sourced ~/.zshrc.

check-agent-model: ## CI: fail when the model chain in agents/hermes-base-config.yaml drifts from what scripts/agent_model_pin.py referees — order, budgets, wiring, seams, or a `-m` bot call is back (issue #405 → #2929)
	$(PY) scripts/agent_model_pin.py check


model-pin-report: ## Print the model chain, its ONE home, the Hermes pin, and every finding (issue #405 → #2929)
	$(PY) scripts/agent_model_pin.py report

chain-probe-report: ## Print every id the fleet's chain declares, whether the Nous catalog still lists it, and what the endpoint answered for it (RUN lane: publish-agent-image, before the build — issue #6238)
	$(PY) scripts/agent_model_chain_probe.py --report $(if $(PROBE_USER),--user-tag "$(PROBE_USER)",)
check-agent-model-chain: ## CI (publish-agent-image, pre-build): fail RED when the hop the fleet boots on (`model.default`) is absent from the live catalog or refused by the endpoint — the primary hop is named before the image is built instead of surfacing as `hermes exited 2` in the smoke (issues #6238, #6380)
	$(PY) scripts/agent_model_chain_probe.py $(if $(PROBE_USER),--user-tag "$(PROBE_USER)",)
portal-tags-report: ## Print the identity tag set every chain hop sends and the live reply when a key is present (issue #6240)
	$(PY) scripts/portal_request_shape.py report
check-portal-tags: ## CI: fail when the chain declares no `user=` identity or the Portal rejects the request shape (issue #6240)
	$(PY) scripts/portal_request_shape.py check

# ---- every bot leg loads its contract from a project skill (issue #577) --------------
# A leg's inline prompt used to be its whole rulebook (1005-1629 characters, the same
# UNATTENDED paragraph seven times). The contract is a Hermes project skill now -
# .hermes/skills/<name>/SKILL.md, the layout Hermes discovers from a trusted checkout - and
# the leg preloads it with `hermes -s <name>`. The gate fails a leg that preloads nothing,
# names a skill that does not exist, carries a name that disagrees with its directory, grows
# past the pointer budget, or inlines the unattended contract again.

check-import-roots: ## CI: fail when a test file carries its own `sys.path` entry or imports a `scripts/` module bare — a ratchet against the recorded counts (issue #796)
	python3 scripts/check_import_roots.py ratchet

check-package-layers: ## CI: fail on an import cycle in scripts/, a cross-group import the layering data does not state, a stated edge the tree no longer has, or a module no group places (scripts/package-layers.json, issue #795)
	python3 scripts/check_package_layers.py check


check-agent-profiles-ratchet: ## CI: refuse committed-tree findings past the recorded baseline (tests/fixtures/agent-profiles-baseline.json) — live-alone drift is excluded so a clean lane greens on a drifted host, but the fleet tree cannot rot silently (issue #1090)
	python3 scripts/check_agent_profiles.py --ratchet


check-agent-skills: ## CI: fail when a bot leg does not preload its project skill, names a missing one, or carries a rulebook inline instead of a pointer (issue #577)
	python3 scripts/check_agent_skills.py check


agent-skills-report: ## Print every agent leg with its prompt size and preloaded skills, and every skill with its frontmatter (issue #577)
	python3 scripts/check_agent_skills.py report


check-skill-code-parity: ## CI: fail when a skill reference (<profile>/skills/**/*.md) cites a test id (`tests/x.py::test_y`) whose test is not in the hermetic suite, or names a repository-owned code symbol that does not resolve — the documented mechanism must match the code (issue #1924, Layer B)
	python3 scripts/check_skill_code_parity.py check


check-agent-profiles: ## CI: fail when a listed host-agent profile has no SOUL.md, a skill's frontmatter name disagrees with its directory, a skill names a missing reference, exceeds the 100,000-character skill-writer limit, or carries a secret value, a SOUL.md dropped a standing rule — searched in the file's own voice, so a QUOTED rule satisfies nothing — or a file, or a whole skill directory, exists only in the live profile with no counterpart in the tree (issue #791, #922, #1069, #1086, #2084)
	python3 scripts/check_agent_profiles.py check


agent-profiles-report: ## Print every host-agent profile with its SOUL.md size, its skills and its standing rules, then every finding (issue #791)
	python3 scripts/check_agent_profiles.py report


# ---- a leg refuses to start on a missing key (issue #363) --------------------
# A leg that forwards a key its job never set spends the runner first: it pulls the image,
# starts a container, and fails inside Hermes — a 120-180 minute-timeout job lost to a
# plumbing mistake, and a log that reads like a model problem. The guard runs BEFORE
# `ci_images.py ensure agent`, prints the NAME only, and exits 2 (never a skip). The key list
# per leg is the one that leg actually forwards; the suite derives the roster from this file,
# so a new leg without a guard fails the test.

check-dispatch-forms: ## CI: fail when a dispatchable workflow does not state the work it will do: name, documented dispatch inputs, header block, and the docs/BOTS.md table
	python3 scripts/check_dispatch_forms.py check

dispatch-forms-report: ## Print the dispatch table in docs/BOTS.md (generated from the workflow files; paste it between the dispatch-forms markers)
	python3 scripts/check_dispatch_forms.py report

check-wiring: ## CI: fail when a test/script is wired to no make target or only to one CI never runs, when a recorded host-only exception is stale, when a workflow calls a make target that does not exist, or when a `.PHONY` entry names no target or a target that runs nothing (issue #883)
	python3 scripts/check_wiring.py check

wiring-report: ## Show how every test/script is wired (which make target, and whether CI runs it) and the recorded host-only exceptions
	python3 scripts/check_wiring.py report

check-docs: ## CI: fail when a user-facing (## help) make target is undocumented, a recorded exception is stale, an agent-wiki/ note references no issue or has no index row in docs/changes.d/, or README.md carries change history (issues #257, #678, #934)
	python3 scripts/changes_index.py check
	python3 scripts/check_docs.py check
	python3 scripts/check_architecture_census.py check
	$(MAKE) --no-print-directory check-fleet-roster

check-fleet-roster: ## CI: fail when a profile in agents/manifest.json is absent from docs/ARCHITECTURE.md's `## Host lane fleet` roster (SUBSET check, no live profiles in CI — issue #3106)
	python3 scripts/check_fleet_roster.py check

.PHONY: check-fleet-roster

wiki-schema-report: ## Show the agent-wiki page census: pages by type, findings per rule, grandfathered debt (issue #6193)
	python3 scripts/wiki_schema.py report

check-wiki-schema: ## CI: fail when an agent-wiki page breaks agent-wiki/SCHEMA.md — no title, no issue reference, a thin entity page, an archive page without `status: superseded`, or a record with no index fragment; the corpus that predates the contract is grandfathered in data/wiki-schema-baseline.json, so the debt can only shrink (issue #6193)
	python3 scripts/wiki_schema.py check

wiki-schema-baseline: ## Re-record the grandfathered agent-wiki debt from the current census (issue #6193)
	python3 scripts/wiki_schema.py baseline

wiki-maintain: ## Run the wiki maintenance stages in order — schema, index coherence, link density, duplicate stems, archive, staleness — one verdict line each, failing closed when a gated stage is red (issue #6193, the owner's Makefile-contract rule)
	python3 scripts/wiki_schema.py maintain

.PHONY: wiki-schema-report
.PHONY: check-wiki-schema
.PHONY: wiki-schema-baseline
.PHONY: wiki-maintain
fleet-sop-report: ## CI: print the fleet SOP census — sections, lane rows, cited make targets and findings — without failing, so a report never blocks a merge (issue #6212)
	python3 scripts/fleet_sop.py report

check-fleet-sop: ## CI: fail when docs/FLEET-SOP.md is missing a section in pipeline order, a manifest lane has no row, the SOP cites a make target the Makefile does not define, a doc link resolves to no file, or docs/ARCHITECTURE.md and README.md stop linking it (issue #6212)
	python3 scripts/fleet_sop.py check

.PHONY: fleet-sop-report check-fleet-sop

agents-budget-report: ## CI: print the instruction-corpus census — AGENTS.md bytes, every SOUL.md line count, every SKILL.md char count, and which files sit over their ceiling with a grandfathered baseline (issue #6205)
	python3 scripts/agents_budget.py report

check-agents-budget: ## CI: fail when an instruction file crosses its budget for the first time, or grows past the grandfathered row in data/agents-budget-baseline.json — the ratchet allows shrinkage only (issue #6205)
	python3 scripts/agents_budget.py check

agents-budget-baseline: ## after a lane shrinks an instruction file, re-record the debt so the ratchet's floor moves down with it (issue #6205)
	python3 scripts/agents_budget.py record

.PHONY: agents-budget-report check-agents-budget agents-budget-baseline

fleet-map-report: ## CI: print the fleet ownership map derived from the tree — per lane its make entry points, the gates it owns, the scripts it produces, the CI legs naming it and the lanes it hands work to — without failing (issue #6213)
	python3 scripts/fleet_map.py report

check-fleet-map: ## CI: fail when a manifest lane owns no make target the Makefile defines, when a fleet document cites a `make` target `make -qp` does not define, or when a workflow dispatches a profile absent from agents/manifest.json (issue #6213)
	python3 scripts/fleet_map.py check

fleet-map-table: ## regenerate the SOP lane table's Entry point column from the derived fleet map, the repair step when make check-fleet-map names entry-point-drift (issue #6213)
	python3 scripts/fleet_map.py sync-table

.PHONY: fleet-map-report check-fleet-map fleet-map-table

strata-stamp-report: ## Show what each strata variant does with its engine build stamp: the install steps, whether it writes engine/BUILD.json and checks it, and the binary the cell advertises (issue #6230)
	python3 scripts/strata_build_stamp.py report

check-strata-build-stamp: ## CI: fail when a strata variant compiles the engine without writing engine/BUILD.json, without verifying it in the same cell, verifies before the compile that writes it, stamps a path other than the advertised binary's directory, or has a Dockerfile that never runs the install steps (issue #6230)
	python3 scripts/strata_build_stamp.py check

.PHONY: strata-stamp-report check-strata-build-stamp
fleet-docs-freshness-report: ## CI: print the fleet-document census — each of the four fleet docs' `Measured <date> against <sha>` line and its asserted counts, re-derived from the manifest, the workflows, the docs tree and the entity pages — without failing (issue #6217)
	python3 scripts/fleet_docs_freshness.py report

check-fleet-docs-freshness: ## CI: fail when a fleet document carries no measurement line, or when a count it asserts no longer matches the tree (issue #6217)
	python3 scripts/fleet_docs_freshness.py check

.PHONY: fleet-docs-freshness-report check-fleet-docs-freshness

lane-scope-report: ## print the files a branch adds against its base and name the ones outside its scope (agent scratch: `.review-records/`, `cache/`, a root-level `.py`) without failing (issue #6563)
	python3 scripts/check_lane_scope.py report

check-lane-scope: ## fail when a branch commits agent scratch — a `.review-records/` or `cache/` file, or a script at the repository root (issue #6563)
	python3 scripts/check_lane_scope.py check

.PHONY: lane-scope-report check-lane-scope


check-empty-files: ## CI: fail when a tracked or diff-added path is a zero-byte non-sentinel file (issue #1509) — a `.wt-probe.txt`-class empty diagnostic must never ride a squash to main again; `.gitkeep`-style sentinels are the only allowed empty case. Uses the added-paths gate against `origin/main` when the base resolves (the PR and main-push case — scope.yml fetches it), else the present-empties scan (a bare local checkout)
	@if git rev-parse --verify --quiet origin/main >/dev/null 2>&1; then \
	    python3 scripts/check_empty_files.py check --base origin/main; \
	else \
	    python3 scripts/check_empty_files.py check --all; \
	fi

census-render: ## Host-side: rewrite every census number in docs/ARCHITECTURE.md from the tree at the pointer sha the document already names, so the prose and the gate are computed by the same code (issue #6554)
	python3 scripts/check_architecture_census.py render

.PHONY: census-render

check-architecture-census: ## CI: fail when the docs/ARCHITECTURE.md census disagrees with the tree at the `measured at <sha>` commit it names (which must be an ancestor of HEAD and reachable from origin/main, so a squash cannot orphan it), naming both values and the sha measured (issues #896, #1053, #5934)
	python3 scripts/check_architecture_census.py check

check-file-hygiene: ## CI: fail when a committed file matches a runtime-artifact shape — any `*.log`, or a dot-prefixed `.<word><digits>.<ext>` scratch name (e.g. `.pr874.md`) — unless a dated exception records why (issue #2484); lists findings as paths only
	python3 scripts/check_file_hygiene.py check
file-hygiene-report: ## Show every committed `*.log` / dot-scratch artifact and every stale exception the hygiene gate reads, plus the dated exception fixture that records the intentional ones (issue #2484)
	python3 scripts/check_file_hygiene.py report

.PHONY: check-file-hygiene
.PHONY: file-hygiene-report

check-conflict-markers: ## CI: fail when a tracked file carries a git conflict marker (`<<<<<<<`, `=======`, `>>>>>>>` at column 0 with a chevron in the file), the shape a half-resolved squash leaves in a Makefile or a workflow; a dated exception in tests/fixtures/conflict-marker-exceptions.json is the only exemption (issue #5040)
	python3 scripts/check_conflict_markers.py check
conflict-markers-report: ## Show every tracked file that carries a conflict marker and every stale allowlist exception (issue #5040)
	python3 scripts/check_conflict_markers.py report
check-pr-conflict-markers: ## CI: refuse a PR whose OWN diff adds a column-0 git conflict marker, read from the PR's base..head patch before the squash can land it (issue #5042); `check-conflict-markers` stays the after-the-fact backstop
	python3 scripts/check_conflict_markers.py diff-check --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(if $(PR_BASE),$(PR_BASE),origin/main)"

.PHONY: check-conflict-markers
.PHONY: conflict-markers-report
.PHONY: check-pr-conflict-markers

docs-report: ## Show every user-facing make target as documented / missing / a recorded exception, and each agent-wiki/ note's issue references + its docs/changes.d/ index row
	python3 scripts/check_docs.py report

changes-index: ## Render CHANGES.md from the one-row-per-change files in docs/changes.d/ (never edit CHANGES.md by hand; one row per file is what keeps two open PRs from conflicting — issue #934)
	python3 scripts/changes_index.py write

changes-index-report: ## Show the docs/changes.d/ fragment census and how many rows CHANGES.md is behind them
	python3 scripts/changes_index.py report

bots-targets-report: ## Print the generated docs/BOTS.md target table (each named target paired with its Makefile ## help line — issue #681)
	python3 scripts/check_docs.py bots-table

bots-targets-index: ## Render the docs/BOTS.md target table between the bots-targets markers; check-docs reddens a stale one (the stale verdict itself ships inside check-docs, which CI already runs — issue #681)
	python3 scripts/check_docs.py bots-table-write

.PHONY: bots-targets-report
.PHONY: bots-targets-index

wiki-index-build: ## Render agent-wiki/index.md, the topical entry point of the corpus, and append this render to agent-wiki/log.md (issue #6194)
	python3 scripts/wiki_index.py build

wiki-index-report: ## Print the agent-wiki/index.md topic census and its coverage defects; a report prints and never blocks a merge (issue #6194)
	python3 scripts/wiki_index.py report

wiki-log-append: ## Append one dated line to agent-wiki/log.md — the only sanctioned way a maintenance action reaches the log (EVENT=<text>, issue #6194)
	python3 scripts/wiki_index.py append --event "$(EVENT)"

check-wiki-index: ## Fail RED when agent-wiki/index.md is missing, stale against the pages on disk, links a page that is gone, or when agent-wiki/log.md carries no dated entry (issue #6194)
	python3 scripts/wiki_index.py check

.PHONY: wiki-index-build
.PHONY: wiki-index-report
.PHONY: wiki-log-append
.PHONY: check-wiki-index

check-gate-tiers: ## Fail RED when a gate in the ci-unit roster is classified neither PR-local nor ambient, when an ambient entry is stale or scope-less, or when the tier wiring in the unit lane is gone (issue #6575)
	python3 scripts/gate_tiers.py check

gate-tiers-report: ## Print the gate census: how many gates are PR-local, which are ambient, and each ambient gate's derived denominator (issue #6575; the report never fails)
	python3 scripts/gate_tiers.py report

main-freshness: ## Run only the ambient gates — the repo-wide denominators that move when a lane lands on main (issue #6575)
	python3 scripts/gate_tiers.py run

reseat-proofs: ## Re-measure every (proven: ... rc=<n> <sha>) in a PR body and its linked issues at the live head, rewrite the measured values, and fail RED when an rc changed (issue #6575; PR=<n>, --dry-run to preview)
	python3 scripts/reseat_proofs.py run --pr "$(PR)" $(if $(DRY),--dry-run,)

.PHONY: check-gate-tiers
.PHONY: gate-tiers-report
.PHONY: main-freshness
.PHONY: reseat-proofs

changes-resolve: ## Repair a CHANGES.md merge conflict: take BASE's file (default origin/main) and re-render from the merged fragments, then stage it (issue #1103; BASE=<ref>)
	python3 scripts/changes_index.py resolve --base "$(if $(BASE),$(BASE),origin/main)"

wiki-entity-report: ## Show the fleet entity census: every lane in agents/manifest.json, the entity page it has, and every defect in the entity layer (issue #6215; the report never fails)
	python3 scripts/wiki_entities.py report

wiki-entity-build: ## Render agent-wiki/entities/<lane>.md for every lane in agents/manifest.json from the tree (issue #6215)
	python3 scripts/wiki_entities.py build

check-wiki-entities: ## CI: fail when a manifest lane has no entity page, a committed page does not match the render, a page carries fewer than two wikilinks or two sources, a wikilink or source points at something that does not exist, or an entity names no lane (issue #6215)
	python3 scripts/wiki_entities.py check

check-fleet-entity-pages: ## CI: fail when docs/ARCHITECTURE.md's fleet roster names a lane without pointing at its agent-wiki/entities/ page (issue #6215)
	python3 scripts/wiki_entities.py roster-check

.PHONY: wiki-entity-report
.PHONY: wiki-entity-build
.PHONY: check-wiki-entities
.PHONY: check-fleet-entity-pages

check-pr-hygiene: ## CI: fail when a producer's commit message or PR body is empty, a placeholder, a subject with no body, or when AGENTS.md lost the mandate (issue #313); also fail when a CHANGES.md row has no docs/changes.d/<stem>.md fragment or a note appears twice (issue #1063)
	python3 scripts/check_pr_hygiene.py check
	python3 scripts/check_pr_hygiene.py changes-index

check-pr-agents-line: ## CI: fail when a bot PR's body omits or mis-cites the `AGENTS:` line (and its `BASE:` companion) whose rulebook is not reachable from both head and base (issues #792, #845) — the #792 AGENTS-preflight; the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589), never from a hermetic chain
	python3 scripts/check_pr_hygiene.py agents-line --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(PR_BASE)" --body-file "$(PR_BODY)"

check-pr-sync-line: ## CI: fail when a profile-editing bot PR (a diff under agents/<profile>/) does not report its live re-sync in a `SYNC:` line — the owner's profile-propagation rule (issue #1724); the guard jobs call it with the LIVE PR body, never from a hermetic chain
	python3 scripts/check_pr_hygiene.py sync-line --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(PR_BASE)" --body-file "$(PR_BODY)"

.PHONY: check-pr-commit-checkboxes
check-pr-commit-checkboxes: ## CI: fail when a bot range's commit text carries an unticked `- [ ]` under an acceptance heading, or the PR body's declared acceptance items have no ticked `- [x]` mirror in the commits (issue #2519) — the guard job calls it with the LIVE PR body (same fetch as check-pr-agents-line), never from a hermetic chain; the auto-merge lane re-runs the same findings against the live commits before `gh pr merge`
	python3 scripts/check_pr_hygiene.py commit-checkboxes --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(if $(PR_BASE),$(PR_BASE),origin/main)" --body-file "$(PR_BODY)"

.PHONY: check-pr-wiki-line
check-pr-wiki-line: ## CI: fail when a bot PR body carries no `Wiki:` line naming the agent-wiki pages the lane read (issue #6378) — the guard job calls it with the LIVE PR body, the same fetch as check-pr-agents-line
	python3 scripts/check_pr_hygiene.py wiki-line --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(if $(PR_BASE),$(PR_BASE),origin/main)" --body-file "$(PR_BODY)"

check-pr-openspec-change: ## CI: fail when an implementing bot PR's final diff adds no `openspec/changes/<name>/` file and its body names no ACTIVE change it implements against (`OPENSPEC: <name>`) — the presence half #1807 (AGENTS.md MANDATORY change-first; `ci-openspec` only iterates EXISTING changes, so an openspec-empty implementing PR is otherwise CI-green); the guard jobs call it with the LIVE PR body, never from a hermetic chain. Reuses the existing openspec gates (openspec-validate-all / openspec-tasks-check own structure and ticks) — never weakened
	python3 scripts/check_pr_hygiene.py openspec-change --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(PR_BASE)" --body-file "$(PR_BODY)"

check-pr-acceptance-form: ## CI: fail when a bot PR's body carries no own `## Acceptance criteria` `- [ ]` checklist — the owner's universal form rule (issue #1796): every issue a lane files AND every PR body it opens has a tickable acceptance section; verification/surface only, never a #1088 merge-blocker, never a tick (that stays #1644); the guard jobs call it with the LIVE PR body, never from a hermetic chain
	python3 scripts/check_pr_hygiene.py acceptance-form --head "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(PR_BASE)" --body-file "$(PR_BODY)"

lane-patch-id: ## print the patch-id of this lane's change over origin/main (PR_BASE overrides the base, PR_HEAD the head) — write a proof as `(proven: <cmd> rc=0 at patch <id>)` and it survives a rebase of the same change, where a commit sha goes stale on every one (issue #6586)
	python3 scripts/check_pr_acceptance.py patch-id --rev "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" --base "$(if $(PR_BASE),$(PR_BASE),origin/main)"

check-pr-acceptance: ## CI: fail when a merged PR closes an issue whose `## Acceptance criteria` carries an unmarked `- [ ]` item, or when the PR body ticks a criterion the linked issue still has unchecked (issue #1792) — verification only, it never ticks boxes (that stays #1644, the verdict-gated write-back); the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589) and the LIVE linked issue at merge time, and with the squash commit range (PR_BASE/PR_HEAD) so a `(closes #N)` that lives ONLY in the squash text GitHub's native close reads is held too (issue #1815); with PR_NUMBER it reads the LIVE trusted verdict trail on that PR, so a criterion proven by an approve verdict at the current head reports `proven-awaiting-writer` instead of red (issue #2187)
	python3 scripts/check_pr_acceptance.py check --body-file "$(if $(PR_BODY),$(PR_BODY),/dev/null)" $(if $(PR_BASE),--base "$(PR_BASE)",) --rev "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" $(if $(PR_NUMBER),--pr "$(PR_NUMBER)",)

check-pr-acceptance-body: ## CI: fail when a PR whose OWN `## Acceptance criteria` checklist is the SOLE vehicle for its acceptance record (an engine-bump PR that closes no issue, #2352) carries an unticked `- [ ]` box at its current head, or a `- [x]` box naming no re-producible run id / command+rc+sha — so auto-merge cannot arm on a ci-verdict that ignored an unticked box (measured #2267 merged 0/4 unticked with the pin unpublished at head); verification only, it ticks nothing; a PR that closes an issue is left to the issue-side `check-pr-acceptance`, and absence of a checklist to `check-pr-acceptance-form`; the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589), never from a hermetic chain
	python3 scripts/check_pr_acceptance.py body --body-file "$(if $(PR_BODY),$(PR_BODY),/dev/null)" $(if $(PR_BASE),--base "$(PR_BASE)",) --rev "$(if $(PR_HEAD),$(PR_HEAD),HEAD)"

pr-hygiene-report: ## Show every producer the PR/commit-message guard reads, and its verdict
	python3 scripts/check_pr_hygiene.py report

check-orphan-commits: ## CI: fail when a same-repo remote branch is the source of a MERGED PR whose tip moved past the merged head without an open PR or a landing in main — the #413/feat-bot-model-1017 shape; name each orphan commit with its branch and merged PR; residues recorded in data/orphan-baseline.json are named as tolerated (cleanup tracked on issue #442), any new orphan fails (issue #442)
	python3 scripts/check_orphan_commits.py
.PHONY: check-orphan-commits

wiki-graph: ## Rebuild the wiki graph: every agent-wiki/ note is a node, every [[wikilink]] an edge; writes data/wiki-graph.json and the orphan baseline (issue #6186)
	python3 scripts/wiki_graph.py write
.PHONY: wiki-graph

wiki-graph-report: ## Print the wiki graph census: nodes, edges, linked notes, orphans, components, dangling links
	python3 scripts/wiki_graph.py report
.PHONY: wiki-graph-report

check-wiki-graph: ## CI: fail when a [[wikilink]] resolves to no note, a frontmatter key/type/status/date is off-schema, the committed data/wiki-graph.json no longer matches the tree, or the orphan count grows past the recorded baseline (shrink-only ratchet, issue #6186)
	python3 scripts/wiki_graph.py check
.PHONY: check-wiki-graph

lane-derived-render: ## Render this tree's derived artifacts in the ONE canonical order — change index, wiki index, wiki graph, bot-target table — stopping at the first failure so a half-rendered tree is never committed (issue #6589)
	python3 scripts/lane_derived.py render
.PHONY: lane-derived-render

lane-derived-rebase: ## Rebase a lane onto the upstream tip, resolving a conflict only when every conflicted file is a derived artifact and naming (never guessing) the ones that are not (BRANCH=<b> [BASE=<ref>]: issue #6589)
	@test -n "$(BRANCH)" || { echo "Usage: make lane-derived-rebase BRANCH=<branch> [BASE=<ref>]"; exit 1; }
	python3 scripts/lane_derived.py rebase --branch "$(BRANCH)" --base "$(if $(BASE),$(BASE),origin/main)"
.PHONY: lane-derived-rebase

lane-derived-setup: ## Cut or attach a lane worktree at the fetched upstream tip and render its derived artifacts there, so a lane never begins stale (BRANCH=<b> ROOT=<dir> [BASE=<ref>] [REPO=<remote>]: issue #6589)
	@test -n "$(BRANCH)" && test -n "$(ROOT)" || { echo "Usage: make lane-derived-setup BRANCH=<branch> ROOT=<dir> [BASE=<ref>] [REPO=<remote>]"; exit 1; }
	python3 scripts/lane_derived.py setup --branch "$(BRANCH)" --root "$(ROOT)" --base "$(if $(BASE),$(BASE),origin/main)" $(if $(REPO),--repo "$(REPO)",)
.PHONY: lane-derived-setup
wiki-lookup: ## Ask the agent-wiki a question from the checkout you are standing in: QUERY=<term> ranks the notes by BM25 and expands the answer one hop along the graph; WORKTREE=<path> points it at another checkout (issue #6572)
	@$(PY) scripts/wiki_lookup.py lookup "$(QUERY)" $(if $(LIMIT),--limit $(LIMIT),) $(if $(WORKTREE),--wiki "$(WORKTREE)/agent-wiki",) $(if $(ENGINE),--engine $(ENGINE),)
.PHONY: wiki-lookup

wiki-orient: ## Where to start in the corpus: the hubs, the most recent notes and the orphans, read from the committed graph (issue #6572)
	@$(PY) scripts/wiki_lookup.py orient $(if $(LIMIT),--limit $(LIMIT),)
.PHONY: wiki-orient

wiki-neighbors: ## The graph neighbourhood of one note: NOTE=<note-stem> (issue #6572)
	@$(PY) scripts/wiki_lookup.py neighbors "$(NOTE)"
.PHONY: wiki-neighbors

check-wiki-lookup: ## CI: fail when agent-wiki/ is missing, when the committed data/wiki-graph.json no longer matches the notes on disk, when the graph carries dangling links, or when a probe query returns nothing — retrieval that cannot answer is not memory (issue #6572)
	python3 scripts/wiki_lookup.py check
.PHONY: check-wiki-lookup

check-pr-closing: ## CI: fail when a claimed issue lacks an adjacent closes/fixes/resolves #N in the joined commit messages and, when the body is supplied, in the PR body, or when an agent/* body names an issue with no adjacent keyword (issues #1329, #1417)
	python3 scripts/check_pr_closing.py check $(if $(PR_BODY),--body-file "$(PR_BODY)",) $(if $(PR_BRANCH),--head "$(PR_BRANCH)",) --base "$(PR_BASE)" --rev HEAD

check-pr-base: ## CI: fail when a PR's merge-base with the base ref is not the base itself — a branch cut from another PR leaks that PR's diff under its own closes; name the foreign commit (issue #845); PR_BASE= the base ref a PR must be cut from (default origin/main, the shared default check-pr-closing uses; the ci.yml guard step and pipeline unit job set it explicitly and fetch it live), PR_HEAD= the head rev (default HEAD — the unit job sets no PR_HEAD, so HEAD is the branch being built), PR_BRANCH= the PR's head branch name and PR_NUMBER= the PR number, so the branch's own refs are OWN even when HEAD is the PR merge ref (issue #2138)
	python3 scripts/check_pr_base.py check --base "$(PR_BASE)" --rev "$(if $(PR_HEAD),$(PR_HEAD),HEAD)" $(if $(PR_BRANCH),--head-ref-name "$(PR_BRANCH)",) $(if $(PR_NUMBER),--pr-number "$(PR_NUMBER)",)

pr-closing-report: ## Show the closing references a PR body carries, the squash closes, and whether the agent/* scope applies (issues #1329, #1417)
	python3 scripts/check_pr_closing.py report $(if $(PR_BODY),--body-file "$(PR_BODY)",) $(if $(PR_BRANCH),--head "$(PR_BRANCH)",) --base "$(PR_BASE)" --rev HEAD

check-proc-gate: ## CI: fail when a subprocess.run/check_output/Popen appears in scripts/ outside scripts/proc.py or a `# proc-allow:` line — the ONE subprocess policy seam (issue #797)
	python3 scripts/check_proc_gate.py check

proc-gate-report: ## Show the census of every direct subprocess.* call site in scripts/, allow-listed or bare — the tracked remainder that must shrink onto scripts/proc.py (issue #797)
	python3 scripts/check_proc_gate.py report

check-report-hygiene: ## CI: fail when a reporting leg blames ownership (another lane, someone else, this lane) without a @<sha> evidence anchor — evidence-or-silence (issue #1292)
	python3 scripts/check_report_hygiene.py check

report-hygiene-report: ## Show every reporting leg the ownership-guard reads and its verdict
	python3 scripts/check_report_hygiene.py report

check-report-header: ## CI: fail when a reporting leg emits a status header missing one of the six fields (`BOT <name>` · `working on #<id>` · `branch <ref>` · `since <hh:mmZ>` · `blocked on <x|none>` · `next <y>`) — a report without an id, a branch or a run id is not a report (issue #1615)
	python3 scripts/check_report_header.py check

report-header-report: ## Show every reporting leg the header-guard reads and its verdict
	python3 scripts/check_report_header.py report

check-pr-heads: ## Warn (never fail) when an open PR's head lives in another repository, naming it with the reason and the remedy (issue #910)
	python3 scripts/pr_heads.py check

pr-heads-report: ## Show every open PR grouped by head repository, with the same-repo rule and why it is the rule (issue #910)
	python3 scripts/pr_heads.py report

check-issue-bodies: ## CI: fail when a producer hand-builds an issue body, a body misses a section or puts `## Technical` anywhere but last, an acceptance criterion is absent, or AGENTS.md / the issue skills lost the rule (issue #745)
	python3 scripts/check_issue_body.py check

issue-bodies-report: ## Show every issue producer, whether it renders through the one seam, the section order and the verdict
	python3 scripts/check_issue_body.py report

check-agent-access: ## CI: fail when the AGENTS.md identity/access section or the host agent's access skill is lost, a scope loses its operation mapping, or a token-shaped secret appears in either (issue #2923)
	python3 scripts/check_agent_access.py check

agent-access-report: ## Show the acting identity, the scope map, the skill's audit rules, and the secret-scan verdict
	python3 scripts/check_agent_access.py report
# BASE/HEAD bound the commit range the guard reads (defaults: origin/main..HEAD). ci-unit runs it with
# no range, so the static half (AGENTS.md + the producers) is still checked on a push to main; a PR
# run reads the commits the PR adds.

check-pr-authors: ## CI: fail when a PR's commit is authored through an allowlisted email address, when a Co-authored-by trailer names anyone else, or when a producer commits off the allowlist (issue #345)
	python3 scripts/check_pr_authors.py check --base "$(PR_BASE)" --head "$(PR_HEAD)"

pr-authors-report: ## Show every commit in the range with its author verdict, and the identity each producer assigns
	python3 scripts/check_pr_authors.py report --base "$(PR_BASE)" --head "$(PR_HEAD)"
# The ONE source of the identity every leg commits as (issue #840). `git-identity-apply` writes the
# allowlisted pair into THIS repository's git config — the one place a leg sources it from, instead of
# nine literals in three spellings, or whatever the host's ~/.gitconfig happens to hold.
# `check-git-identity` fails when the identity git would actually use is outside
# `scripts/check_pr_authors.py::ALLOWED`, naming where it came from (GIT_AUTHOR_EMAIL, a config file).
# `git-identity-line` is the `Author:` line a bot's PR body carries. All three are CI/leg plumbing, so
# none carries a `##` help line: `make help` documents what a USER runs.

git-identity-apply:
	python3 scripts/git_identity.py apply

check-git-identity:
	python3 scripts/git_identity.py check

git-identity-line:
	@python3 scripts/git_identity.py line

git-identity-report:
	python3 scripts/git_identity.py report

check-workflows: ## CI: fail when a YAML file's GitHub expression does not parse, when a YAML file lacks a trailing newline, when a workflow has no top-level name, when a `workflow_run` roster names a workflow that does not exist or leaves one unwatched, when the documented exemption count in `docs/SECURITY.md` differs from the `tests/fixtures/workflow-run-exemptions.json` roster or its count sentence is missing (#3168), and (chained) when actionlint's full ruleset — shellcheck or section syntax — reports any finding in `.github/workflows/` (issues #330, #349, #329)
	python3 scripts/check_workflows.py check
	+$(MAKE) --no-print-directory check-workflows-shellcheck

check-workflows-shellcheck: ## CI: run the digest-pinned rhysd/actionlint full ruleset (shellcheck + section syntax) over `.github/workflows/`; every finding fails the gate except the single documented queue-key ignore (`concurrency.queue: max` is load-bearing, issue #2294) (issue #329)
	$(ACTIONLINT_RUN) -ignore '$(ACTIONLINT_IGNORE)'

workflows-report: ## Show every YAML file the workflow gate reads, how many expressions it validated, and its verdict
	python3 scripts/check_workflows.py report

check-ci-discipline: ## CI: fail when a `schedule:` appears outside the allow-list (issue #2701), when an allow-listed lane loses its clock, when a deactivated agent lane re-schedules itself, when the tests-only main pipeline gains an agent job, when the agent-leg allow-list is crossed, or when AGENTS.md loses the durable CI-discipline section
	python3 scripts/check_ci_discipline.py check

check-gh-json-fields: ## CI: fail when a scripts/ or workflow-lane gh call asks `--json` for a field the real CLI does not have (issue #515, the generalised #513 guard), when a `--json` cannot be attributed to a known gh subcommand, or when its field list is not statically resolvable
	python3 scripts/check_gh_json_fields.py check

ci-discipline-report: ## Show the measured schedule surface: every scheduled lane and its allow-list verdict, the agent-leg users, the tests-only pipelines, and the finding count (report always exits 0)
	python3 scripts/check_ci_discipline.py report

.PHONY: check-ci-discipline
.PHONY: check-gh-json-fields
.PHONY: ci-discipline-report

check-module-names: ## CI: fail when a LIVE file spells the retired CLI module name instead of scripts/llgenie_serve.py (the old spelling belongs to the deprecated shim and the dated history only; issues #251, #573, #812)
	python3 scripts/module_name_guard.py check

check-claim-reader: ## CI: fail when a LIVE file re-opens the run-liveness read outside scripts/bot_claims.py (the claim protocol is ONE reader; issues #799)
	python3 scripts/claim_reader_guard.py check

openspec-image: ## The OpenSpec CLI image: pull the published hash of openspec/Dockerfile (GHCR), else build it here (issue #117)
	python3 scripts/ci_images.py ensure openspec


openspec-image-pull: ## The OpenSpec CLI image: strict pull of the published hash (openspec/Dockerfile) as $(OS_IMG); fails if not published, never builds — a host-side helper now that the openspec gates call make openspec-image (issue #1673)
	python3 scripts/ci_images.py pull openspec


openspec-new: openspec-image ## openspec new change <NAME>
	@test -n "$(NAME)" || { echo "Usage: make openspec-new NAME=<kebab-name>"; exit 1; }
	$(RUNTIME) run $(OS_OPTS) openspec new change $(NAME)


openspec-validate-all: ## openspec validate --changes: verify the STRUCTURE of every ACTIVE change (the gate a commit's own change cannot slip past, issue #156)
	@if [ "$(HOST_OS)" = Darwin ]; then \
	  command -v openspec >/dev/null 2>&1 || npm install -g @fission-ai/openspec@$(OPENSPEC_VERSION); \
	  openspec validate --changes; \
	else $(RUNTIME) run $(OS_OPTS) openspec validate --changes; fi

openspec-validate: ## openspec validate <NAME>  (fail-closed gate used by the loop)
	@test -n "$(NAME)" || { echo "Usage: make openspec-validate NAME=<change>"; exit 1; }
	@if [ "$(HOST_OS)" = Darwin ]; then \
	  command -v openspec >/dev/null 2>&1 || npm install -g @fission-ai/openspec@$(OPENSPEC_VERSION); \
	  openspec validate $(NAME); \
	else $(RUNTIME) run $(OS_OPTS) openspec validate $(NAME); fi


openspec-tasks-check: ## Assert all ACTIVE OpenSpec changes have no unchecked task checkboxes (NAME=<change> to check one). Fails CI when a task is left `- [ ]`. Pure-python host-side (no container needed).
	@python3 scripts/check_openspec_tasks.py $(NAME)


openspec-status: ## openspec status
	$(RUNTIME) run $(OS_OPTS) openspec status


openspec-shell: ## Interactive shell into the repo with the openspec CLI
	$(RUNTIME) run --rm -it -v "$(REPO)":/repo:rw -w /repo $(OS_IMG) /bin/sh

# ---- Tests (containerized — run identically on host nerdctl and CI docker) --
# The test image bundles python + pytest + all deps; the repo is mounted at
# /repo and llama-server is resolved via $LLAMA_SERVER (host LLAMA_BIN or CI
# build). Bare `run` (like the openspec targets) avoids compose's `--tty`
# console requirement under non-interactive make.
# The checkout, as a path. A bot job exports REPO as the slug (`asimov-agent/llgenie`) for the sweep
# and the push, and Make treats that environment variable as an override of `REPO :=` above — so a
# gate that mounts $(REPO) hands docker the slug and docker refuses it (run 39727049030: `create
# asimov-agent/llgenie: includes invalid characters for a local volume name`). A mount needs a path.
# `override` ignores the environment; the slug stays available to the bot targets through $(REPO).

lint: ## Lint: fail closed if any tracked text file lacks a trailing newline, or a markdown heading is not preceded by a blank line
	$(TEST_RUN) python scripts/lint_linefeeds.py


lint-fix: ## Append a missing trailing newline (containerized)
	$(TEST_RUN) python scripts/lint_linefeeds.py --fix


check-host-space: ## Host: refuse a /tmp worktree or container build when the shared tmpfs is below the headroom threshold (<20% space OR <50k inodes free) — the planner's preflight before dispatch (issue #1583)
	python3 scripts/check_host_space.py check

agent-image-source-check: ## Prove the resolved agent image was BUILT FROM THIS tree, at agent-leg preflight (issue #2968): read the `llgenie.agent.source` stamp the build put in and compare it with the tree's content hash; a stale published :latest fails HERE naming both hashes and the publish dispatch (#2935), instead of dying mid-hermes-smoke with a cryptic profile error
	python3 scripts/ci_images.py source-check agent

reclaim-tmp-worktrees: ## Host: reclaim /tmp worktree and probe-tree debris that is provably safe to delete — a tree is removed only when it is clean AND its HEAD is an ancestor of origin/main AND idle >= MIN_IDLE_MIN (issue #2141); DRY=1 by default and deletes/pins NOTHING (DRY=0 to act), FORCE=1 drops the on-main + idle tests but NEVER the dirty refusal and pins every novel head as refs/reclaimed/<name> before forced removal; SCAN_ROOT=/REPO=/MIN_IDLE_MIN=/BASE=/FORCE= override; root-owned leftovers are reported with the `sudo rm -rf <path>` remedy, never retried
	@REPO="$${REPO:-$$HOME/repository/git/llgenie}" SCAN_ROOT="$${SCAN_ROOT:-/tmp}" MIN_IDLE_MIN="$${MIN_IDLE_MIN:-60}" DRY="$${DRY:-1}" FORCE="$${FORCE:-0}" BASE="$${BASE:-origin/main}" bash scripts/reclaim_tmp_worktrees.sh

# mk/security.mk — the security domain of the top Makefile (issue #800 → #2459).
#
# Moved BYTE-IDENTICAL from the top Makefile (issue #800 decomposition): `include mk/security.mk`
# in the top Makefile brings them back. No recipe changed; only the file that declares each
# target moved. Each block spans from its target line through the first blank line OR the next
# target header (ifeq depth tracked), so neighbours with no blank line between them never bleed in.
#
# Ownership seams: `ci-security-images` is the CI job surface target for the scanners' own
# security-images pipeline and lives in `mk/ci.mk` (ci split #2458), NOT here; the `engine-pins`
# prerequisite named by `sbom`
# and `security-scan-all` resolves through `mk/engines.mk` (engines split, PR #2635).
# Section banner comments stay in the top Makefile at their original positions (#2456/#2458 precedent).

check-secret-output: ## CI: fail when any file prints a secret's VALUE, passes it on a command line, xtraces it, dumps the environment around it, or commits a credential-shaped literal
	python3 scripts/check_secret_output.py check

secret-output-report: ## Show which files name a secret-shaped variable, and whether any prints it
	python3 scripts/check_secret_output.py report

_secret-scan: # (internal) the working-tree scan over the committable set; `secret-scan` wraps it with the remediation text
	python3 scripts/secret_scan.py --runtime $(RUNTIME)

secret-scan: ## CI: fail when a credential VALUE is committed in the working tree (gitleaks, its own pinned image; a finding means remove it and rotate the key — never allowlist it)
	@python3 scripts/secret_scan.py --runtime $(RUNTIME); rc=$$?; \
	if [ $$rc -eq 1 ]; then \
		echo "SECRET SCAN FAILED: a credential shape is present in the working tree."; \
		echo "Remove the value, rotate the key in the provider AND in the GitHub secret, and only"; \
		echo "then push. Never add it to .gitleaks.toml to make the scan pass — an allowlist is"; \
		echo "for a documented PLACEHOLDER, never for a real value."; \
		exit 1; \
	elif [ $$rc -ne 0 ]; then \
		echo "SECRET SCAN COULD NOT RUN (exit $$rc): the scanner produced NO verdict. This is not a"; \
		echo "clean tree and not a finding — read the message above and fix the scan itself. Never"; \
		echo "report a scan that could not run as clean (issue #382)."; \
		exit $$rc; \
	fi

_secret-scan-history: # (internal) the history scan; refuses a worktree, where .git is a file
	@if [ -f .git ]; then \
		echo "SECRET SCAN (history) needs a real clone: this checkout is a git worktree (.git is a file)."; \
		echo "Run it in the primary checkout or in CI."; \
		exit 1; \
	fi
	$(GITLEAKS_RUN) git /repo --config /repo/.gitleaks.toml --log-opts "HEAD --first-parent" --redact --no-banner --exit-code 1

secret-scan-history: ## Fail when a credential VALUE is anywhere in the landing chain of the checked-out head (gitleaks reads HEAD --first-parent, issue #4992), never side refs — a CI step on full-history jobs (fetch-depth: 0); on a host, run it in a real clone (it refuses a worktree, where .git is a file)
	@$(MAKE) --no-print-directory _secret-scan-history

secret-scan-self-test: ## CI: prove the scanner is not a false green — a planted fake credential MUST be caught, and the same tree is clean once it is removed
	python3 scripts/secret_scan_self_test.py

stale-ref-scan: ## Sweep origin for bot scratch refs (pr/N, prh/N, prhead/N, ghpr/N, live/prN, prN) whose tips are no longer reachable from origin/main and which no open PR heads (issue #4993); prints by default, GC=1 deletes the offenders (needs gh + network, run in a real clone)
	python3 scripts/stale_ref_scan.py $(if $(GC),gc,scan)

sbom: engine-pins ## Generate the CycloneDX SBOM with the pinned Syft image into security-reports/sbom.cdx.json (issue #715); the engine install-string pins are inventoried into security-reports/engine-pins/ first so the SBOM covers the engine runtime deps (issue #1282)
	python3 scripts/security_scan.py sbom

security-scan: ## Run ONE scanner from its immutable image (TOOL=syft|trivy|grype|semgrep); grype needs the Syft SBOM first (issue #715)
	python3 scripts/security_scan.py scan "$(TOOL)"

security-scan-all: engine-pins ## Run every scanner from its pinned image in dependency order (Syft SBOM, then Trivy, Grype, Semgrep); the engine pins are inventoried before Syft so the SBOM covers them (issue #1282)
	python3 scripts/security_scan.py all

security-scan-images: ## Run the pinned scanners over every published image the containers/scanned-images.json allow-list names, each addressed BY DIGEST (trivy image + Syft SBOM + Grype; issue #2706)
	python3 scripts/security_scan.py scan-images

security-scan-image: ## Scan ONE image: REF=<registry/ref@sha256:...> — a target without a digest is refused (issue #2706)
	@test -n "$(REF)" || { echo "Usage: make security-scan-image REF=<ref@sha256:...>"; exit 1; }
	python3 scripts/security_scan.py scan-image "$(REF)"

security-scan-published: ## Scan the ENGINE/ARCH image this workspace just pushed, by the digest the registry serves for its pinned tag (the engine-build publish-cell step; issue #2706)
	@test -n "$(ENGINE)" || { echo "Usage: make security-scan-published ENGINE=<id> ARCH=cpu|cuda|rocm|vulkan"; exit 1; }
	python3 scripts/security_scan.py scan-published "$(ENGINE)/$(if $(ARCH),$(ARCH),cuda)"

check-scanned-roster: ## CI: fail while a published engine x variant cell has no owner entry in containers/scanned-images.json, or an owner that names a file not in the tree (issue #4985)
	python3 scripts/security_scan.py check-roster

security-scan-coverage: ## CI: fail while any engine x variant the publish lane builds has no report in this run — a SUBSET assertion (published <= allow-list + uploaded publish artifacts), never an exact count; adding an engine needs no test edit (issue #3157)
	python3 scripts/security_scan.py coverage

security-published-reports: ## Fetch the publish-time engine-image scan artifacts (STAGING=<dir>, REPO=owner/name, LIMIT=N) and fold their digest-tagged reports into security-reports/ so verdict/issues judge them (issue #3157)
	@test -n "$(STAGING)" || { echo "Usage: make security-published-reports STAGING=<dir> [REPO=owner/name]"; exit 1; }
	PUBLISHED_STAGING="$(STAGING)" python3 scripts/fetch_published_scans.py --staging "$(STAGING)" $(if $(REPO),--repo "$(REPO)",) $(if $(LIMIT),--limit "$(LIMIT)",)

security-scan-fixture: ## Loud proof of the image-scan path (issue #2706): the declared known-vulnerable fixture image, scanned by digest into security-reports-fixture/ and normalized through findings(); exits non-zero when the fixture proves NOTHING — report-only, never filed, never gating
	SECURITY_REPORTS="$(CURDIR)/security-reports-fixture" SCANNER_STATE_DIR="$(CURDIR)/security-reports" python3 scripts/security_scan.py scan-fixture

security-verdict: ## Apply data/security-policy.json to the reports (EVENT=<github event> decides whether that event may gate; ENFORCE=pr forces report-only; issue #715, #738)
	python3 scripts/security_scan.py verdict --event "$(EVENT)" $(if $(ENFORCE),--mode "$(ENFORCE)",)

check-security-scan: ## CI: fail when the scan policy is empty/unknown, a scanner ref is missing from digests.json, the semgrep rule pack lacks a content pin or lags the declared baseline, the engine install-string pins are not inventoried / absent from the SBOM, or the gitleaks admission scanner is addressed by a mutable tag (issues #715, #1282, #1284, #2235)
	$(MAKE) check-gitleaks-pin
	python3 scripts/security_scan.py check
	python3 scripts/engine_pins.py check

check-gitleaks-pin: ## CI: fail when the secret-scan admission gate addresses gitleaks by a mutable tag or by a digest that diverges from the reviewed pin (issue #2235) — the #1252/#1262 silently-unsatisfiable-pin guard
	python3 scripts/check_gitleaks_pin.py check

scanner-freshness: ## CI: compare the pinned scanner versions (each tool's own digests.json entry, Syft included since issue #746) against the LIVE Wolfi x86_64 package index; a pin lagging the newest published build for longer than the grace window fails with the delta named. WOLFI_APKINDEX=<snapshot> runs it hermetically (issue #2709)
	python3 scripts/security_scan.py freshness

security-issues-plan: ## Print the tagged issues the current reports would create/update/clear and mutate nothing (issue #716)
	python3 scripts/security_issues.py plan

security-issues: ## File or update the tagged vulnerability issues for the current reports, paging the whole board and collapsing duplicate filings (SLUG=owner/name, RUN_URL=<run link>, SHA=<head sha>, issue #716, #5003)
	python3 scripts/security_issues.py apply --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" --run-url "$(RUN_URL)" --sha "$(SHA)"

security-issues-reconcile: ## Reconcile closed scan-evidence issues a merged PR's `closes #N` closed: reopen a still-reported one, post the run id + sha clearing comment on a genuinely-gone one (SLUG=owner/name, RUN_URL=<run link>, SHA=<head sha>, DRY=1 previews; issue #1693). Also reopen issues auto-closed by a PR that DENIED closing them, with PR/sha/close-time provenance (issue #3315)
	python3 scripts/security_issues.py reconcile --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" --run-url "$(RUN_URL)" --sha "$(SHA)" $(if $(DRY),--dry,)
	python3 scripts/negated_close_reconcile.py reconcile --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" --run-url "$(RUN_URL)" --sha "$(SHA)" $(if $(DRY),--dry,)

security-dedupe: ## One-off merge of duplicate (advisory, package) security issues: fold each extra's markers into the canonical issue, comment the merge link, close the extras with state_reason=duplicate (SLUG=owner/name, DRY=1 previews; issue #5066)
	python3 scripts/security_issues.py dedupe --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" $(if $(DRY),--dry,)

check-security-issues: ## CI: fail when the issue policy/label roster/marker disagree (issue_severities not a subset of fail_on, a missing label, a marker that does not round-trip) (issue #716)
	python3 scripts/security_issues.py check

security-nofix-rollup: ## File/update ONE SHA-named rollup issue listing every no-fixed-version advisory with its image and owner file (REPORTS=dir, SLUG=owner/name, RUN_URL=<run link>, SHA=<head sha>, DRY=1 previews; issue #3319)
	python3 scripts/security_issues.py rollup-nofix $(if $(REPORTS),--reports "$(REPORTS)",) --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" --run-url "$(RUN_URL)" --sha "$(SHA)" $(if $(DRY),--dry,)

security-findings-ownership: ## Observe OPEN severity:high findings with no comment/PR/milestone and claim each with its republish VEHICLE=<issue/PR URL> (SLUG=owner/name, SHA=<head sha>, DRY=1 previews; issue #3319)
	python3 scripts/security_issues.py ownership --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" --vehicle "$(VEHICLE)" --sha "$(SHA)" $(if $(DRY),--dry,)

security-bot-pick: ## Print the ONE auto-fixable issue the remediation bot would take, and what it would edit (issue #717)
	python3 scripts/security_bot.py select --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)"

security-bot: ## Apply the advisory's pin, run the fast gates, and open ONE PR that closes the issue (DRY=1 prints the edit and pushes nothing; issue #717)
	python3 scripts/security_bot.py apply --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" $(if $(DRY),--dry,)

check-security-bot: ## CI: fail when the bot's select labels/pin sources disagree with the issue roster or a compiled requirements file became an edit target (issue #717)
	python3 scripts/security_bot.py check

security-bumps-plan: ## Print the minimum version the scan's findings demand per package, the pins it would move, and the issues the bump PR would close (issue #738)
	python3 scripts/security_bumps.py plan

security-bumps: ## Write tools/security-floors.in, regenerate the compiled pins through the one generator, and open ONE PR that closes the issues it fixes (DRY=1 prints and pushes nothing; issue #738)
	python3 scripts/security_bumps.py apply --repo "$(if $(SLUG),$(SLUG),asimov-agent/llgenie)" $(if $(DRY),--dry,)

check-security-bumps: ## CI: fail when a floor line states no advisory, a compiled pin is below its floor, or the `-c security-floors.in` include is gone (issue #738)
	python3 scripts/security_bumps.py check

scanner-image: ## Build one scanner image from containers/scanners/<SCANNER>/Dockerfile (SCANNER=trivy|grype|semgrep|syft, issue #714; syft joined the roster with its own image, issue #746)
	python3 scripts/scanner_image.py build "$(SCANNER)"

test-scanner-image: ## Build a scanner image and prove it prints the version its Dockerfile pins (SCANNER=<id>)
	python3 scripts/scanner_image.py test "$(SCANNER)"

scanner-digests: ## Rewrite containers/scanners/digests.json from the Dockerfiles (the immutable tag + pinned version per scanner)
	python3 scripts/scanner_image.py write

pin-scanner-image-digests: ## Record each scanner image's published manifest digest into digests.json as `image_digest` (issue #2609; run after publish-scanner-images, re-run on every republish; SCANNER=<id> pins one, default all)
	python3 scripts/scanner_image.py pin "$${SCANNER:-all}"

scanner-ref: ## Print the published immutable ref of a scanner image (SCANNER=<id>)
	python3 scripts/scanner_image.py ref "$(SCANNER)"

semgrep-rules-refresh: ## Re-resolve the semgrep rules pack from upstream p/default through the pinned scanner image and rewrite default.yml + digests.json (rules_sha/rules_captured_at/rules_count) — the refresh half of the rule-freshness floor (issue #2283 criterion 2)
	python3 scripts/semgrep_rules.py refresh

semgrep-rules-refresh-docs: ## Write the agent-wiki note + docs/changes.d row + refresh-attempt record for a re-captured semgrep pack and re-render CHANGES.md (issue #3295) — called by the refresh workflow only when the pack changed
	python3 scripts/semgrep_rules.py docs
	$(MAKE) changes-index

semgrep-rules-refresh-attempt: ## Write one attributed semgrep refresh attempt with its disposition, independently of the re-pin PR (issue #3321). RUN_ID, RULES_SHA and DISPOSITION are required; ATTEMPTED_AT defaults to today
	@test -n "$(RUN_ID)" && test -n "$(RULES_SHA)" && test -n "$(DISPOSITION)" || { echo 'usage: make semgrep-rules-refresh-attempt RUN_ID=... RULES_SHA=... DISPOSITION=unmerged|landed|proposed [ATTEMPTED_AT=YYYY-MM-DD]' >&2; exit 1; }
	python3 scripts/semgrep_rules.py record --run-id "$(RUN_ID)" --sha "$(RULES_SHA)" --disposition "$(DISPOSITION)" $(if $(ATTEMPTED_AT),--at "$(ATTEMPTED_AT)") $(if $(REPO),--repo "$(REPO)")

publish-scanner-images: ## Build linux/amd64+arm64 and push one scanner image's content-hash tag to GHCR (SCANNER=<id>; only the security-images pipeline publishes, never main CI, issue #744)
	python3 scripts/scanner_image.py publish "$(SCANNER)"

security-images-ensure: ## Build AND push every scanner image whose content-hash tag GHCR is missing; a present tag is one lookup and a log line, never a rebuild (issue #744)
	python3 scripts/scanner_image.py ensure

check-scanner-images: ## CI: fail when a scanner Dockerfile floats (tag base, version range) or digests.json is stale (issue #714)
	python3 scripts/scanner_image.py check all

check-actions: ## CI: fail when a GitHub Action in any workflow or composite action is not pinned to a full commit SHA (issue #719)
	python3 scripts/pin_actions.py check

actions-report: ## Show every `uses:` ref the action-pin gate reads, its pin state and its tag
	python3 scripts/pin_actions.py report

update-actions: ## Re-resolve every pinned action's tag to its current commit SHA and rewrite the workflows (needs gh + network)
	python3 scripts/pin_actions.py update

check-renovate: ## CI: fail when renovate.json automerges more than low-risk updates, opens a second merge path, or may edit a generated/vendored file (issue #718)
	python3 scripts/check_renovate.py check

renovate-report: ## Show every Renovate package rule, its managers, its automerge state and the ignored paths
	python3 scripts/check_renovate.py report

# mk/engines.mk — the engine / inference-image / registry-sync domain of the top Makefile
# (issue #800 → #2456).
#
# Moved BYTE-IDENTICAL from the top Makefile (issue #800 decomposition): `include mk/engines.mk`
# in the top Makefile brings them back. No recipe changed; only the file that declares each
# target moved.


build-server:
	@python3 scripts/build_server.py --server-root "$(SERVER_ROOT)" --repo "$(REPO)" --stamp "$(SERVER_BIN_STAMP)"
# Explicit variant build (used by CI build-variants and by make install-<tree>-<backend>).
# Sets the env seams (LLAMA_SERVER_TREE / LLAMA_BACKEND / LLAMA_RAM_BYTES) and runs
# the SAME build_llama_server.sh, then stamps the binary path so `link` can
# symlink it. The tree override (LLAMA_SERVER_TREE) is authoritative, so CI can
# verify each tree+backend independently of the runner's card.
#   make build-variant TREE=prism BACKEND=cuda
# The build log is streamed (tee). Do not send it through `tail` or
# `2>/dev/null`: those hide the CUDA/Metal compile until the job ends.

build-variant:
	@test -n "$(TREE)" -a -n "$(BACKEND)" || { echo "Usage: make build-variant TREE=prism BACKEND=cuda"; exit 1; }
	set -o pipefail; \
	if command -v stdbuf >/dev/null 2>&1; then LINEBUF="stdbuf -oL -eL"; else LINEBUF=; fi; \
	TREE=$(TREE) BACKEND=$(BACKEND) \
		LLAMA_SERVER_TREE=$(TREE) LLAMA_BACKEND=$(BACKEND) \
		LLAMA_RAM_BYTES=17179869184 \
		SERVER_ROOT=$(SERVER_ROOT) $$LINEBUF $(REPO)/scripts/build_llama_server.sh "$(TREE)" "$(BACKEND)" 2>&1 | tee /tmp/llgenie_srv_build.log
	@mkdir -p $(dir $(SERVER_BIN_STAMP))
	@SRV=$$(tail -n1 /tmp/llgenie_srv_build.log); \
		test -x "$$SRV" || { echo "ERROR: build-variant did not produce a binary ($$SRV)"; exit 1; }; \
		printf '%s\n' "$$SRV" > $(SERVER_BIN_STAMP); \
		rm -f /tmp/llgenie_srv_build.log
	@echo "==> stamped server binary: $$(cat $(SERVER_BIN_STAMP))"

# Serve an already-built variant on its own port. Does not rebuild, does not
# relink ~/bin/llama-server, and does not stop whatever is already listening
# (the long-running server keeps its port). PORT empty picks a free
# 127.0.0.1 port. --n-gpu-layers is not passed. llama-server keeps its
# default and takes GPU or CPU, whichever it can.
#   make serve-variant TREE=prism BACKEND=cuda
#   make serve-variant TREE=prism BACKEND=cuda PORT=18080 MODEL=/path/to/model.gguf

test-serve-variant:
	@test -n "$(TREE)" -a -n "$(BACKEND)" || { echo "Usage: make test-serve-variant TREE=prism BACKEND=cuda [PORT=] [MODEL=]"; exit 1; }
	$(PY) scripts/serve_variant.py --tree "$(TREE)" --backend "$(BACKEND)" --test \
		--port "$(if $(PORT),$(PORT),0)" \
		$(if $(MODEL),--model "$(MODEL)",) \
		--server-root "$(SERVER_ROOT)"

# Stop the variant server this Makefile started. Does not touch any other port.
#   make stop-serve-variant TREE=prism BACKEND=cuda

stop-serve-variant:
	@test -n "$(TREE)" -a -n "$(BACKEND)" || { echo "Usage: make stop-serve-variant TREE=prism BACKEND=cuda"; exit 1; }
	$(PY) scripts/serve_variant.py --tree "$(TREE)" --backend "$(BACKEND)" --stop

# ---- explicit variant install targets --------------------------------------
# One tree+backend. cpu/cuda run from the engine image (no host build); Metal is
# Apple-only and cannot run in a container, so it is the only native build.

install-prism-cpu: ## Install the Prism llama.cpp engine image (CPU) + start scripts + version test
	$(MAKE) install ENGINES=llama.cpp-prism ARCH=cpu

install-upstream-cpu: ## Install the upstream llama.cpp engine image (CPU)
	$(MAKE) install ENGINES=llama.cpp ARCH=cpu

install-prism-cuda: ## Install the Prism llama.cpp engine image (CUDA; host driver via nvidia-container-toolkit CDI)
	$(MAKE) install ENGINES=llama.cpp-prism ARCH=cuda

install-upstream-cuda: ## Install the upstream llama.cpp engine image (CUDA)
	$(MAKE) install ENGINES=llama.cpp ARCH=cuda

install-prism-metal: ## Build+install Prism llama.cpp (Metal; macOS only)
	$(MAKE) build-variant TREE=prism BACKEND=metal
	$(MAKE) venv-install link smoke

install-upstream-metal: ## Build+install upstream llama.cpp (Metal; macOS only)
	$(MAKE) build-variant TREE=upstream BACKEND=metal
	$(MAKE) venv-install link smoke

# ---- container start scripts + post-install version test (issue #98) -------
# `make install` writes a start script per engine image into ~/bin
# (llgenie-engine-<id>) that docker-runs the image with the model mounted, then
# tests each shim's docker binary on --version. The Metal/Apple-Silicon variant
# is the only one not container-tested (it cannot run headless in a container).
# Images come from the CI-published registry: make install PULLS the tested image
# for this host's backend and never builds unless BUILD=1. Default ENGINES = the
# llama.cpp core (llama-server + prism-server); ENGINES=all = every engine; other
# engines are pulled on first use by `llgenie --pick/--engine`.

engine-launchers: ## Pull this host's published engine images (default: llama.cpp + Prism; ENGINES=all|id,id; BUILD=1 builds unpublished ones), write ~/bin/llgenie-engine-<id> + the llama-server / prism-server shims
	python3 scripts/install_engine_launchers.py --bin "$(BIN)" $(if $(ARCH),--arch $(ARCH),) $(if $(BUILD),--build,) $(if $(ENGINES),--engines $(ENGINES),)

test-built-engine: ## After make install: every ~/bin/llgenie-engine-* start script must print its engine version via docker (Metal-only engines excluded)
	python3 scripts/install_engine_launchers.py --bin "$(BIN)" --test


test-engine-install: bash-check # Internal CI seam (issue #1027, deliberately internal like test-unit-network): after ENGINE's image was built + published in the engine-build producer, install + test-built-engine (the installed launcher must report the engine's version) + uninstall the just-published image — the producer-owned install leg. The product `llgenie --dry` step is deliberately NOT here: the producer is product-LESS (#1027 — the llgenie tool installs in pipeline.yml's ci-install, which already drives the product dry-run), so a producer that calls that product target can never satisfy it. Gating lives in the engine-build workflow (`inputs.push == 'true'`). On a GPU-less GitHub-hosted runner the cuda install-leg is NOT exercisable (no NVIDIA GPU / CDI to mount the host driver) and SKIPS with a documented reason instead of redding (issue #1240); a GPU host that lacks the CDI spec still fails loudly in install().
	@test -n "$(ENGINE)" || { echo "Usage: make test-engine-install ENGINE=<id> ARCH=<variant>"; exit 1; }
	@reason="$$(python3 scripts/install_engine_launchers.py --install-leg-skip-reason --arch "$(ARCH)")"; \
	if [ -n "$$reason" ]; then echo "$$reason"; \
	else \
	  make engine-launchers ENGINES="$(ENGINE)" ARCH="$(ARCH)" && \
	  make test-built-engine && \
	  make ci-install-uninstall; \
	fi

# ---- engine skills (issue #98) ------------------------------------------
# One SKILL.md per inference server in skills/engines/<id>/. The skills are read
# ONLY by `make generate-engine-params` (and the inspection targets below:
# skills-validate, engine-list/plan/check). Every build target (install,
# build-variant, build-engine, run-engine, test-engine, CI) uses the GENERATED,
# committed files in containers/engines/ and runs with plain make: no LLM, no
# skills needed. tests/test_engine_skills.py builds from a repo copy without skills/.
# REGISTRY defaults to the pinned snapshot; pass the live URL to check drift:
#   make skills-validate REGISTRY=https://raw.githubusercontent.com/andyholst/trending-local-llms/master/data/models.json

sync-registry: ## Download trending-local-llms data/models.json (+ its README and data/model_contract.json, the contract the store must satisfy) into data/ (validated against that contract; written only when changed)
	python3 scripts/sync_registry.py sync

check-registry: ## Validate the vendored data/models.json against the vendored upstream contract, then fail when the sync LOST anything vs the committed copy — hermetic: the README-link probe replays the recorded answers in tests/fixtures/readme-link-answers.json, never the live Hub (issue #1178; LIVE=1 for the live probe on the ci-hf-live seam) (CI unit job)
	python3 scripts/sync_registry.py check $(if $(LIVE),--no-snapshot,)
	$(MAKE) check-registry-keys

check-registry-keys: ## Fail when the vendored registry dropped a key, model, measurement, t/s or counter vs the committed copy (additive only)
	python3 scripts/registry_keys.py

sync-quant-catalog: ## Regenerate data/trending-quant-catalog.json + its test fixture (the HF class table llgenie's pick reads) from the REAL registry + live Hub (read-only: lists quant plans + resolve links, never downloads a model; validates the newly-added links vs the prior generated table)
	python3 scripts/gen_trending_quant_catalog.py

check-quant-catalog: ## CI: fail when data/trending-quant-catalog.json differs from what the generator produces — hermetic: it replays the recorded Hub answers in tests/fixtures/quant-catalog-hub-snapshot.json, never the live Hub (issue #1178; LIVE=1 for the live comparison on the ci-hf-live seam)
	python3 scripts/gen_trending_quant_catalog.py --check $(if $(LIVE),,--snapshot)

render-trend-list-matrix: ## Rewrite tests/fixtures/trend-list-matrix.json from matrix(registry, vram, ram, arch) for the vendored registry, and record the Hub answers it read into tests/fixtures/hub-snapshot.json
	python3 scripts/trend_list_matrix.py

check-trend-list-matrix: ## CI: fail when the committed trend-list matrix differs from matrix() on the vendored registry — hermetic: it replays tests/fixtures/hub-snapshot.json (issue #1080; LIVE=1 for the live comparison)
	python3 scripts/trend_list_matrix.py --check $(if $(LIVE),--live,)

check-trend-list-fresh: ## CI(#2901): fail when the committed trend matrix disagrees with the LIVE trending, cell by cell — exit 1 = named drift, exit 2 = unreadable read (the hermetic contract stays check-trend-list-matrix)
	python3 scripts/trend_list_matrix.py --staleness

trend-staleness-issue: ## CI(#2901): when the staleness read disagrees, file ONE open refresh issue naming the cells and ordering make render-trend-list-matrix (REPO=…, DRY=1 prints instead of filing)
	python3 scripts/trend_staleness_issue.py open --repo "$(GH_REPO)" $(if $(DRY),--dry,)

trend-freshness-gate: ## CI(#3700): the ci-hf-live battery step — one live staleness read; drift is ticketed and forgiven (0), an unreadable read is loud (2), a failed filing is loud (3). Replaces the inline bash that branched on rc==1, an exit code GNU Make can never return for a failed recipe.
	python3 scripts/trend_staleness_issue.py gate --repo "$(GH_REPO)" $(if $(DRY),--dry,)

registry-tag-prune: ## Prune superseded GHCR versions to the pinned set (DRY by default; GC=1 deletes; issue #4986)
	python3 scripts/registry_tag_prune.py --repo "$(GH_REPO)" $(if $(filter 1,$(GC)),--gc,) $(if $(TOOL_KEEP),--tool-keep $(TOOL_KEEP),)

render-vram-scope-view: ## Rewrite tests/fixtures/vram-scope-view.json from scope_models(registry, DEFAULT_VRAM_RANGE) on the vendored registry — the committed default-band view (issue #227)
	python3 scripts/vram_scope_view.py

check-vram-scope-view: ## CI: fail when the committed default-band vram scope view differs from scope_models() on the vendored registry — pure function, no Hub, hermetic (issue #227)
	python3 scripts/vram_scope_view.py --check

render-engine-skill-gap: ## Rewrite data/engine-skill-gap.json (per-engine status + the models only unskilled engines serve) from the vendored registry, the skills and the dated decisions
	python3 scripts/engine_skill_gap.py render

check-engine-skill-gap: ## CI: fail when a registry engine has no skill and no dated decision in data/unsupported-engines.json, or when data/engine-skill-gap.json is stale
	python3 scripts/engine_skill_gap.py check

engine-skill-gap: ## Show the unskilled-engine gap: shipped / known-unsupported / new-and-unresolved, the models that can never be offered, and the per-engine list
	python3 scripts/engine_skill_gap.py report


engine-skill-gap-md: ## The same gap report as MARKDOWN, for a PR/issue body (the registry-sync workflow embeds it)
	python3 scripts/engine_skill_gap.py report --md

check-context-policy: ## CI: fail when an engine skill declares no context_policy, or its declaration contradicts the launch it renders (issue #244)
	python3 scripts/check_context_policy.py check

context-policy-report: ## Show the context policy (override, trained ceiling, KV budget, agent floor) and the window every engine skill declares
	python3 scripts/check_context_policy.py report

registry-change-report: ## Print what the working-tree vendored registry changed vs HEAD (models, engines, contract keys, derived tables)
	python3 scripts/registry_change_issue.py report

sync-change-issue: ## Open ONE issue stating what a changed vendored registry changed — updates it in place for the same store (the sync job runs this; DRY=1 previews, REPO= picks the repo)
	python3 scripts/registry_change_issue.py open $(if $(REPO),--repo "$(GH_REPO)",) $(if $(DRY),--dry,)

spawn-engine-skill-issues: ## Open one tracking issue per NEW unskilled registry engine (the sync job runs this; DRY=1 previews, REPO= picks the repo)
	python3 scripts/engine_skill_gap.py spawn $(if $(REPO),--repo "$(GH_REPO)",) $(if $(DRY),--dry,)

post-merge-live-check: ## Landing read (issue #2900): the newest main run of each live battery (registry-liveness, ci-hf-live) that actually ran + the trend-matrix fingerprint; 0 when every battery is green and the fingerprint matches, 1 when a battery is red or the fingerprint drifted, 3 when a battery is still in flight (issue #5886), 2 when the stream can't be read
	python3 scripts/post_merge_live_check.py $(if $(WORKFLOW),--workflow "$(WORKFLOW)",) $(if $(JSON),--json,)

engine-skill-scaffold: ## Write skills/engines/<id>/SKILL.md for a registry engine from its registry entry, with every unprovable key left EMPTY (ENGINE=<registry name>, ID=<kebab>, BACKENDS=, OUT=, REGISTRY=, DRY=1 previews, FORCE=1 overwrites)
	python3 scripts/engine_skill_scaffold.py scaffold --engine "$(ENGINE)" \
		$(if $(ID),--id "$(ID)",) $(if $(BACKENDS),--backends "$(BACKENDS)",) \
		$(if $(OUT),--out "$(OUT)",) $(if $(REGISTRY),--registry "$(REGISTRY)",) \
		$(if $(DRY),--dry,) $(if $(FORCE),--force,)
# ---- registry-sync review (issue #709): a GREEN sync PR -> ONE agent:implement issue --------
# sync-change-issue (#704) states what a store CHANGED, even when a gate is red. This bot answers
# the other question, for a store that can LAND: at each VRAM llgenie sells, does the trending list
# list models, and does every row name the inference server with the highest t/s that fits that
# card? The precondition (an open `chore/registry-sync` PR whose every check is green) and the
# selection table are deterministic and offline; the issue body is the one agent leg's (its skill
# is `.hermes/skills/registry-sync-review/SKILL.md`), and publish is the only GitHub writer.

registry-review-brief: ## Is the sync PR green, and does the store name the highest-t/s server per card? -> registry-review-in.md (prints action=review|skip and the findings count; read-only; REPO= picks the repo)
	python3 scripts/registry_review.py brief --out "$(REGISTRY_REVIEW_BRIEF)" $(if $(REPO),--repo "$(GH_REPO)",)

registry-sync-review: ## Hermes reviews the green store (reads registry-review-in.md) and writes ONE issue body to registry-review.md; no code, no GitHub write; runs INSIDE the agent image; the transcript is REDACTED (issue #709)
	@python3 scripts/require_env.py NOUS_API_KEY
	@test -f "$(REGISTRY_REVIEW_BRIEF)" || { echo "Run 'make registry-review-brief' first: $(REGISTRY_REVIEW_BRIEF) is missing"; exit 1; }
	@$(MAKE) --no-print-directory agent-shell-keys-check AGENT_SHELL_CHECK_KEYS=NOUS_API_KEY
	$(call scrubbed_run,$(RUNTIME) run --rm --init -v "$(CURDIR):/repo" -w /repo \
	  -e NOUS_API_KEY -e HERMES_REASONING \
	  -e HERMES_NERVE_PROVIDER -e NERVE_REQUIRE \
	  $(AGENT_SHELL_FORWARD) $(AGENT_BOT_MARKER) \
	  $(AGENT_IMAGE) bash -lc 'make _registry-sync-review')

_registry-sync-review: # (internal) the host recipe the agent image runs: the review, not the code
	leg_start=$$(date +%s); hermes -z "Follow the preloaded skill registry-sync-review. Its Input is $(REGISTRY_REVIEW_BRIEF) and its Output is $(REGISTRY_REVIEW_OUT), in the shape the skill prints." -s registry-sync-review,bot-unattended -p llgenie-engine-improver --reasoning $(HERMES_REASONING) --yolo; rc=$$?; python3 scripts/hermes_model_route.py --lane llgenie-engine-improver --since $$leg_start; exit $$rc

registry-review-publish: ## File ONE issue labelled agent:implement from registry-review.md, keyed by the store's generated_utc — updates it in place for the same store (REPO=; DRY=1 previews)
	python3 scripts/registry_review.py publish --in "$(REGISTRY_REVIEW_OUT)" $(if $(REPO),--repo "$(GH_REPO)",) $(if $(DRY),--dry,)
# ---- issue-bot: one issue per run, at most 3/day (issue #248) -----------------
# The dispatcher is deterministic (no LLM): cap -> pick ONE -> claim -> issue.md
# + branch. `implement-issue` is the shared Hermes agent step (AGENTS.md is the
# authority the agent reads; #238 wires the token/plugin into the agent image).
# ---- rebase-bot: keep the open PRs on `main` (issue #246). ONE PR per 6-hourly run; a conflict
# is handed to the agent; the result is verified structurally and pushed with --force-with-lease
# to the PR's OWN head remote (a fork PR goes to the fork). It never merges.

engine-params-review-brief: ## Issue #583: write params-review-in.md — the engine's upstream docs at its pinned sha + the params this repo builds with (deterministic; ENGINE=<id>)
	@test -n "$(ENGINE)" || { echo "Usage: make engine-params-review-brief ENGINE=<id>"; exit 1; }
	python3 scripts/engine_params_review.py brief --engine "$(ENGINE)"

engine-params-review: ## Issue #583: Hermes reviews the derived params against the engine's own documentation and writes params-review.md (may propose only documented -D flags; runs INSIDE the agent image; the transcript is REDACTED before it prints)
	@python3 scripts/require_env.py NOUS_API_KEY
	@$(MAKE) --no-print-directory agent-shell-keys-check AGENT_SHELL_CHECK_KEYS=NOUS_API_KEY
	$(call scrubbed_run,$(RUNTIME) run --rm --init -v "$(CURDIR):/repo" -w /repo \
	  -e NOUS_API_KEY -e HERMES_REASONING \
	  -e HERMES_NERVE_PROVIDER -e NERVE_REQUIRE \
	  $(AGENT_SHELL_FORWARD) $(AGENT_BOT_MARKER) \
	  $(AGENT_IMAGE) bash -lc 'make _engine-params-review')

_engine-params-review: # (internal) the host recipe the agent image runs: the review, not the change
	leg_start=$$(date +%s); hermes -z "Follow the preloaded skill engine-params-review. Its Input is params-review-in.md and its Output is params-review.md, in the PROPOSE/NO REVIEW shape the skill prints. Propose only parameters whose flag AND quoted evidence appear in the named upstream file; the host drops anything else." -s engine-params-review,bot-unattended -p llgenie-engine-improver --reasoning $(HERMES_REASONING) --yolo; rc=$$?; python3 scripts/hermes_model_route.py --lane llgenie-engine-improver --since $$leg_start; exit $$rc

engine-params-review-apply: ## Issue #583: validate params-review.md (the flag AND its quote must be in the named upstream file), append accepted flags to the skill, regenerate params/Dockerfiles and write the PR section (ENGINE=; DRY=1 previews, mutating nothing)
	@test -n "$(ENGINE)" || { echo "Usage: make engine-params-review-apply ENGINE=<id> [DRY=1]"; exit 1; }
	python3 scripts/engine_params_review.py apply --engine "$(ENGINE)" $(if $(DRY),--dry,)


sync-strata-models: ## Write data/strata_models.json AND vendor the pinned setup.py it read into data/vendor/strata/ (+ manifest) — the only target that fetches Strata's model map
	python3 scripts/strata_models.py sync

check-strata-models: ## CI (hermetic, #519): fail when data/strata_models.json differs from the VENDORED pinned setup.py — never runs git, never reaches the network
	python3 scripts/strata_models.py check

check-strata-models-live: ## Explicit upstream audit (not a CI job): clone Strata's pinned commit and compare the LIVE setup.py to the committed map
	python3 scripts/strata_models.py check-live

engine-bump-rebase: ## Rebase every open chore/engine-bump-* PR onto the latest main (DRY=1 prints what it would do and pushes nothing)
	python3 scripts/engine_bump_rebase.py $(if $(DRY),--dry,)

engine-pins: ## Invent the engine install-string dependency pins (torch/litert/ziglang and every --index-url) into security-reports/engine-pins/ so the SBOM/Trivy pass covers them (issue #1282)
	python3 scripts/engine_pins.py inventory

skills-validate: ## Validate every engine skill against the trending-local-llms registry (ALLOW_NEW_ENGINES=1: carry a new unshipped engine, for the registry-sync job only)
	python3 scripts/engine_skills.py validate --registry "$(REGISTRY)" $(if $(UNSUPPORTED),--unsupported "$(UNSUPPORTED)",) $(if $(ALLOW_NEW_ENGINES),--allow-new-engines,)

engine-list: ## List engine skills (servable, backends, fits this machine)
	python3 scripts/engine_skills.py list

engine-hardware: ## Show the detected hardware parameters skills render against
	python3 scripts/engine_skills.py hardware

engine-plan: ## Render ENGINE's install/launch for this machine (ENGINE=<id> [BACKEND=])
	@test -n "$(ENGINE)" || { echo "Usage: make engine-plan ENGINE=<id> [BACKEND=cuda]"; exit 1; }
	python3 scripts/engine_skills.py plan "$(ENGINE)" $(ENGINE_ARGS)

engine-check: ## Report blockers for installing ENGINE here (ENGINE=<id> [BACKEND=])
	@test -n "$(ENGINE)" || { echo "Usage: make engine-check ENGINE=<id> [BACKEND=cuda]"; exit 1; }
	python3 scripts/engine_skills.py check "$(ENGINE)" $(ENGINE_ARGS)

engine-install: ## Install ENGINE via its skill (ENGINE=<id> [BACKEND=] [DRY=1])
	@test -n "$(ENGINE)" || { echo "Usage: make engine-install ENGINE=<id> [BACKEND=cuda] [DRY=1]"; exit 1; }
	python3 scripts/engine_skills.py install "$(ENGINE)" $(ENGINE_ARGS) $(if $(DRY),--dry,)
# ---- engine images: one per engine x backend x GPU arch -------------------
# Two steps, never mixed, no LLM needed for either:
#   1. make generate-engine-params  skills -> containers/engines/params/<engine>.json
#      (FIXED build/run parameters per backend: cpu, cuda, rocm, vulkan; GPU
#      code is a fat build covering CUDA 75..120 / ROCm gfx1030..gfx1201) AND one
#      Dockerfile per engine x backend in containers/engines/dockerfiles/<engine>/
#      Dockerfile.<backend>, plus shared toolchain bases in containers/engines/base,
#      FROM the official upstream image when one exists (vllm/vllm-openai,
#      ollama/ollama, lmsysorg/sglang, nvcr.io tensorrt-llm), else a CUDA/ROCm/
#      ubuntu base with a slim runtime stage. Files change only when the rendered
#      parameters differ. Commit the result.
#   2. make build-engine ENGINE=<id> [ARCH=<variant>]  docker-builds that
#      generated Dockerfile. Skills are not read. The tag hashes the frozen
#      variant, so nothing is rebuilt unless the parameters changed.
# The image serves the OpenAI API on 11434; run-engine publishes it on
# 127.0.0.1:$(PORT) -> base_url http://127.0.0.1:$(PORT)/v1, model llm-local.

generate-engine-params: ## Regenerate containers/engines/params/*.json + binaries.json (binary file + documented flags per image) from the current engine skills (per engine x arch; ENGINE=<id> writes only that engine)
	python3 scripts/engine_skills.py params $(if $(ENGINE),--only $(ENGINE),)

check-engine-params: ## CI: fail if committed engine params or the binaries manifest differ from what the skills generate
	python3 scripts/engine_skills.py params --check

check-engine-skill-flags: ## CI: fail when an engine skill documents a launch flag in its Hardware/Fork-only section that the generated params never emit and the skill never marks operator-only (issue #242)
	python3 scripts/check_engine_skill_flags.py check

engine-skill-flag-report: ## Print the documented-vs-emitted flag census for every engine skill (issue #242)
	python3 scripts/check_engine_skill_flags.py report

check-engine-coverage: ## CI: fail if a shipped servable engine has no buildable CI image cell (disabled, no linux, no params) and no recorded exception
	python3 scripts/engine_coverage.py check

engine-coverage-report: ## Print every shipped engine and whether CI builds it, is deliberately not an image, or is an unbuilt exception (issue #771)
	python3 scripts/engine_coverage.py report

check-engine-source: ## CI: fail if a cell claims a source build (prebuilt=false) but its install steps only download a wheel/archive
	python3 scripts/engine_source_guard.py check

check-engine-capabilities: ## CI: every engine→arch and engine→format claim in the tree (skill backends/formats, params variants, ternary tensor routing) is a docs-cited subset of data/engine-capabilities.json (issue #1214)
	python3 scripts/check_engine_capabilities.py check

check-engine-docs: ## CI: every capability-mapper engine has a row in the docs/ENGINES.md Servable/Backends table (mapper subset of docs, never exact equality, issue #3444)
	python3 scripts/check_engine_capabilities.py check-docs

engine-docs-report: ## Print the mapper-vs-docs engine census from docs/ENGINES.md (issue #3444), never fails
	python3 scripts/check_engine_capabilities.py report-docs

engine-capabilities-report: ## Print the docs-cited engine capacity census (data/engine-capabilities.json) and every mismatch, never fails
	python3 scripts/check_engine_capabilities.py report

engine-source-report: ## Print the source-vs-prebuilt census of every engine x arch cell, and every tracked exception
	python3 scripts/engine_source_guard.py report

check-engine-launchers: ## CI: fail when a ~/bin/llgenie-engine-* launcher names a different image tag than the committed params compute (a stale launcher silently runs an older pinned engine; issue #842; CHECK_REGISTRY=1 also fails a tag no manifest resolves)
	python3 scripts/check_engine_launchers.py check $(if $(BIN),--bin "$(BIN)",) $(if $(ARCH),--arch "$(ARCH)",) $(if $(CHECK_REGISTRY),--check-registry,)

engine-launchers-report: ## Print, per engine, the image tag this host's launcher carries next to the one the committed params compute (issue #842)
	python3 scripts/check_engine_launchers.py report $(if $(BIN),--bin "$(BIN)",) $(if $(ARCH),--arch "$(ARCH)",)

check-engine-serving-drift: ## HOST gate (NOT ci-unit): name each stale ~/bin launcher as SERVING DRIFT <engine> <old-tag> -> <committed-tag>, check GHCR, and fail on stale/unpublished drift (issue #3172)
	python3 scripts/check_engine_launchers.py drift $(if $(BIN),--bin "$(BIN)",) $(if $(ARCH),--arch "$(ARCH)",)

check-engine-pins-published: ## CI: fail when an engine THIS CHANGE repins is not yet published in the registry — a pin bump may merge only once its exact image tag resolves a manifest (issue #1622; PRE-BASE resolves via scripts/base_ref, issue #925; no engine repinned => green and no network; ALL=1 sweeps the WHOLE committed fleet — every enabled cell's exact tag, red on any committed manifest unknown, issue #2190); the same scope also probes each git-ref pin's SOURCE commit upstream, red when it 404s (issue #3529)
	python3 scripts/check_engine_pins_published.py check $(if $(BASE),--base "$(BASE)",) $(if $(ALL),--all,)
	python3 scripts/check_engine_pins_published.py check-sources $(if $(BASE),--base "$(BASE)",) $(if $(ALL),--all,)
# Deliberately internal (no ## help line): the committed-set sweep's own routable hook is the
# @pytest.mark.network live test in tests/test_check_engine_pins_published.py (ci-network pipeline,
# issue #1000), so this target exists for a manual/all-new-backend call, never a CI gate that would
# red a normal PR on any temporarily-unpublished cell.

check-engine-pins-valid:
	python3 scripts/check_engine_pins_published.py check --all
	python3 scripts/check_engine_pins_published.py check-sources --all

engine-pins-await: ## CI: await the engine image producer THIS lane started (engine-build-pr-trigger) before the pins gate reads GHCR — the ordering `needs:` cannot express across workflows (issue #3051). Bounded by ENGINE_PINS_AWAIT_SECONDS (default 0 = one lookup, no wait); read-only (never dispatches, re-triggers or re-runs); never reddens: the verdict belongs to make check-engine-pins-published, which reports PINS-PENDING for a ref the producer never published in the window (no engine repinned => green, no lookup)
	python3 scripts/engine_pins_await.py $(if $(BASE),--base "$(BASE)",) $(if $(SECONDS),--seconds "$(SECONDS)",) $(if $(WORKFLOW),--workflow "$(WORKFLOW)",)

engine-pins-published-report: ## Print the engines this change repins vs the base and their published-tag set (issue #1622)
	python3 scripts/check_engine_pins_published.py report $(if $(BASE),--base "$(BASE)",)

engine-build-pr-trigger: ## CI: dispatch engine-build push=true per repinned CELL (engine=<id> arch=<variant>) THIS change repins and await each verdict — the "will" arm of the pin-bump gate (issue #1633; cell granularity #2590; PR_BASE/BASE resolves the base; HEAD names the live head so dispatches queued for a superseded head are expired first, issue #5053; a cell whose producer is already queued at that head is awaited, never re-dispatched, issue #5060; a run whose own head is no longer the branch head dispatches nothing, issue #5060; no cell repinned => green, hermetic, nothing dispatched; --dry prints the plan)
	python3 scripts/engine_build_trigger.py check $(if $(BASE),--base "$(BASE)",) $(if $(BRANCH),--branch "$(BRANCH)",) $(if $(HEAD),--head "$(HEAD)",) $(if $(DRY),--dry,)

engine-build-pr-trigger-report: ## Print the (engine, arch) cells this change repins and the dispatch plan (never dispatches; issue #1633, #2590)
	python3 scripts/engine_build_trigger.py report $(if $(BASE),--base "$(BASE)",)

check-model-links: ## CI: prove every committed model/GGUF link a test depends on resolves (static, no network; LIVE=1 probes the real Hub via tests/hub_probe — the ONE liveness authority, issue #1000; LIMIT bounds a live sweep)
	python3 scripts/check_model_links_liveness.py check $(if $(LIVE),--live,) $(if $(LIMIT),--limit $(LIMIT),)

model-links-report: ## Print every committed model/GGUF link the tests depend on, with its caller (issue #1000)
	python3 scripts/check_model_links_liveness.py report


engine-gate-report: ## Print what each engine cell will actually prove (flag-proven / device-exempt / disabled) from the committed params, before any image is built (issue #625)
	python3 scripts/engine_gate_report.py

build-engine-base: ## Build the shared toolchain base for BACKEND (cpu|cuda|rocm|vulkan). Internal-only: the engine lane folds the base into each cell build as a stage and no CI lane publishes the tag (issue #5022); PUSH=1 is the manual publish act
	@test -n "$(BACKEND)" || { echo "Usage: make build-engine-base BACKEND=cpu|cuda|rocm|vulkan [PUSH=1]"; exit 1; }
	python3 scripts/engine_image.py build-base "$(BACKEND)" $(if $(FORCE),--force,) $(if $(PUSH),--push,)

check-engine-base-cache: ## Prove each base image's buildx layer-cache ref is keyed by the base Dockerfile content hash (a base bump starts a fresh cache namespace, never the fixed `:buildcache`) — hermetic, no container; the same proof runs in the unit suite (`make test-unit`)
	$(TEST_RUN) python -m pytest tests/test_engine_skills.py::test_build_base_uses_a_content_keyed_cache_ref -p no:cacheprovider -q

refresh-base-pins: ## Resolve the digest each upstream base image currently serves into containers/base-pins.json, so a patched distro snapshot moves the content-addressed base tag (issue #4984)
	python3 scripts/base_pins.py refresh

check-base-pins: ## CI: every base ref a base Dockerfile renders carries a digest pin — an unpinned floating tag is how a frozen apt snapshot survives for months (issue #4984); hermetic
	$(TEST_RUN) python -m pytest tests/test_base_pins.py -p no:cacheprovider -q

.PHONY: refresh-base-pins check-base-pins


build-engine: ## Build ENGINE's image for one backend from its generated Dockerfile (ARCH=cpu|cuda|rocm|vulkan; FORCE=1 = rebuild with --no-cache, ignoring the layer cache and a stale base; PUSH=1 = publish the hash tag, :<arch> and :latest)
	@test -n "$(ENGINE)" || { echo "Usage: make build-engine ENGINE=<id> [ARCH=cpu|cuda|rocm|vulkan]"; exit 1; }
	python3 scripts/engine_image.py build "$(ENGINE)" $(ARCH_ARGS) $(if $(FORCE),--force,) $(if $(PUSH),--push,)

run-engine: ## Run ENGINE's image: OpenAI API on 127.0.0.1:$(PORT)/v1 as llm-local (MODEL=<path under ~/models | HF id>)
	@test -n "$(ENGINE)" -a -n "$(MODEL)" || { echo "Usage: make run-engine ENGINE=<id> MODEL=<path|hf-id> [ARCH=] [PORT=11434]"; exit 1; }
	python3 scripts/engine_image.py run "$(ENGINE)" $(ARCH_ARGS) --model "$(MODEL)" --port "$(PORT)"

test-published-engine: ## Issue #102: pull ENGINE's ARCH image AS PUBLISHED (no build, digest == :ARCH; with MOVING=0 the pinned tag is measured alone — PR-scoped leg, issue #178) and verify the engine BINARY answers -h/--version (issue #2319). The engine-build CI gate is binary-only — it never starts a server. The serving conformance test is HOST-only: `make test-engine-host ENGINE=<id> ARCH=<arch> [MODEL=...]` (or the explicit `--serve` tier `make test-engine-serve`), run manually by the llgenie-engine-improver with the smallest model that fits. `python3 scripts/engine_capability.py serve ENGINE ARCH` reports whether an arch may serve at all; the checkout's chat-testable decision is no longer part of the CI gate.
	@python3 scripts/published_engine.py --engine "$(ENGINE)" --arch "$(ARCH)"

# internal seams for scripts/published_engine.py (issue #2675): the entry point runs these
# three make steps in order; the pull and the engine_test-wrapped binary test stay make
# targets so the ARCH_ARGS / CI_HOME / engine_test seams remain make macros with their exact
# expansions. No `##` help line on purpose (test-unit-network precedent, issue #1000).
published-engine-pull:
	python3 scripts/engine_image.py pull-published "$(ENGINE)" $(ARCH_ARGS) $(MOVING_FLAG)

engine-alias-move: ## Issue #2996: move one cell's :<VARIANT> GHCR alias to a committed pin digest by manifest re-point (docker buildx imagetools create — no build, no engine run). ENGINE=<id> VARIANT=<backend> SUFFIX=<exact-tag-suffix> DIGEST=sha256:<64hex>; prints [alias-move] MOVED only when the post-move alias digest equals the pin digest.
	@python3 scripts/engine_alias_move.py --engine "$(ENGINE)" --variant "$(VARIANT)" --suffix "$(SUFFIX)" --digest "$(DIGEST)"

check-engine-cache-namespace: ## Issue #2891: prove hermetically that the build seam's buildx registry cache refs track the content hashes the image tags carry — base refs `<basehash>-buildcache`, cell refs `<pin8>-<content-hash>-<variant>-buildcache`; a base/cell content change must start a NEW namespace, unchanged content must replay the same one.
	$(TEST_RUN) python -m pytest tests/test_engine_cache_namespace.py -p no:cacheprovider -q

published-engine-binary:
	@mkdir -p "$(CI_HOME)"
	$(call engine_test,LLGENIE_PUBLISHED_PULLED=1 LLGENIE_TEST_ENGINE="$(ENGINE)" LLGENIE_TEST_ARCH="$(ARCH)") \
		python3 -m pytest -q -p no:cacheprovider tests/test_published_engine_binary.py
	@$(CI_HOME_CLEAN)
	@echo "[published] $(ENGINE)/$(ARCH) binary verified (-h/--version); the serve conformance test is host-only (make test-engine-host, issue #2319)"

push-engine: ## Push ENGINE's image to GHCR only after its binary FILE answers the version/help flags it documents: <registry>/<name>:<pinned-hash-arch> and :<arch> (MOVING=0 publishes the pinned tag only — PR-scoped producer run, issue #178)
	@test -n "$(ENGINE)" || { echo "Usage: make push-engine ENGINE=<id> ARCH=cpu|cuda|rocm|vulkan"; exit 1; }
	python3 scripts/engine_image.py push "$(ENGINE)" $(ARCH_ARGS) $(MOVING_FLAG)

stop-engine: ## Stop ENGINE's running container
	@test -n "$(ENGINE)" || { echo "Usage: make stop-engine ENGINE=<id>"; exit 1; }
	python3 scripts/engine_image.py stop "$(ENGINE)" $(ARCH_ARGS)

ci-engine-images: ## Monitor the CI engine-image jobs for the current branch (builds run in CI, not locally)
	@python3 scripts/engine_image.py ci-status $(if $(WATCH),--watch,) $(if $(RUN),--run $(RUN),)
# Per-engine x arch shortcuts, e.g. `make build-engine-vllm-cuda`,
# `make build-engine-llama.cpp-prism-rocm`, `make run-engine-ollama-cpu MODEL=…`.
# The last dash-separated word is the arch (cpu|cuda|rocm|vulkan).

build-engines: ## Build every engine x variant the committed params declare, in PARALLEL — all engines, or ENGINE=<id>, or ARCH=<backend>, or both (JOBS= parallel builds, default: nproc; VERIFY=1 also runs each built image's binary test; FORCE=1 rebuilds every row from scratch, ignoring the layer cache)
	@JOBS="$(if $(JOBS),$(JOBS),$$(getconf _NPROCESSORS_ONLN 2>/dev/null || echo 4))"; \
	rows=$$(python3 scripts/engine_image.py matrix --json --ci $(if $(ENGINE),--engine "$(ENGINE)",) $(if $(ARCH),--arch "$(ARCH)",)) || exit 1; \
	printf '%s' "$$rows" \
	  | python3 -c 'import json,sys; [print(r["engine"]+" "+r["variant"]) for r in json.load(sys.stdin)["include"] if r["engine"] != "none"]' \
	  | xargs -r -P "$$JOBS" -n 2 sh -c '$(MAKE) build-engine ENGINE=$$0 ARCH=$$1 $(if $(FORCE),FORCE=1,) $(if $(PUSH),PUSH=1,) $(if $(VERIFY),&& $(MAKE) test-engine-image ENGINE=$$0 ARCH=$$1,)' || exit 1

generate-build-engine-params: generate-engine-params ## Alias of generate-engine-params

engine-bump-plan: ## Issue #107: which engines moved upstream (git ls-remote only; ENGINE=<id> to scope)
	@$(PY) scripts/engine_bump.py plan $(if $(ENGINE),--engine $(ENGINE),)

engine-derive: ## Issue #107: derive build params for ENGINE at SHA (or its pin) from the upstream tree (no LLM)
	@test -n "$(ENGINE)" || { echo "Usage: make engine-derive ENGINE=<id> [SHA=<sha>] [OLD_SHA=<sha>]"; exit 1; }
	@$(PY) scripts/engine_bump.py derive "$(ENGINE)" $(if $(SHA),--sha $(SHA),) $(if $(OLD_SHA),--old-sha $(OLD_SHA),)

engine-bump: ## Issue #107: pin ENGINE to its latest upstream commit + derive + apply + regen (no push)
	@test -n "$(ENGINE)" || { echo "Usage: make engine-bump ENGINE=<id>"; exit 1; }
	@$(PY) scripts/engine_bump.py bump "$(ENGINE)"

engine-bump-daily: ## Issue #107: plan -> bump every moved engine (DRY=1 prints the plan, no writes)
	@$(PY) scripts/engine_bump.py bump-daily $(if $(DRY),--dry,)

engine-bump-pr-body: ## Issue #3050: render the engine-bump lane's PR body AND its commit-text acceptance mirror from one seam (ENGINE/REF/OLD/NEW/RUN/OUT required; COMMIT_OUT/AUTHOR/REPO_SLUG/REVIEW_FILE/HARD_FAIL/DEPS optional)
	@test -n "$(ENGINE)" -a -n "$(REF)" -a -n "$(OLD)" -a -n "$(NEW)" -a -n "$(RUN)" -a -n "$(OUT)" || { echo "Usage: make engine-bump-pr-body ENGINE=<id> REF=<ref> OLD=<old-sha> NEW=<new-sha> RUN=<gh run id> OUT=<body path> [COMMIT_OUT=<path>] [AUTHOR=...] [REPO_SLUG=...] [REVIEW_FILE=...] [HARD_FAIL=...] [DEPS=...]"; exit 1; }
	@$(PY) scripts/engine_bump_pr_body.py --engine "$(ENGINE)" --ref "$(REF)" --old "$(OLD)" --new "$(NEW)" --run "$(RUN)" --out "$(OUT)" $(if $(COMMIT_OUT),--commit-out "$(COMMIT_OUT)",) $(if $(AUTHOR),--author "$(AUTHOR)",) $(if $(REPO_SLUG),--repo-slug "$(REPO_SLUG)",) $(if $(REVIEW_FILE),--review-file "$(REVIEW_FILE)",) $(if $(HARD_FAIL),--hard-fail "$(HARD_FAIL)",) $(if $(DEPS),--deps "$(DEPS)",)

engine-bump-restamp: ## Issue #3054: re-render every OPEN `chore/engine-bump-*` PR body through the #3050 composer, stamp it with make bot-stamp-body and write it through the guarded make bot-body-write seam — never a raw `gh pr edit`; classifies each bump against the pin main actually carries (pending/landed/superseded) and closes an overtaken bump with that pin as the evidence instead of re-stamping it. DRY unless APPLY=1; closes nothing unless CLOSE_SUPERSEDED=1 [REPO=<owner/name> APPLY=1 CLOSE_SUPERSEDED=1 OUT_DIR= DEFERRED="<engine>=<issue> ..."]
	@$(PY) scripts/engine_bump_restamp.py --repo "$(GH_REPO)" $(if $(filter 1,$(APPLY)),--apply,) $(if $(filter 1,$(CLOSE_SUPERSEDED)),--close-superseded,) --out-dir "$(if $(OUT_DIR),$(OUT_DIR),/tmp/engine-bump-restamp)" $(foreach d,$(DEFERRED),--deferred "$(d)")

engine-bump-commit-restamp: ## Issue #3076: restamp a bump lane's COMMIT acceptance block from the measured run proof BEFORE push, using the same composer that renders the PR body (stub tokens are refused); subject and non-acceptance paragraphs are byte-preserved [ENGINE=<id> RUN=<run id> COMMIT_FILE=<path> COMMIT_OUT=<path> IMAGE_RUNS="<id> ..."]
	@test -n "$(ENGINE)" -a -n "$(RUN)" -a -n "$(COMMIT_FILE)" || { echo "Usage: make engine-bump-commit-restamp ENGINE=<id> RUN=<gh run id> COMMIT_FILE=<path> [COMMIT_OUT=<path>] [IMAGE_RUNS=\"<id> ...\"]"; exit 1; }
	@$(PY) scripts/engine_bump_restamp.py --commit-in "$(COMMIT_FILE)" --commit-out "$(if $(COMMIT_OUT),$(COMMIT_OUT),$(COMMIT_FILE))" --engine "$(ENGINE)" --run "$(RUN)" $(foreach r,$(IMAGE_RUNS),--image-run "$(r)")

list-engine-images: ## List every engine x arch variant (CI=1: only CI variants, JSON=1: GitHub matrix JSON; CHANGED=<ref> keeps only images whose tag differs from it)
	@python3 scripts/engine_image.py matrix $(if $(CI),--ci,) $(if $(JSON),--json,) $(if $(CHANGED),--changed $(CHANGED),)

engine-build-matrix: ## The JSON matrix the dispatched engine-build workflow builds: every engine x variant at its committed pin (ENGINE=<id>, ARCH=<backend> narrow it; CI variants only)
	@python3 scripts/engine_image.py matrix --json --ci $(if $(ENGINE),--engine "$(ENGINE)",) $(if $(ARCH),--arch "$(ARCH)",)

engine-headroom-report: ## CI: print each producer cell's disk floor and runner label, derived from the base image the cell pulls (issue #6341)
	python3 scripts/engine_cell_headroom.py report

check-engine-headroom: ## CI: fail when a producer cell declares no base image, so its headroom cannot be derived (issue #6341)
	python3 scripts/engine_cell_headroom.py check

.PHONY: engine-headroom-report check-engine-headroom

test-engine-image: ## GPU images on GPU-less CI: run tests/test_engine_version.py (entrypoint `version`; needs a GPU to serve)
	@test -n "$(ENGINE)" || { echo "Usage: make test-engine-image ENGINE=<id> ARCH=cuda|rocm|vulkan"; exit 1; }
	python3 scripts/engine_image.py test-image "$(ENGINE)" $(ARCH_ARGS)
	@mkdir -p "$(CI_HOME)"
	$(call engine_test,LLGENIE_TEST_ENGINE="$(ENGINE)" LLGENIE_TEST_ARCH="$(ARCH)") \
		python3 -m pytest -q -p no:cacheprovider tests/test_engine_version.py
	@$(CI_HOME_CLEAN)

test-engine: ## Run ENGINE's image: the engine binary smoke (the DEFAULT, deterministic gate, never a 1200 s serving wait). Serve conformance is the explicit --serve tier: `make test-engine-serve` (issue #1717)
	@test -n "$(ENGINE)" || { echo "Usage: make test-engine ENGINE=<id> [ARCH=cpu-portable]"; exit 1; }
	python3 scripts/engine_smoke.py "$(ENGINE)" $(ARCH_ARGS) --image

test-engine-serve: ## ENGINE's image: binary smoke AND the serving conformance tier (run the image, assert /v1/model+llm-local answers via the OpenAI SDK) — the --serve opt-in (issue #1717)
	@test -n "$(ENGINE)" || { echo "Usage: make test-engine-serve ENGINE=<id> [ARCH=cpu-portable]"; exit 1; }
	python3 scripts/engine_smoke.py "$(ENGINE)" $(ARCH_ARGS) --image --serve

engine-smoke: ## Install ENGINE via its skill: the engine binary smoke (DEFAULT, deterministic; serving is the --serve tier). `--serve` adds the full serve+whether the skill launch line answers llm-local on a HOST entry point (issue #1717)
	@test -n "$(ENGINE)" || { echo "Usage: make engine-smoke ENGINE=<id> [BACKEND=cpu]"; exit 1; }
	python3 scripts/engine_smoke.py "$(ENGINE)" $(ENGINE_ARGS)

test-engine-host: ## Serve ONE engine's published image against a MODEL that fits host VRAM and the engine supports: parameterized as ENGINE=<id> ARCH=<arch> MODEL=<model> (issue #1322). Host use drives it ONE engine at a time (sequential, never parallel — GPU contention); the engine-build workflow's LAST step expands the supported (engine x arch) cells into a PARALLEL matrix keyed off the runner's own arch types. When MODEL is omitted the engine's smallest supported model is served. A GPU-less runner skips the GPU legs with a documented reason (#1240) and never reddens them. Never builds an image — only pulls the published one and runs it.
	@python3 scripts/engine_host_test.py $(if $(ENGINE),--engine $(ENGINE),) $(if $(ARCH),--arch $(ARCH),$(if $(HOST_ARCH),--arch $(HOST_ARCH),)) $(if $(MODEL),--model $(MODEL),) $(if $(PORT),--port $(PORT),) $(if $(TIMEOUT),--timeout $(TIMEOUT),)

engine-detect: ## Is ENGINE installed? Runs the skill's detect (ENGINE=<id> [BACKEND=])
	@test -n "$(ENGINE)" || { echo "Usage: make engine-detect ENGINE=<id> [BACKEND=cuda]"; exit 1; }
	python3 scripts/engine_skills.py detect "$(ENGINE)" $(ENGINE_ARGS)

# ---- helpers ------------------------------------------------------------

test-engine-bump-live: ## The PINNED engine's release archive: list, classify, checksum, download, run — the version is read from the engine's params at run time, never a literal (issue #830)
	$(TEST_RUN) python -m pytest tests/test_engine_bump.py::test_derive_reports_the_live_release_archives tests/test_engine_bump.py::test_the_pinned_release_is_native_archives tests/test_engine_bump.py::test_the_pinned_release_archive_unpacks_and_runs -p no:cacheprovider -q

# hermes-agent needs Python >=3.11, it pins its own 3.12 (gguf venv + test image are 3.11): the guard
# gets its own Python 3.12 venv, built by make on any host (Linux, macOS, CI). It lives
# outside the repo: tests/test_agents_read.py rejects a hermes module imported from the repo.

test-native-engine: ## Apple-Silicon host: REAL native TensorFold install/update/reuse through the llgenie pick (real uv, isolated tool dir)
	# issue #114: a Metal engine runs natively (Metal cannot run in a container), so
	# this runs on the macOS arm64 host with the gguf venv python, never in the test image.
	@$(NATIVE_GUARD) env -u PYTHONPATH $(PY) -m pytest tests/test_native_engine_real.py -p no:cacheprovider -q -s


test-native-engines: ## Apple-Silicon host: make install for EACH native-Metal engine (litert, mlx, ollama, tensorfold) in its own environment: skill install at the pin, start script version, tiny model served on Metal + "hi" (issue #120)
	@$(NATIVE_GUARD) env -u PYTHONPATH $(PY) -m pytest tests/test_native_engines.py -p no:cacheprovider -q -s


test-native-engine-serve: ## Apple-Silicon host: + `llgenie --select 1 --engine tensorfold` downloads, installs and serves on Metal, answers "hi"
	@$(NATIVE_GUARD) env -u PYTHONPATH LLGENIE_NATIVE_SERVE=1 $(PY) -m pytest tests/test_native_engine_real.py -p no:cacheprovider -q -s


test-native-engine-light: ## Apple-Silicon host: the lightest TensorFold model (Qwen3.5-9B MLX 4-bit) via the llgenie start script: serves on Metal + "hi" when TensorFold's plan fits this host, else the budget refusal (7 GB CI runner)
	@$(NATIVE_GUARD) env -u PYTHONPATH $(PY) -m pytest tests/test_native_engine_light.py -p no:cacheprovider -q -s


ci-wait-engine-images: bash-check ## Host/consumer helper (issue #169): wait until every image `make install` pulls for ARCH is published; names and fails on a tag that never appears. No longer a CI gate: ci-install is product-only and the engine-build producer installs the just-published image directly (#1027). macOS pulls no engine image (issue #120).
ifeq ($(HOST_OS),Darwin)
	@echo "ci-wait-engine-images: macOS pulls no engine image (issue #120), nothing to wait for"
else
	python3 scripts/install_engine_launchers.py --wait-published $(if $(ARCH),--arch $(ARCH),) $(if $(ENGINES),--engines $(ENGINES),)
endif


ci-engines: bash-check ## Per-backend engine install for a host (BACKEND=cpu|cuda|rocm|vulkan|metal -> make test-install-published / each native-Metal engine + \"hi\" via scripts/ci_engines.py). No longer a CI stage: the engine install/serve test lives in the engine-build producer (#1027).
	@test -n "$(BACKEND)" || { echo "Usage: make ci-engines BACKEND=cpu|cuda|rocm|vulkan|metal"; exit 1; }
	python3 scripts/ci_engines.py $(BACKEND)


engine-capability-serve: ## Does ENGINE declare ARCH in engine-capabilities.json archs (issue #1214)? The serve-vs-flags decision (issue #1748): exit 0 -> the engine may serve on this arch (serve-leg/host-verify run), exit 1 -> binary-flags-only (never serve), exit 2 -> usage (ENGINE/ARCH). The workflow gates its serve legs on this target so every CI command is a make target, not an inline script (AGENTS.md).
	@test -n "$(ENGINE)" -a -n "$(ARCH)" || { echo "Usage: make engine-capability-serve ENGINE=<id> ARCH=<arch>"; exit 2; }
	@python3 scripts/engine_capability.py serve "$(ENGINE)" "$(ARCH)"


test-engine-stage: ## CI engine-image post-build test, ONE step for every image: TEST=serve -> binary flags (make test-engine-image) AND the engine binary smoke (make test-engine, the --image path's DEFAULT gate — never a serving readiness wait, issue #1717); TEST=detect -> binary flags only (make test-engine-image). The OpenAI-serving conformance tier is the explicit --serve opt-in (make test-engine-serve / the push serve-leg), and the workflow's serve legs run only for cells whose engine declares the arch (serve-vs-flags decision, issue #1748).
	@test -n "$(ENGINE)" -a -n "$(ARCH)" || { echo "Usage: make test-engine-stage ENGINE=<id> ARCH=<arch> TEST=serve|detect"; exit 1; }
	@case "$(TEST)" in \
	  serve)  $(MAKE) test-engine-image ENGINE="$(ENGINE)" ARCH="$(ARCH)" && \
	          $(MAKE) test-engine ENGINE="$(ENGINE)" ARCH="$(ARCH)" ;; \
	  detect) $(MAKE) test-engine-image ENGINE="$(ENGINE)" ARCH="$(ARCH)" ;; \
	  *) echo "[test-engine-stage] TEST must be serve or detect, got '$(TEST)'"; exit 1 ;; \
	esac


registry-cache-orphans: ## Report GHCR cache tags whose fixed-name namespace was superseded by the content-keyed cache refs (#2891/#2911) — candidates derived from ci_images.IMAGES + engine_skills.BACKENDS + engine_image.matrix() (issue #2914)
	@python3 scripts/registry_cache_orphans.py report

registry-cache-gc: ## Delete the superseded fixed-name cache tags the report lists, then verify zero remain (issue #2914). EXPLICIT human-side action only — never wired into a workflow (the main pipeline stays tests-only, #2701; registry deletion is a human-side action, #746)
	@python3 scripts/registry_cache_orphans.py gc --yes

registry-tag-gc: ## Report the GHCR versions the committed fleet no longer names (a bump moves a tag and nothing retires the old one); GC=1 deletes them, PACKAGES=<a,b> restricts the sweep, OWNER=<ns> pins the namespace, ALL=1 adds the token's own namespace. EXPLICIT human-side action only, like `registry-cache-gc` (#2914, issue #4984)
	@python3 scripts/registry_tag_gc.py $(if $(filter 1,$(GC)),--delete,) $(if $(PACKAGES),--packages "$(PACKAGES)",) $(if $(OWNER),--owner "$(OWNER)",) $(if $(filter 1,$(ALL)),--all-namespaces,)

check-engine-distro-refresh: ## CI: every engine stage that pulls an upstream base must `apt-get upgrade` before it installs — otherwise the base's frozen distro snapshot ships through every rebuild (issue #4984); hermetic
	@python3 scripts/check_engine_distro_refresh.py

.PHONY: registry-cache-orphans registry-cache-gc registry-tag-gc check-engine-distro-refresh


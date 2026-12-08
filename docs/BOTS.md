# Bots, CI and verification

Measured 2026-12-10 against `origin/main` `b30dd302e02e2305ec3409ce18e590c09208ffd8`.
<!-- fleet-measure: profiles=13 workflows=39 docs=11 entity-pages=13 make-targets=527 -->


How llgenie's automation works: which bot does what, how a leg runs (Hermes project skills),

which credential reaches which shell, how the transcript is redacted, and how a green PR is

merged. The user guide is `README.md`; the code map is `docs/ARCHITECTURE.md`; each change's

own record is a dated note in `agent-wiki/` with its own row under `docs/changes.d/` — one row per
file, rendered into `CHANGES.md` by `make changes-index` (issue #934).

`CHANGES.md` is the fleet's one contended rendered file. A change PR adds its fragment and never
edits `CHANGES.md`, but a merge that lands before a fork re-renders can still conflict on the
single shared table. The resolution is always the same shape — **take base + re-render** — so it
is one command, not a rebase (issue #1103):

    make changes-resolve              # take origin/main's CHANGES.md, re-render from the
                                      #   merged fragments, stage for the merge to commit
    make changes-resolve BASE=other   # take a different base's version

`changes_index.py resolve` runs exactly `git checkout <base> -- CHANGES.md` then the renderer
(what `make changes-index` runs), then `git add`. Determinism is unchanged: the committed table
still equals the render of the merged fragments, so the `committed == rendered` invariant (issue
#1063) holds at every commit. The documentation lane refreshes `CHANGES.md` (`make changes-index`);
a conflicted one is repaired with `make changes-resolve` — never merged by hand.


The sections below follow the legs in the order a change travels: pipeline and skills, the
implementer, credentials and redaction, review and merge, the architecture bot, failure handling,
manual dispatch, verification/CI, contributor rules, and the guards that keep the bots apart.

[Issue implementer](#the-issue-implementer-issue-248) · [Secrets](#no-secret-value-reaches-a-log-283) ·

[Code review](#the-code-review-bot-issue-269) · [Merge](#a-green-conflict-free-pr-is-merged-by-ci-issue-482) ·

[Architecture bot](#the-architecture-bot--docsarchitecturemd-follows-the-code-issue-449) ·

[Run-failure reactor](#the-run-failure-reactor-issue-286) · [Dispatching by hand](#dispatching-a-bot-by-hand-issue-276) ·

[Verification and CI](#verification-loop--ci-containerized--same-everywhere) · [Contributor rules](#documentation-is-part-of-the-change-issue-257) ·

[Trigger guard](#who-may-start-a-bot-or-publish-the-trigger-guard) · [Isolation](#how-the-bots-stay-out-of-each-others-way)

### Bots sync with upstream `main` before they start work (issue #303)

A bot never works from a stale base:

- `make bot-sync-main` — fetch upstream `main` and **reset the working tree to it**. The
  **implementer** runs this before it picks an issue, so the branch it pushes is based on the
  latest `main` rather than on whatever `actions/checkout` happened to have when the run began.
- `make bot-sync-branch` — fetch upstream `main` and **rebase the checked-out PR branch onto it**.
  The **fix-bot** runs this before its repair loop, so a green repair is green on top of current
  `main`. Exit code **2** means the branch does not rebase cleanly: it is reported and left alone,
  because resolving that conflict is the **rebase-bot's** job (`make rebase-bot`, issue #246).
- Both fail loudly if `main` cannot be reached — a bot that cannot sync must not start. The
  fix-bot pushes with `--force-with-lease` afterwards, because a sync rewrites history; if another
  bot pushed meanwhile the push is rejected instead of clobbering it.
- The **fix-bot** repairs a PR whose head is the base repository **or the fork its token may push
  to** (`make fix-bot-sweep OWN_FORK=andyholst`, issue #340). Every llgenie PR is opened from the
  fork, so without the allowlist the sweep passed over every PR and repaired nothing; the branch is
  now checked out from — and pushed to — the PR's own head remote.
- **The fix-bot is MANUAL-ONLY** (owner directive 2026-11-08, #2293). It used to be woken by the
  failure it repairs: `fix-bot.yml` ran on `workflow_run` for `CI` (issue #538) and on its own hourly
  `schedule`. Both auto-triggers are gone — a red PR is surfaced to a human, not auto-repaired — so
  the bot starts only on `workflow_dispatch`, by a person (or by the run-failure-reactor, itself a
  human dispatch). A re-added non-dispatch trigger fails `make check-workflows` (#2293). Up to **5**
  attempts per head (`FIX_ROUNDS`/`rounds`, counted by the PR's `fix(bot):` commits); a failure this
  runner cannot reproduce (a macOS-only job, a GPU-only image test) is repaired from the captured log
  and marked **UNVERIFIED** — CI re-runs and re-triggers, so a real flake is retried instead of being
  dropped because a Linux check was green.
- **A failed run whose PR already landed is not a failure** (issue #629). The run-failure-reactor
  answers an empty `number=` (exit 0, "nothing to repair") and routes nothing. The merge gate keeps
  the opposite reading: `make auto-merge-resolve` still **fails loudly** when nothing resolves, because
  a green PR must never be silently dropped. One resolver (`scripts/resolve_run_pr.py`,
  `--allow-none`), two documented answers.

Driven by `scripts/bot_sync_main.sh`; `tests/test_bot_sync.py` runs the rules through a real
scratch git repository.

### Every target is declared `.PHONY` (issue #392)

`make` runs a recipe when no **file** carries the target's name, so a target that produces no such
file must be in the `.PHONY:` block — otherwise any file named after it (a left-over scratch file, a
checkout on a case-insensitive filesystem) shadows it and make prints `make: 'test-env' is up to
date.` while running nothing. That is a green run that verified nothing, so `make check-wiring` now
compares the `.PHONY` blocks of `Makefile` and `tools/Makefile` against every target they define and
fails naming each undeclared one; `make wiring-report` prints the declared / recorded / undeclared
counts. A target that genuinely writes a file of its own name is exempt — but only as a dated decision
under `not_phony` in `tests/fixtures/host-only-wiring.json`, which is refused without a reason and
reported stale once the target is declared or gone.

### Every `.PHONY` entry names something that runs (issue #883)

The declaration works in both directions, and only one was checked: a `.PHONY` key whose recipe is
gone (the debris a union resolution leaves when one side's commit is dropped) passed every gate. It
is not a loud failure either — because the name IS declared phony, `make <name>` prints
`make: Nothing to be done for '<name>'.` and exits **0** (measured; the same name with no `.PHONY`
entry fails `No rule to make target`, exit 2). That is the #392 hazard made permanent: a green no-op
that needs no file to shadow it. So `make check-wiring` now asserts the reverse direction too — every
`.PHONY` entry must name a target with a recipe, an inline `;` command, or at least one prerequisite
(a declared alias such as `loop: loop-harness` / `all: generate-requirements venv-install`). A key
with no target at all, and a key whose target has neither a recipe nor a prerequisite, are both
errors; every offender is named in the same pass, so one edit fixes the set. On `main` (measured at
`7e99e199`) there are zero offenders: the four recipe-less keys are all aliases. `make wiring-report`
prints the can-run / no-target / runs-nothing counts.

`make sync-registry` vendors a **normalised** copy of upstream's store (issue #687): `formats`
restricted to the vocabulary, a non-format name restated from the row's repo/id, a duplicate id
dropped — printed, one note per change — while every model row upstream lists is kept, because a
name heuristic cannot tell a finetune from a run on one box. The `registry-sync` workflow runs `make sync-registry` weekly (cron `19 5 * * 1`,
Monday 05:19 UTC), regenerates the quant catalog (`make sync-quant-catalog`), the
trend-list matrix (`make render-trend-list-matrix`) and the per-engine gap
(`make render-engine-skill-gap`), and opens a PR when any of those files changed.
The matrix fixture is the review of the new list: one block per architecture, card
size, and RAM size, in README order, with the server `llgenie --matrix` would put
first. A sync that updates `data/models.json` and leaves the fixture stale fails
`make test-unit`.

A changed store also opens **one** issue that states what changed (issue #704):
`make sync-change-issue` renders `make registry-change-report` — `generated_utc` old → new,
added/removed/renamed model ids, new and gone engines, the `formats` vocabulary, every contract change
(required keys, new `backend` enum values), the README row changes and the derived-table counts — into the
issue shape, labelled `agent:implement`, with a checklist of what llgenie must now do. The workflow runs
it with `if: always()`, so the issue exists even when a gate reds and the PR step is skipped: it is what
the landing change is written from (#677/#693). The body carries a marker for the store's
`generated_utc`, so a re-run updates that issue instead of filing another.

A **green** sync PR is reviewed into its own work item (issue #709). `make registry-review-brief` is
deterministic and offline: it reads the open `chore/registry-sync` PR and every check bucket, and — only
when every check is green — renders the VRAM selection check: for each `(arch, vram, ram)` the trend list
is built from, the models that fit that card and, per model, the server `rank_engines()` puts first with
its measured t/s. It reports `slower-than-class` (the named server is not the fastest of its own rank
class), `no-engine` (a listed model no image can run), `unmeasured` (a named server with no figure) and
`empty-tier` (a card that lists nothing).

Before either outcome, `brief()` checks the checkout against the open sync PR: when the full
checked-out HEAD differs from that PR's `headRefOid` — a `gh pr checkout` swallowed under
`continue-on-error` — it emits `action=refuse` / rc=2, names both shas and files nothing: no review
table, no agent leg and no issue (#3338). `refuse` is a third path, distinct from `skip` (no green
PR) and `review` (green PR with a matching head); all three are deterministic and offline.

The one agent leg runs under `.hermes/skills/registry-sync-review/SKILL.md` and writes `registry-review.md`
only: the issue title and a body in this repository's issue shape, quoting the measured numbers. Then
`make registry-review-publish` files ONE issue labelled `agent:implement`, keyed by the store's
`generated_utc` (`<!-- registry-sync-review: <utc> -->`), editing it on a re-run and linking the store's
change report (#704) instead of repeating it. Every secret-spending step in
`registry-sync-review.yml` is gated on the brief's `action == 'review'`, so a dispatch with no green
PR costs nothing — measured on `main@2cbfb11`, `make registry-review-brief` prints `action=skip` (no open
sync PR) and still renders 92 `no-engine` findings over the 80 cases, on three models
(`nemotron-3.5-lightning-30b-a3b`, `glm-5.3-flash`, `llama-3.1-8b`), each listed on an architecture no
engine image can run it on.

#### The unit gate is hermetic: live-Hub work has its own target (issue #438)

`make test-unit` is the gate every change runs, so nothing in it may leave the machine. Three tests
used to: two answered every link in the README's trend table and in the vendored registry, the third
downloaded a model's full GGUF from the Hub. On 2026-10-21 a run sat inside that download for five minutes while pytest's
`faulthandler_timeout` printed a stack dump — and still reported `4911 passed`, because a dump is not a
verdict — and the link test later went red on a Hub `429` while the tree was fine.

Those three node ids are now **de-selected** from the gate by exact node id (the `deselect` roster in
`tests/fixtures/unit-suite.json`, a dated decision with a reason and its owning target — never a `-k`
expression) and run by:

```bash
make test-hub-live    # the trend/registry links answer, and a missing model really downloads
```

`tests/test_hub_live_target.py` pins both halves: the node ids are out of the gate, the target names
exactly them (and is `.PHONY`), every de-selection still names a test that exists, and each reason names
the target that runs it.

`tests/test_strata_download.py` is the same class of work and is kept out the same way (issue #437: the
macOS runner's `git fetch` of Strata's pinned commit exited 128 and turned the gate red with nine errors
while the tree was fine). It fetches that commit over git, pip-installs the engine's requirements, reads
the live Hub and runs Strata's real `serve/server.py`, so the whole file is recorded in the roster's
`excluded` — a dated decision with its reason, issue, date and owning target — and run by:

```bash
make test-strata-live    # Strata's pinned commit is fetched, its GGUF choices come from the live Hub,
                         # and its real server answers "hi" on /v1/chat/completions
```

A live read that stays IN the gate asserts the invariant it exists for, never a value upstream may
rename or remeasure: the litertlm download plan pins the format and repo (not the build's file name) and
the live-registry ranking case pins "the raw maximum is not the recommendation" (not that some engine is
still unskilled) — both reddened every PR when upstream moved (issue #575).

The Strata live tier derives what it expects from the pin it has just fetched, never from a list in the
test: the families the pinned `setup.py` declares with no `hf` must equal the map's `hub: false` set
(empty at v0.1.43, `nvfp4` at v0.2.11). The hermetic side locks the family SHAPE instead — Hub-hosted
(`repo` + `revision` + `subdir`, no `hub` key) or explicitly not-Hub (`hub: false`, no repo), never
both, never neither — because the v0.1.43 snapshot test red the *correct* v0.2.11 bump on
`nvfp4 unexpectedly marked not-Hub` (PR #605).

`tests/test_strata_live_target.py` pins that boundary hermetically: the file is out of the gate the
aggregator computes, `make test-strata-live` names it and is `.PHONY`, the roster entry names issue #437
and its target, and the file still carries the live work the decision describes.

An upstream engine with no llgenie skill is left out of the startup list (no
image). That omission has to be a **decision**: `data/unsupported-engines.json`
records, per engine, `decision` (`not-shipped` | `deferred`), the `decided` date,
a `reason` and the tracking `issue` — 8 engines are recorded today
(`make engine-skill-gap` prints them, `make render-engine-skill-gap` writes the
per-engine view into `data/engine-skill-gap.json`). An engine upstream adds with
no skill and no entry is **new and unresolved**: `make check-engine-skill-gap`
fails naming it, and the sync opens one tracking issue per new engine, so the gap
is a linkable work item instead of a log line. That issue is created **in the bots' queue**: the sync
passes no `--label` on the create — it is silently dropped on the runner path — and labels the issue
through `POST repos/<repo>/issues/<n>/labels`, then reads the labels back and **fails the step** when
`agent:implement` is missing (`gh issue edit --add-label` is GraphQL `addLabelsToLabelable`, which the
runner's PAT refuses outright — measured on registry-sync run 40682255828; #724/#757). Its body names
`make engine-skill-scaffold ENGINE="<registry name>"` — the target that writes
`skills/engines/<id>/SKILL.md` from the registry's own entry (engine, repo URL, backends) and leaves
every upstream fact it cannot prove EMPTY, so `make skills-validate` names the remaining work instead of
a guessed pin building. The one key it does derive is `os:`: the same backend evidence decides it —
`Metal` alone is `darwin` (a native Apple-Silicon engine, never an image), Metal plus a Linux backend
is `darwin` + `linux`, no Metal is `linux` — and the scaffold's own to-do list states which evidence
produced the value, so a wrong one is corrected from the pinned repo rather than guessed (issue #772).

**Who runs the scaffold: the issue-bot, before the agent starts.** `scripts/issue_implementer.py
dispatch` (the `make issue-bot-dispatch` step of `issue-bot.yml`) recognises a tracking issue by the
title `engine_skill_gap.issue_title()` gives it, runs `engine_skill_scaffold.scaffold()` for that
engine, and appends a `## Scaffold` section to `issue.md` naming the file it wrote, the backends and
what is still empty — so the implement leg starts from a correctly shaped skill instead of a blank
page, deterministically rather than by the agent remembering to. A dry dispatch writes nothing, and a
plain issue gets neither the section nor a file. An engine the vendored store no longer names is
reported in that section instead of failing the run (the issue is then stale, not unworkable).
`data/engine-skill-gap.json` also
names the models no engine can offer at all, so a model cannot vanish from the
list unnoticed. `make skills-validate REGISTRY=data/models.json
UNSUPPORTED=data/unsupported-engines.json` tolerates the recorded decisions per
engine and still fails on an undecided one.

**The sync job carries the new engine; ci-unit refuses it (issue #683).** A store that first names an
engine llgenie does not ship must still be able to land, or the data that names the engine never
arrives and the issue that would decide it never opens. So `registry-sync.yml`'s check step runs that
same command with `ALLOW_NEW_ENGINES=1`: every shipped skill is still validated against the registry
it is about to be read with, a recorded decision is still honoured, and a **new** engine is named
(`[skills-validate] NOTE: … carried`) instead of failing the job. The step right after opens one
tracking issue per new engine, and `make check-engine-skill-gap` in `ci-unit` is what keeps the
resulting sync PR red until each engine ships a skill or gets a dated decision. Measured before this
(2026-10-26): upstream went 23 → 106 models and 8 → 40 engines, `skills-validate` exited 1 with 16
new engines, and no sync PR had landed since 2026-10-13.

That spawn step runs with `if: always() && steps.diff.outputs.changed` (issue #758): a store naming an
unshipped engine is exactly the store whose check step reds, so gating the spawn on that step's
success used to suppress the one work item that explains how to un-red it (measured: run
`40554900569` — check failed with `36 failed, 14486 passed`, the change issue ran, the spawn and the
PR step had no log at all). Its recipe re-checks the store diff and exits before `make`, so a
no-change run still files nothing, and `Open / update the sync PR` keeps its change-only condition: a
file whose checks did not pass is never pushed.

#### The weekly lane also checks the Hermes model chain against the live catalog (issue #2930)

`agents/hermes-base-config.yaml` pins the model chain (issue #2929) by catalog id with
catalog-copied `context_window` budgets — but a synthesized `:free` variant can leave the catalog,
and then every bot leg that hops to that alias dies at 404 with no alarm. `check-agent-model-catalog`
is the LAST step of the `registry-sync` sync job (a red finding must not forfeit the sync PR the job
just opened, the #775 lesson):

```bash
make check-agent-model-catalog [DRY=1] [CATALOG=<json>] [REPO=<owner/repo>]  # chain vs GET /v1/models; files ONE issue on drift
```

It reads the chain from the config itself (primary, every alias, every `fallback_providers` entry),
GETs `https://inference-api.nousresearch.com/v1/models` — public, measured 2026-11-19: HTTP 200
without any auth header, so the step carries no secret — and exits 0 only when every declared id is
listed AND its budget equals the published `context_length`. Findings file exactly one
`agent:implement` issue through the one renderer (`issue_body.render`, marker first line
`<!-- agent-model-catalog-check: chain-membership -->`), deduped by a body SEARCH of open issues
(#2848) and updated on later weeks via REST PATCH + read-back (#2673), never duplicated. A transport
failure exits 3 and files nothing: an unreadable catalog is not news.

The `engine-bump` workflow runs on its **own** cron (weekly,
Monday `23 6 * * 1`, separate from the registry sync) and pins every engine skill
to the latest upstream commit, opening a PR per changed engine (issue #107):

```bash
make engine-bump-plan [ENGINE=<id>]   # which engines moved upstream (git ls-remote only)
make engine-derive ENGINE=<id> [SHA=] # derive build params from the upstream tree (no LLM)
make engine-bump ENGINE=<id>          # pin + derive + apply + regen (no push)
make engine-bump-daily [DRY=1]        # plan -> bump every moved engine; DRY=1 prints only
make engine-bump-pr-body ENGINE=<id> REF=<ref> OLD=<old-sha> NEW=<new-sha> RUN=<gh run id> OUT=<path> \
                                      # the bump lane's PR body AND its commit-text acceptance mirror, rendered
                                      # from one seam so the PR gates can read them (issue #3050)
make engine-params-review-brief ENGINE=<id>   # the engine's own docs at its pin + current params -> params-review-in.md
make engine-params-review ENGINE=<id>         # Hermes reviews them against those docs (proposes only cited -D flags)
make engine-params-review-apply ENGINE=<id>   # validate proposals (flag AND quote must be in the upstream file),
                                              # apply accepted ones to the skill, regenerate, write the PR section
make test-engine-bump-live            # the pinned TensorFold release archive: list, classify, checksum and RUN it.
                                      # engine-bump.yml runs this after make engine-bump writes the new pin,
                                      # and only for the tensorfold row. ci.yml does not.
make test-hub-live                    # the two live-Hub checks kept OUT of `make test-unit` (issue #438):
                                      # the README's trend links answer, and a missing model really downloads
make test-strata-live                 # the Strata download/serve checks kept OUT of `make test-unit`
                                      # (issue #437): the pinned commit is fetched over git, the GGUF
                                      # choices come from the live Hub, and Strata's real server answers
```

**The derived params are also reviewed against the engine's own documentation (issue #583).** The
bump proves the params *compile*; it cannot prove they are *right for this engine version and this
arch* — the derive is structural (CMake options, renames, recipe `-D` flags, toolchain pins), so a
flag upstream's docs now recommend but the old params never had is invisible to it. After
`make engine-bump` and before the PR opens, the bump job runs the three targets above:
`engine-params-review-brief` writes `params-review-in.md` (the engine's README/`docs/`/backend recipe/
`CMakeLists.txt` at the pinned sha, plus the params this repo builds with), the `engine-params-review`
agent leg (Hermes, project skill `.hermes/skills/engine-params-review/`) writes `params-review.md` as
one `PROPOSE <backend> <-DFLAG> DOC <path> "<quote>" WHY <reason>` line per documented parameter, and
`engine-params-review-apply` decides. The brief is a **ranked, bounded selection** of that tree, not all
of it (issue #597): benchmark/example/fixture trees never enter, the flag-proving files (root
`CMakeLists.txt`, `Dockerfile*`, `docker/**`) are taken first within their own share (45 KB), the rest is
ranked by build relevance — `option(`, `-D`, `CMAKE_`, `CUDA_ARCHITECTURES`, `GPU_TARGETS`, `cmake`,
`cuda`, `rocm`, `hip`, `torch`, `pip install`, `apt-get` — up to 80 KB, and the brief states how many
files the budget left out (`strata` went from 1.8 MB / 424 sections to 81 KB / 8, with its
`docs/AMD_HIP.md` and `docs/DETAILS.md` still in). **The host stays the writer**: a proposal is applied only when
its backend is one the engine builds, the named file exists at the pin, the flag's `NAME` is in it and
the quoted evidence is a substring of it. Anything else is dropped and listed in the PR body under
`Documentation review`, together with what was applied and from which document. A review that
proposes nothing says so; a review that fails never blocks the bump (the PR still opens).
The `engine-bump-rebase` workflow (daily cron `41 5 * * *`, issue #208) keeps
those open `chore/engine-bump-*` PRs current with the latest `main`: it finds
every open engine-bump PR and, when one is behind `main`, forward-merges the
latest `main` into it and force-with-lease-pushes it back — automatically, and
only when the merge applies cleanly (a conflict is left for a human). It reuses
the SAME sync logic via the shared module
`scripts/engine_bump_sync.py` (imported by `scripts/engine_bump_rebase.py`), so
there is no duplicated implementation. Run it locally with
`python3 scripts/engine_bump_rebase.py --dry` to preview without pushing.
Its collaborator guard sends `Authorization: Bearer <token>` with `TOKEN`
set to `secrets.GITHUB_TOKEN`, the same header `engine-bump` uses.

`make engine-bump-restamp` is the HOST remediation leg for the bump PRs a wave already opened
(issue #3054): it re-reads every open `chore/engine-bump-*` PR, re-renders each body through the
`engine_bump_pr_body` composer, stamps it through the `make bot-stamp-body` authority and hands it to the
guarded `make bot-body-write` seam — never a raw `gh pr edit`. Every bump is classified against the pin
`main` carries today: `pending` (main still on the old pin) is the only one re-stamped, `landed` /
`superseded` (main already holds or moved past that pin) closes with main's live pin as the comment
evidence, and an engine whose pin cannot be read is reported as `unknown-pin` instead of guessed. It runs
DRY and writes nothing until `APPLY=1`; closes additionally need `CLOSE_SUPERSEDED=1`, and drafts land in
`OUT_DIR`. It carries no CI clock on purpose: rewriting an open PR body on a schedule is the host's act,
and the #3050 composer already covers every future wave at render time (`tests/test_engine_bump_restamp.py`).

`make engine-bump-commit-restamp` is the producer-side twin (issue #3076): the engine-bump lane calls
it between `git commit` and `git push` so the COMMIT acceptance block carries the same measured
`rc=0 run=<id>` proof as the PR body. It replaces only the `## Acceptance:` block, byte-preserves the
subject and every other paragraph, and refuses to write when a draft stub survives. A self-amending
commit cannot name its own final sha, so the commit mirror cites the run id while the PR body keeps
the head-stamped clauses the composer writes there.

Before that commit, and only when both the old sha and the new sha are known,
the bump reads `requirements.txt`, `pyproject.toml`, and `Dockerfile` with
`git show <sha>:<path>` and keeps the names the new pin added (issue #186).
A release move compares the old tag's tree to the new tag's tree. A name
already at the old tag is not installed as new. One fixture runs that bump
through the pin and `make generate-engine-params`, and the test reads the
Dockerfile that command wrote. A pin that only removes packages prints those
names. The bump does not commit.

## The target table is generated from the Makefile's help lines (issue #681)

Every automation target this page names (`make <name>`) is listed below with the Makefile's own
`##` help text — the same text `make help` prints — so a reworded help line cannot leave this
page quietly stale. `make check-docs` compares the block against what the generator produces and
fails naming `make bots-targets-index`, the command that rewrites it; `make bots-targets-report`
prints the table without touching the page. Membership is decided by
what the PROSE of this page names, never by the table itself; the render and the check call one
generator function (`scripts/check_docs.py::bots_table`).

`make verify-bot-outcome` is the shared bot-outcome backstop (issue #3124): every outcome step
that would write a success/fixed marker calls it first, and a run with no durable changed path
ends non-success instead of reporting a fix.

<!-- bots-targets:begin -->
| target | what it does (the Makefile's `##` help line) |
|---|---|
| `make acceptance-head-flag` | Dry-run: classify proven shas in BODY against HEAD and re-tick a stale sha only when the recorded command exits with the recorded rc (issue #3374). APPLY=1 rewrites BODY. Does not commit, push, or edit a pull request. |
| `make acceptance-head-flag-install` | Copy scripts/acceptance_head_flag.py onto the host script paths (issue #3374). Host-only. The copies are mirrors of the tree file. |
| `make agent-fetch` | Fetch one URL with the masked Firecrawl key and write its text to OUT=path (URL= required; runs INSIDE the agent image) |
| `make agent-jev-preflight` | Prove the JEV engine is active in the agent image; every bot workflow runs it with NERVE_REQUIRE=1, so a job whose engine is off does not start. NERVE_GATE_SKIP_PROVIDER=1 skips the live provider call; the report is REDACTED before it prints (issue #359) |
| `make agent-profiles-report` | Print every host-agent profile with its SOUL.md size, its skills and its standing rules, then every finding (issue #791) |
| `make agent-rule-sync` | Dry-run: compare each llgenie profile AGENTS.md with the repository file and each SOUL.md with agents/<profile>/SOUL.md (issue #3377). APPLY=1 copies AGENTS.md and a soul that would not drop a live line. Does not touch skills and does not pass --force. |
| `make agent-shell-keys-check` | Prove every credential a container receives is visible in the AGENT's shell (Hermes strips provider keys from its terminal tool, issue #358); AGENT_SHELL_CHECK_KEYS= narrows it to the keys this job has; the report is REDACTED before it prints (issue #359) |
| `make agents-budget-baseline` | after a lane shrinks an instruction file, re-record the debt so the ratchet's floor moves down with it (issue #6205) |
| `make agents-budget-report` | CI: print the instruction-corpus census — AGENTS.md bytes, every SOUL.md line count, every SKILL.md char count, and which files sit over their ceiling with a grandfathered baseline (issue #6205) |
| `make all-pipelines-sweep` | CI: umbrella sweep — enumerate the tree's workflows, dispatch + await every dispatchable one (except itself), report every disabled one and the `N ok · M failed · K disabled` summary (issue #1102; REPO= owner/repo, REF= the branch to dispatch at) |
| `make architecture-bot-doc` | Rewrite the architecture doc with Hermes INSIDE the agent image from the brief (DOC=; the doc is the ONLY writable file); the transcript is REDACTED (issue #449) |
| `make arm-auto-merge-report` | Show the open PRs that carry no auto-merge intent yet, with their author and mergeable state (issue #912) |
| `make auto-merge` | Merge a PR ONLY when this run is green and the PR is conflict-free: state OPEN, mergeable MERGEABLE, mergeStateStatus CLEAN (no conflicts, not behind, not blocked), head pinned to HEAD_SHA, no do-not-merge label; then verify what it closed (PR= REPO= HEAD_SHA= from ci.yml; APPROVE=1 approves a green review-blocked PR with the other allowed identity; DRY=1 prints the decision; TRIGGER_GREEN=1 asserts the trigger run concluded green at the head, so a stale ci-verdict.yml artifact row is not a block, issue #2991; CLOSURE_STEP=1 exits on the merge decision alone and emits `landed=` for a separate closure step, issue #5024) |
| `make auto-merge-explain` | Print why a PR was (or was not) auto-merged: state, mergeability, merge state, review decision, author and the verdict — writes NOTHING (PR= REPO= [HEAD_SHA=]) |
| `make auto-merge-recheck` | Re-evaluate deferred PRs, and any concluded-green head no sweep ever decided — a cancelled or preempted sweep is retried without a push (REPO= [MAX=50] [DRY=1] [RECORD=<issue>] [CROSS=1]) (issues #545, #2101, #2652) |
| `make auto-merge-resolve` | Resolve the open PR a finished CI run belongs to (REPO= RUN_ID= HEAD_OWNER= HEAD_BRANCH=): writes `number=<n>` to $GITHUB_OUTPUT, treats a 404/error body as no answer and falls back to the fork head search, and fails loudly when nothing resolves (issue #508) |
| `make bot-body-write` | Write NEW=<pr body file> onto PR=<n> ONLY if it preserves every section/proven tick the LIVE body carries — the guarded bot body-write seam (issue #2131): reads the live body through gh, refuses a write that would drop a heading or a ticked `(proven: …)` item (logs the skip and comments the PR naming the section), writes nothing when equal, writes only a preserving rewrite; REPO= defaults to GH_REPO |
| `make bot-preflight` | Fetch origin/main, fast-forward a behind checkout, and record the AGENTS.md this run is measured against (issue #792); when the working diff touches agents/<profile>/, surfaces the #1724 SYNC-line obligation (BODY=<prospective PR body> refuses a missing/mis-cited SYNC line, issue #1782) and prints the measured SYNC-BLOCKED line for a truncated tree copy (ISSUE=<n> names the tracking issue, issue #2097); since #3465 BODY=<prospective PR body> also refuses a product-code range that adds no openspec/changes/<name>/ file and names no ACTIVE change in a parseable OPENSPEC: <name> line (exit 1; WARN with no body, silent for docs-only/human-only), reusing CI's #1807 verdict from check_pr_hygiene.pr_openspec_change_findings |
| `make bot-stamp-body` | Stamp BODY=<pr body file> in place (or into OUT=) with the `AGENTS:`/`BASE:` pair measured at origin/main — the ONE stamp authority every bot PR producer calls before `gh pr create`/`gh pr edit`, so a bot PR never opens unstamped (issue #2050); BASE=/REFS= name the main ref a producer's checkout actually stands on |
| `make bot-sync-branch` | Fetch upstream main and rebase the checked-out PR branch onto it before repairing (issue #303); exit 2 means the rebase conflicts and is left to the rebase-bot |
| `make bot-sync-main` | Fetch upstream main and reset the working tree to it, so a NEW branch starts from latest main (issue #303); fails loudly when main cannot be reached |
| `make bot-verdict` | Post a bot review verdict at one head on a PR (a marker comment, never an approval; deduped per head+verdict): VERDICT=approve\|changes HEAD=<sha> RUN=<run id> REPO= PR= [REVIEWER=] [NOTE=] [DRY=1] (issue #852); RUN is the Actions run id that measured that head (#1551) |
| `make bots-targets-index` | Render the docs/BOTS.md target table between the bots-targets markers; check-docs reddens a stale one (the stale verdict itself ships inside check-docs, which CI already runs — issue #681) |
| `make bots-targets-report` | Print the generated docs/BOTS.md target table (each named target paired with its Makefile ## help line — issue #681) |
| `make changes-index` | Render CHANGES.md from the one-row-per-change files in docs/changes.d/ (never edit CHANGES.md by hand; one row per file is what keeps two open PRs from conflicting — issue #934) |
| `make changes-resolve` | Repair a CHANGES.md merge conflict: take BASE's file (default origin/main) and re-render from the merged fragments, then stage it (issue #1103; BASE=<ref>) |
| `make check-agent-model` | CI: fail when the model chain in agents/hermes-base-config.yaml drifts from what scripts/agent_model_pin.py referees — order, budgets, wiring, seams, or a `-m` bot call is back (issue #405 → #2929) |
| `make check-agent-model-chain` | CI (publish-agent-image, pre-build): fail RED when the hop the fleet boots on (`model.default`) is absent from the live catalog or refused by the endpoint — the primary hop is named before the image is built instead of surfacing as `hermes exited 2` in the smoke (issues #6238, #6380) |
| `make check-agent-profiles` | CI: fail when a listed host-agent profile has no SOUL.md, a skill's frontmatter name disagrees with its directory, a skill names a missing reference, exceeds the 100,000-character skill-writer limit, or carries a secret value, a SOUL.md dropped a standing rule — searched in the file's own voice, so a QUOTED rule satisfies nothing — or a file, or a whole skill directory, exists only in the live profile with no counterpart in the tree (issue #791, #922, #1069, #1086, #2084) |
| `make check-agent-profiles-ratchet` | CI: refuse committed-tree findings past the recorded baseline (tests/fixtures/agent-profiles-baseline.json) — live-alone drift is excluded so a clean lane greens on a drifted host, but the fleet tree cannot rot silently (issue #1090) |
| `make check-agent-skills` | CI: fail when a bot leg does not preload its project skill, names a missing one, or carries a rulebook inline instead of a pointer (issue #577) |
| `make check-agents-budget` | CI: fail when an instruction file crosses its budget for the first time, or grows past the grandfathered row in data/agents-budget-baseline.json — the ratchet allows shrinkage only (issue #6205) |
| `make check-claim-reader` | CI: fail when a LIVE file re-opens the run-liveness read outside scripts/bot_claims.py (the claim protocol is ONE reader; issues #799) |
| `make check-dispatch-forms` | CI: fail when a dispatchable workflow does not state the work it will do: name, documented dispatch inputs, header block, and the docs/BOTS.md table |
| `make check-docs` | CI: fail when a user-facing (## help) make target is undocumented, a recorded exception is stale, an agent-wiki/ note references no issue or has no index row in docs/changes.d/, or README.md carries change history (issues #257, #678, #934) |
| `make check-engine-headroom` | CI: fail when a producer cell declares no base image, so its headroom cannot be derived (issue #6341) |
| `make check-engine-skill-gap` | CI: fail when a registry engine has no skill and no dated decision in data/unsupported-engines.json, or when data/engine-skill-gap.json is stale |
| `make check-fleet-docs-freshness` | CI: fail when a fleet document carries no measurement line, or when a count it asserts no longer matches the tree (issue #6217) |
| `make check-fleet-map` | CI: fail when a manifest lane owns no make target the Makefile defines, when a fleet document cites a `make` target `make -qp` does not define, or when a workflow dispatches a profile absent from agents/manifest.json (issue #6213) |
| `make check-fleet-roster` | CI: fail when a profile in agents/manifest.json is absent from docs/ARCHITECTURE.md's `## Host lane fleet` roster (SUBSET check, no live profiles in CI — issue #3106) |
| `make check-fleet-sop` | CI: fail when docs/FLEET-SOP.md is missing a section in pipeline order, a manifest lane has no row, the SOP cites a make target the Makefile does not define, a doc link resolves to no file, or docs/ARCHITECTURE.md and README.md stop linking it (issue #6212) |
| `make check-holds` | CI: fail when an open PR carries `do-not-merge` with no resolving issue named anywhere (issue #948) |
| `make check-host-space` | Host: refuse a /tmp worktree or container build when the shared tmpfs is below the headroom threshold (<20% space OR <50k inodes free) — the planner's preflight before dispatch (issue #1583) |
| `make check-import-roots` | CI: fail when a test file carries its own `sys.path` entry or imports a `scripts/` module bare — a ratchet against the recorded counts (issue #796) |
| `make check-issue-bodies` | CI: fail when a producer hand-builds an issue body, a body misses a section or puts `## Technical` anywhere but last, an acceptance criterion is absent, or AGENTS.md / the issue skills lost the rule (issue #745) |
| `make check-lane-scope` | fail when a branch commits agent scratch — a `.review-records/` or `cache/` file, or a script at the repository root (issue #6563) |
| `make check-issue-producer-survey` | CI: fail RED when a producer files one issue per event without routing its rows through the shared umbrella in scripts/issue_batch.py (issue #6549) |
| `make check-module-names` | CI: fail when a LIVE file spells the retired CLI module name instead of scripts/llgenie_serve.py (the old spelling belongs to the deprecated shim and the dated history only; issues #251, #573, #812) |
| `make check-pr-acceptance` | CI: fail when a merged PR closes an issue whose `## Acceptance criteria` carries an unmarked `- [ ]` item, or when the PR body ticks a criterion the linked issue still has unchecked (issue #1792) — verification only, it never ticks boxes (that stays #1644, the verdict-gated write-back); the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589) and the LIVE linked issue at merge time, and with the squash commit range (PR_BASE/PR_HEAD) so a `(closes #N)` that lives ONLY in the squash text GitHub's native close reads is held too (issue #1815); with PR_NUMBER it reads the LIVE trusted verdict trail on that PR, so a criterion proven by an approve verdict at the current head reports `proven-awaiting-writer` instead of red (issue #2187) |
| `make check-pr-acceptance-body` | CI: fail when a PR whose OWN `## Acceptance criteria` checklist is the SOLE vehicle for its acceptance record (an engine-bump PR that closes no issue, #2352) carries an unticked `- [ ]` box at its current head, or a `- [x]` box naming no re-producible run id / command+rc+sha — so auto-merge cannot arm on a ci-verdict that ignored an unticked box (measured #2267 merged 0/4 unticked with the pin unpublished at head); verification only, it ticks nothing; a PR that closes an issue is left to the issue-side `check-pr-acceptance`, and absence of a checklist to `check-pr-acceptance-form`; the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589), never from a hermetic chain |
| `make check-pr-acceptance-form` | CI: fail when a bot PR's body carries no own `## Acceptance criteria` `- [ ]` checklist — the owner's universal form rule (issue #1796): every issue a lane files AND every PR body it opens has a tickable acceptance section; verification/surface only, never a #1088 merge-blocker, never a tick (that stays #1644); the guard jobs call it with the LIVE PR body, never from a hermetic chain |
| `make check-pr-agents-line` | CI: fail when a bot PR's body omits or mis-cites the `AGENTS:` line (and its `BASE:` companion) whose rulebook is not reachable from both head and base (issues #792, #845) — the #792 AGENTS-preflight; the guard jobs call it with the LIVE PR body (same fetch as check-pr-closing, issue #1589), never from a hermetic chain |
| `make check-pr-authors` | CI: fail when a PR's commit is authored through an allowlisted email address, when a Co-authored-by trailer names anyone else, or when a producer commits off the allowlist (issue #345) |
| `make check-pr-commit-checkboxes` | CI: fail when a bot range's commit text carries an unticked `- [ ]` under an acceptance heading, or the PR body's declared acceptance items have no ticked `- [x]` mirror in the commits (issue #2519) — the guard job calls it with the LIVE PR body (same fetch as check-pr-agents-line), never from a hermetic chain; the auto-merge lane re-runs the same findings against the live commits before `gh pr merge` |
| `make check-pr-heads` | Warn (never fail) when an open PR's head lives in another repository, naming it with the reason and the remedy (issue #910) |
| `make check-pr-hygiene` | CI: fail when a producer's commit message or PR body is empty, a placeholder, a subject with no body, or when AGENTS.md lost the mandate (issue #313); also fail when a CHANGES.md row has no docs/changes.d/<stem>.md fragment or a note appears twice (issue #1063) |
| `make check-pr-openspec-change` | CI: fail when an implementing bot PR's final diff adds no `openspec/changes/<name>/` file and its body names no ACTIVE change it implements against (`OPENSPEC: <name>`) — the presence half #1807 (AGENTS.md MANDATORY change-first; `ci-openspec` only iterates EXISTING changes, so an openspec-empty implementing PR is otherwise CI-green); the guard jobs call it with the LIVE PR body, never from a hermetic chain. Reuses the existing openspec gates (openspec-validate-all / openspec-tasks-check own structure and ticks) — never weakened |
| `make check-pr-sync-line` | CI: fail when a profile-editing bot PR (a diff under agents/<profile>/) does not report its live re-sync in a `SYNC:` line — the owner's profile-propagation rule (issue #1724); the guard jobs call it with the LIVE PR body, never from a hermetic chain |
| `make check-pr-wiki-line` | CI: fail when a bot PR body carries no `Wiki:` line naming the agent-wiki pages the lane read (issue #6378) — the guard job calls it with the LIVE PR body, the same fetch as check-pr-agents-line |
| `make check-report-header` | CI: fail when a reporting leg emits a status header missing one of the six fields (`BOT <name>` · `working on #<id>` · `branch <ref>` · `since <hh:mmZ>` · `blocked on <x\|none>` · `next <y>`) — a report without an id, a branch or a run id is not a report (issue #1615) |
| `make check-report-hygiene` | CI: fail when a reporting leg blames ownership (another lane, someone else, this lane) without a @<sha> evidence anchor — evidence-or-silence (issue #1292) |
| `make check-strata-models-live` | Explicit upstream audit (not a CI job): clone Strata's pinned commit and compare the LIVE setup.py to the committed map |
| `make check-wiki-graph` | CI: fail when a [[wikilink]] resolves to no note, a frontmatter key/type/status/date is off-schema, the committed data/wiki-graph.json no longer matches the tree, or the orphan count grows past the recorded baseline (shrink-only ratchet, issue #6186) |
| `make check-wiki-index` | Fail RED when agent-wiki/index.md is missing, stale against the pages on disk, links a page that is gone, or when agent-wiki/log.md carries no dated entry (issue #6194) |
| `make check-wiki-lookup` | CI: fail when agent-wiki/ is missing, when the committed data/wiki-graph.json no longer matches the notes on disk, when the graph carries dangling links, or when a probe query returns nothing — retrieval that cannot answer is not memory (issue #6572) |
| `make check-wiki-schema` | CI: fail when an agent-wiki page breaks agent-wiki/SCHEMA.md — no title, no issue reference, a thin entity page, an archive page without `status: superseded`, or a record with no index fragment; the corpus that predates the contract is grandfathered in data/wiki-schema-baseline.json, so the debt can only shrink (issue #6193) |
| `make check-wiring` | CI: fail when a test/script is wired to no make target or only to one CI never runs, when a recorded host-only exception is stale, when a workflow calls a make target that does not exist, or when a `.PHONY` entry names no target or a target that runs nothing (issue #883) |
| `make check-workflows` | CI: fail when a YAML file's GitHub expression does not parse, when a YAML file lacks a trailing newline, when a workflow has no top-level name, when a `workflow_run` roster names a workflow that does not exist or leaves one unwatched, when the documented exemption count in `docs/SECURITY.md` differs from the `tests/fixtures/workflow-run-exemptions.json` roster or its count sentence is missing (#3168), and (chained) when actionlint's full ruleset — shellcheck or section syntax — reports any finding in `.github/workflows/` (issues #330, #349, #329) |
| `make ci-free-disk` | CI: free runner disk for the large engine images (Linux runner: drop preinstalled SDKs; macOS runner: report only) |
| `make ci-install` | CI job install (issue #1027): PRODUCT-ONLY — prepare the environment, install the llgenie tool (venv + launcher, no engine pull/test), then the installed llgenie dry run, the CLI arg surface and make uninstall, as separate steps. The inference-engine install-test lives in the engine-build producer's `test-engine-install`. macOS never runs a container. |
| `make ci-install-run` | make install, as-is (Linux: inside the test container; macOS: the 3.11 venv, no container) |
| `make ci-slow-rows` | CI: decide which heavy rows this run schedules — `linux / top-tier` runs on every non-PR event (push to main) and on a PR only with the `ci:slow` label (scripts/ci_slow_rows.py, issue #859) |
| `make ci-top-tier` | CI job top-tier: same targets on both OSes (venv on macOS, test image on Linux). CARDS (default TOP_TIER_CARDS: 16 GiB and 8 GiB) names every card the acceptance battery measures; the heavy serve/cli legs run once, on the primary card (issue #6201) |
| `make ci-unit` | CI job unit: hermetic unit tests + registry / skill / Strata / engine-param / quant-catalog checks |
| `make ci-wait-engine-images` | Host/consumer helper (issue #169): wait until every image `make install` pulls for ARCH is published; names and fails on a tag that never appears. No longer a CI gate: ci-install is product-only and the engine-build producer installs the just-published image directly (#1027). macOS pulls no engine image (issue #120). |
| `make dispatch-forms-report` | Print the dispatch table in docs/BOTS.md (generated from the workflow files; paste it between the dispatch-forms markers) |
| `make docs-report` | Show every user-facing make target as documented / missing / a recorded exception, and each agent-wiki/ note's issue references + its docs/changes.d/ index row |
| `make engine-build-pr-trigger` | CI: dispatch engine-build push=true per repinned CELL (engine=<id> arch=<variant>) THIS change repins and await each verdict — the "will" arm of the pin-bump gate (issue #1633; cell granularity #2590; PR_BASE/BASE resolves the base; HEAD names the live head so dispatches queued for a superseded head are expired first, issue #5053; a cell whose producer is already queued at that head is awaited, never re-dispatched, issue #5060; a run whose own head is no longer the branch head dispatches nothing, issue #5060; no cell repinned => green, hermetic, nothing dispatched; --dry prints the plan) |
| `make engine-bump` | Issue #107: pin ENGINE to its latest upstream commit + derive + apply + regen (no push) |
| `make engine-bump-commit-restamp` | Issue #3076: restamp a bump lane's COMMIT acceptance block from the measured run proof BEFORE push, using the same composer that renders the PR body (stub tokens are refused); subject and non-acceptance paragraphs are byte-preserved [ENGINE=<id> RUN=<run id> COMMIT_FILE=<path> COMMIT_OUT=<path> IMAGE_RUNS="<id> ..."] |
| `make engine-bump-restamp` | Issue #3054: re-render every OPEN `chore/engine-bump-*` PR body through the #3050 composer, stamp it with make bot-stamp-body and write it through the guarded make bot-body-write seam — never a raw `gh pr edit`; classifies each bump against the pin main actually carries (pending/landed/superseded) and closes an overtaken bump with that pin as the evidence instead of re-stamping it. DRY unless APPLY=1; closes nothing unless CLOSE_SUPERSEDED=1 [REPO=<owner/name> APPLY=1 CLOSE_SUPERSEDED=1 OUT_DIR= DEFERRED="<engine>=<issue> ..."] |
| `make engine-headroom-report` | CI: print each producer cell's disk floor and runner label, derived from the base image the cell pulls (issue #6341) |
| `make engine-skill-gap` | Show the unskilled-engine gap: shipped / known-unsupported / new-and-unresolved, the models that can never be offered, and the per-engine list |
| `make fix-loop-image` | Run the fix-bot loop inside the agent image (the same image the workflow uses); AGENT_IMAGE overrides the resolved ref, LOG=path also receives the REDACTED log (issue #359) |
| `make fleet-architecture-brief` | Read docs/ARCHITECTURE.md, agents/manifest.json and every lane SOUL.md into ONE brief (FLEET_BRIEF=; deterministic, no model, #3106) |
| `make fleet-architecture-publish` | File ONE deduped refined issue from the suggestions file, nothing when empty or an open issue already exists (REPO=; FLEET_SUGGEST=; STAMP=; DRY=1 previews; never merges — #3106) |
| `make fleet-architecture-suggest` | Hermes inside the agent image: read the brief and write ONLY the suggestions file (FLEET_BRIEF=/FLEET_SUGGEST=; never edits code — #3106) |
| `make fleet-docs-freshness-report` | CI: print the fleet-document census — each of the four fleet docs' `Measured <date> against <sha>` line and its asserted counts, re-derived from the manifest, the workflows, the docs tree and the entity pages — without failing (issue #6217) |
| `make fleet-map-report` | CI: print the fleet ownership map derived from the tree — per lane its make entry points, the gates it owns, the scripts it produces, the CI legs naming it and the lanes it hands work to — without failing (issue #6213) |
| `make fleet-map-table` | regenerate the SOP lane table's Entry point column from the derived fleet map, the repair step when make check-fleet-map names entry-point-drift (issue #6213) |
| `make fleet-sop-report` | CI: print the fleet SOP census — sections, lane rows, cited make targets and findings — without failing, so a report never blocks a merge (issue #6212) |
| `make generate-engine-params` | Regenerate containers/engines/params/*.json + binaries.json (binary file + documented flags per image) from the current engine skills (per engine x arch; ENGINE=<id> writes only that engine) |
| `make hermes-smoke` | Prove the alias the bots use can CALL A TOOL, inside the agent image: a terminal call that prints a per-run nonce, asserted from the session transcript (die in seconds, not after 20 min); the transcript is REDACTED before it prints (issues #359, #407) |
| `make implement-issue` | Implement issue.md with Hermes INSIDE the agent image (AGENTS.md is the authority; NOUS_API_KEY/GH_TOKEN from secrets; runs the gates; pushes nothing); the transcript is REDACTED before it prints (issue #359) |
| `make issue-bodies-report` | Show every issue producer, whether it renders through the one seam, the section order and the verdict |
| `make issue-bot-changed` | Did the implement step actually change the tree? Prints changed=true\|false, the bot's own run inputs excluded; exit 2 when git cannot read the tree (issue #428) |
| `make issue-bot-dispatch` | The issue-implementer's dispatcher: bounded cap (3/day) -> pick one labeled/ready issue -> claim -> write issue.md + branch (REPO= issue-bot.yml sets it; FORCE_ISSUE= pins a manual run: live vehicle skips green with one skip-reason line, no vehicle at the cap fails loud with one refusal-reason line; DRY=1 previews) |
| `make issue-bot-gates` | Run the FAST repository gates in order, stopping at the FIRST failure and naming it (lint, workflows, wiring, docs, PR hygiene, OpenSpec tasks): what the issue-bot runs after the implement step and BEFORE it pushes, so a bookkeeping red never reaches the PR (issue #475) |
| `make issue-bot-gates-check` | CI: fail when a ci-unit gate is classified neither fast nor deferred, a fast gate is unwired or not .PHONY, or the issue-bot's gate step is not between the change detection and the push (issue #475) |
| `make issue-bot-open-pr` | Open the draft-free PR linking ISSUE from BRANCH, its body built from the agent's pr-body.md + the commit's stat and titled from the issue (never merges; refuses a body with missing Issue:/Fix:/Benefit:/Technical: parts; REPO=/ISSUE=/BRANCH= from the workflow) |
| `make issue-bot-triage` | Hermes REVIEWS the issue (issue.md: body + the whole comment thread + the decision block) and writes its verdict to triage.md (implement \| refine \| close \| hold). No PR, nothing else touched; runs INSIDE the agent image; the transcript is REDACTED before it prints (issue #359) |
| `make issue-dedup` | Hermes decides whether the picked pair is the SAME defect (reads dedup-in.md) and writes dedup.md; no comment, no close, nothing else touched; runs INSIDE the agent image; the transcript is REDACTED before it prints (issue #553) |
| `make issue-evidence` | Pre-fetch the URLs an issue names so the agent reviews against real text: drives the ONE `agent-fetch` leg, capped, never fatal (ISSUE_FILE=, OUTDIR=fetched, MAX=3) |
| `make issue-producer-survey-report` | Print each issue producer's dedupe shape - per-event or per-class - so a scan that files one issue per event is visible before it becomes a storm (issue #6549) |
| `make issue-refiner` | Hermes REVIEWS the picked issue (reads refine-in.md: the thread + the review instruction) and writes its verdict to refine.md. No branch, no PR, nothing else touched; runs INSIDE the agent image; the transcript is REDACTED before it prints (issue #359) |
| `make lane-patch-id` | print the patch-id of this lane's change over origin/main (PR_BASE overrides the base, PR_HEAD the head) — write a proof as `(proven: <cmd> rc=0 at patch <id>)` and it survives a rebase of the same change, where a commit sha goes stale on every one (issue #6586) |
| `make lane-preflight` | Run the FAST gates before a host lane pushes, printing one line per gate and a final verdict; imports FAST_GATES from issue_bot_gates.py (one list) and refuses a dirty tree so the verdict describes the would-be-pushed head (issue #1058) |
| `make lane-scope-report` | print the files a branch adds against its base and name the ones outside its scope (agent scratch: `.review-records/`, `cache/`, a root-level `.py`) without failing (issue #6563) |
| `make lint` | Lint: fail closed if any tracked text file lacks a trailing newline, or a markdown heading is not preceded by a blank line |
| `make loop` | alias |
| `make monitor-triage-sweep` | Re-read every OPEN run-failure-reactor issue against the live MAIN-RED set (issue #3049): one SWEEP line per filing — superseded-by <run> when a newer completed main run of the same workflow replaced the red (a replaced red is history, not an incident, issue #3048), live newest-red=<run> when the workflow's newest completed main run is still a red, no-newer-run when the read holds no completed main run of that workflow after the filing; a filing a live claim already holds is skipped and counted in skipped-claim. Final line is the SWEEP-TALLY. DRY by default — prints the argv it would run and sends nothing; APPLY=1 posts the claim comment, the superseder/current-red comment, the close, and the claim release. It never reruns, re-dispatches, cancels or merges a pipeline (AGENTS: queue-pumping is forbidden) |
| `make nerve-profile-check` | Probe the rule the agent image build enforces: a nerve setting whose module the selected profile does not register is inert, so the build fails (issue #611) |
| `make openspec-image` | The OpenSpec CLI image: pull the published hash of openspec/Dockerfile (GHCR), else build it here (issue #117) |
| `make openspec-tasks-check` | Assert all ACTIVE OpenSpec changes have no unchecked task checkboxes (NAME=<change> to check one). Fails CI when a task is left `- [ ]`. Pure-python host-side (no container needed). |
| `make pr-authors-report` | Show every commit in the range with its author verdict, and the identity each producer assigns |
| `make pr-heads-report` | Show every open PR grouped by head repository, with the same-repo rule and why it is the rule (issue #910) |
| `make pr-hygiene-report` | Show every producer the PR/commit-message guard reads, and its verdict |
| `make profile-drift` | Fail when a tree copy is a PREFIX of the live rulebook (issue #928) — host-only: a CI runner has no live profiles, so this is the one finding that needs a caller where they exist |
| `make profile-drift-alarm` | The SCHEDULED caller for #928: run on a host with live profiles, file ONE issue on drift (exit 2 = could not compare, 3 = drift) |
| `make publish-ci-images` | CI job ci-images: build + push the test and OpenSpec images ONLY when their hash tag is not on GHCR yet. The AGENT image is NOT here: the default GITHUB_TOKEN is denied "Create organization package" for a brand-new package (the first llgenie/agent publish), so it goes out through publish-agent-image.yml with the owner PAT, deliberately and by hand |
| `make publish-scope-gates` | CI: publish one `scope/<gate>` check-run verdict per scope.yml gate, beside the aggregate `scope` row (scripts/ci_scope.py, issue #3354) — RESULTS=<path> holds gate=outcome lines, RUN_ID/HEAD_SHA/REPO name the head, RUN_URL is the details link; the target's exit status re-asserts the job's gate verdict |
| `make push-engine` | Push ENGINE's image to GHCR only after its binary FILE answers the version/help flags it documents: <registry>/<name>:<pinned-hash-arch> and :<arch> (MOVING=0 publishes the pinned tag only — PR-scoped producer run, issue #178) |
| `make queued-alarm` | Report jobs stuck in `queued` far too long (a runner that never picks them up, issue #254); COMMENT=1 delivers the report, DRY=1 previews it |
| `make rebase-bot` | Rebase ONE PR onto main (agent-resolved conflicts), verify the structure, then push --force-with-lease to the PR's head remote. Never merges. Needs PR=/HEAD_BRANCH= [HEAD_REPO=] [DRY=1] |
| `make rebase-bot-abort` | Abort a stopped rebase and return the tree to main, so the next decision in the same run starts clean (issue #462) |
| `make rebase-bot-agent` | Ask Hermes to resolve a stopped rebase (the conflict prompt arrives on STDIN); runs INSIDE the agent image; the transcript is REDACTED before it prints (issue #359). The caller grants/restores checkout ownership around this leg (issue #3258) |
| `make rebase-bot-sweep` | Which ONE open PR needs rebasing (BEHIND/DIRTY against main): prints action/pr/head_* and the reason for every pass-over (TARGET_PR=<n> aims the decision at that PR only, #2446); before the first pick also emits read-only deferred=stale-behind lines for unowned PRs at least 5 behind, copied verbatim into the persisted artifact with stale-behind=N (#3316 at d0d2cc7ea7efa14e92641ceed5b1e7b745120737) |
| `make reclaim-tmp-worktrees` | Host: reclaim /tmp worktree and probe-tree debris that is provably safe to delete — a tree is removed only when it is clean AND its HEAD is an ancestor of origin/main AND idle >= MIN_IDLE_MIN (issue #2141); DRY=1 by default and deletes/pins NOTHING (DRY=0 to act), FORCE=1 drops the on-main + idle tests but NEVER the dirty refusal and pins every novel head as refs/reclaimed/<name> before forced removal; SCAN_ROOT=/REPO=/MIN_IDLE_MIN=/BASE=/FORCE= override; root-owned leftovers are reported with the `sudo rm -rf <path>` remedy, never retried |
| `make registry-change-report` | Print what the working-tree vendored registry changed vs HEAD (models, engines, contract keys, derived tables) |
| `make registry-review-brief` | Is the sync PR green, and does the store name the highest-t/s server per card? -> registry-review-in.md (prints action=review\|skip and the findings count; read-only; REPO= picks the repo) |
| `make registry-review-publish` | File ONE issue labelled agent:implement from registry-review.md, keyed by the store's generated_utc — updates it in place for the same store (REPO=; DRY=1 previews) |
| `make render-engine-skill-gap` | Rewrite data/engine-skill-gap.json (per-engine status + the models only unskilled engines serve) from the vendored registry, the skills and the dated decisions |
| `make render-trend-list-matrix` | Rewrite tests/fixtures/trend-list-matrix.json from matrix(registry, vram, ram, arch) for the vendored registry, and record the Hub answers it read into tests/fixtures/hub-snapshot.json |
| `make report-header-report` | Show every reporting leg the header-guard reads and its verdict |
| `make report-hygiene-report` | Show every reporting leg the ownership-guard reads and its verdict |
| `make search-smoke` | Prove the masked web reach works: one real Firecrawl request with a hard budget, loud on 401/402/403 — never an empty result (BUDGET= chars, default 4000) |
| `make secret-output-report` | Show which files name a secret-shaped variable, and whether any prints it |
| `make secret-scan` | CI: fail when a credential VALUE is committed in the working tree (gitleaks, its own pinned image; a finding means remove it and rotate the key — never allowlist it) |
| `make skills-validate` | Validate every engine skill against the trending-local-llms registry (ALLOW_NEW_ENGINES=1: carry a new unshipped engine, for the registry-sync job only) |
| `make sweep-concurrency-report` | Report every scheduled workflow whose runs stack instead of superseding, with the measurement and the decision each one needs (issue #917) |
| `make sync-agent-profile` | Copy agents/<PROFILE>/ into that profile's Hermes home (PROFILE=<profile>; CHECK=1 compares instead of writing and names the first differing path; FORCE=1 bypasses the refusal for a live file edited after the commit — read the refusal before forcing, it exists for a reason — HERMES_PROFILE_HOME= overrides the destination — issue #791) |
| `make sync-change-issue` | Open ONE issue stating what a changed vendored registry changed — updates it in place for the same store (the sync job runs this; DRY=1 previews, REPO= picks the repo) |
| `make sync-quant-catalog` | Regenerate data/trending-quant-catalog.json + its test fixture (the HF class table llgenie's pick reads) from the REAL registry + live Hub (read-only: lists quant plans + resolve links, never downloads a model; validates the newly-added links vs the prior generated table) |
| `make sync-registry` | Download trending-local-llms data/models.json (+ its README and data/model_contract.json, the contract the store must satisfy) into data/ (validated against that contract; written only when changed) |
| `make targets-coverage` | Print every Makefile target with the callers found (workflow step, script reference, or none), marking `_`-prefixed targets internal, so "which targets does nothing run" is a measurement (issue #1102) |
| `make test-agent-skills-live` | Prove Hermes really LOADS every bot leg's project skill: each leg's `-s` list through hermes-agent's own preload path, in this checkout (issue #577) |
| `make test-engine` | Run ENGINE's image: the engine binary smoke (the DEFAULT, deterministic gate, never a 1200 s serving wait). Serve conformance is the explicit --serve tier: `make test-engine-serve` (issue #1717) |
| `make test-engine-image` | GPU images on GPU-less CI: run tests/test_engine_version.py (entrypoint `version`; needs a GPU to serve) |
| `make test-env` | The Python 3.11 test environment: Linux pulls llgenie/test (python:3.11-slim); macOS builds the 3.11 gguf venv + dev deps and puts uv on PATH (no container) |
| `make test-health` | Linux: 0.5B answers "hi" through the llama.cpp engine image. macOS: native Metal only, no image (issue #120) |
| `make test-image` | The test image: pull the published hash of its Dockerfile + lockfiles (GHCR), else build it here (issue #117) |
| `make test-image-pull` | CI: pull the published test image (hash of its Dockerfile + lockfiles) as $(TEST_IMG); a push run fails if not published and never builds; a pull_request run defers the publish to the landing run and builds it locally (issue #2518) |
| `make test-install-ci` | LOCAL, one container: REAL make install (engine images via the host docker socket) -> test-built-engine -> install tests -> "hi" through the container llama-server -> trend pick -> uninstall (NO SKIP). CI covers the same flow as separate stages through `make ci-install`; no job runs THIS target (issue #239) |
| `make test-install-published` | After CI published the images: in the test container, make install for BACKEND (mocked via LLAMA_BACKEND; GPU images on CPU) pulls ONLY that backend's published images, llgenie answers "hi" through llama-server and prism-server, --pick --engine pulls the picked engine on first use, the installed llgenie with no model (pty) picks the top trend model + engine, downloads the full GGUF and answers "hi" (issue #105), make uninstall leaves nothing |
| `make test-native-engines` | Apple-Silicon host: make install for EACH native-Metal engine (litert, mlx, ollama, tensorfold) in its own environment: skill install at the pin, start script version, tiny model served on Metal + "hi" (issue #120) |
| `make test-strata-live` | The Strata download/serve checks kept OUT of the hermetic gate (issue #437): Strata's pinned commit is fetched over git, its GGUF choices come from the live Hub, and its real server answers — network + a real install |
| `make test-top-tier-cli-ci` | REAL CLI dry-run in the test container: llgenie --download-top-tier [--family] --dry (no download/network writes). CARD_GIB pins the card the preview is measured against (issue #6201). |
| `make test-uninstalled` | After make uninstall: no installed launcher, shim or llgenie-engine-* is left in ~/bin, no llgenie engine container runs, the repo is untouched |
| `make test-unit` | Hermetic unit tests (containerized) — the suite is DISCOVERED, not enumerated: scripts/unit_tests.py selects every tests/test_*.py minus the dated exclusions in tests/fixtures/unit-suite.json (issue #393) |
| `make uninstall` | Undo make install: ~/bin/llgenie, llgenie.py, the llgenie-engine-* start scripts + llama-server shim; stop engine containers (PURGE_IMAGES=1 also removes the engine images). Keeps venv, models, repo, source trees. |
| `make verdict-roster` | Print every workflow that can post a check-run at a PR head, the set `ci-verdict` judges, the difference, and the roster findings — a SUBSET check (`judged <= posters`), never equality (issue #2116) |
| `make verify-bot-outcome` | Shared bot-outcome backstop (#3124): fail a success/fixed marker when there is no durable changed path (moved head, agent/issue-<n>-* branch on origin, or PR naming the issue); an empty PR/issue body or a session that was never created is vacuous. Env: BOT_OUTCOME_BOT/ISSUE/PR/PRE_HEAD/POST_HEAD/BRANCH/HEAD/PR_BODY_FILE/ISSUE_BODY_FILE/SESSION_CREATED/CHANGED/REPO |
| `make verify-closure` | Prove a merged PR closed what its body claims: prints every closing reference and its state, and fails naming an issue that is still OPEN (PR= REPO=) — the closure half of a landing, run as its own step in the auto-merge lane (issue #5024) |
| `make web-coverage` | Which URLs a bot run depends on, and do they resolve (a fixture list, or ISSUE_FILE=); non-zero on a dead one — no model call, no key |
| `make wiki-index-build` | Render agent-wiki/index.md, the topical entry point of the corpus, and append this render to agent-wiki/log.md (issue #6194) |
| `make wiki-index-report` | Print the agent-wiki/index.md topic census and its coverage defects; a report prints and never blocks a merge (issue #6194) |
| `make wiki-lookup` | Ask the agent-wiki a question from the checkout you are standing in: QUERY=<term> ranks the notes by BM25 and expands the answer one hop along the graph; WORKTREE=<path> points it at another checkout (issue #6572) |
| `make wiki-maintain` | Run the wiki maintenance stages in order — schema, index coherence, link density, duplicate stems, archive, staleness — one verdict line each, failing closed when a gated stage is red (issue #6193, the owner's Makefile-contract rule) |
| `make wiki-orient` | Where to start in the corpus: the hubs, the most recent notes and the orphans, read from the committed graph (issue #6572) |
| `make wiki-schema-baseline` | Re-record the grandfathered agent-wiki debt from the current census (issue #6193) |
| `make wiki-schema-report` | Show the agent-wiki page census: pages by type, findings per rule, grandfathered debt (issue #6193) |
| `make wiring-report` | Show how every test/script is wired (which make target, and whether CI runs it) and the recorded host-only exceptions |
| `make workflows-report` | Show every YAML file the workflow gate reads, how many expressions it validated, and its verdict |
| `make worktree-base` | Resolve the base a worktree MUST be cut from — `refs/remotes/origin/main`, fetched first, NEVER the primary checkout's HEAD (issue #845); ADD=1 PATH= DIR= BRANCH= passes the resolved base to `git worktree add` so the dispatch seam cuts from origin/main regardless of what the primary checkout is parked on |
| `make worktree-report` | Report every worktree with its branch, merged-into-main, open PR, dirty state, ahead/behind and uncommitted paths; a workspace lane prints the primary checkout's parked branch so the spawn defect is visible before it seeds the next worktree; mutates nothing and deletes nothing (issues #794, #845); SLUG= picks the repo gh reads, BASE= the base ref |
<!-- bots-targets:end -->

## Bot pipelines are isolated (issue #275)

Every bot runs on **its own pipeline**: a cron minute no other bot owns on any day, and a
`concurrency:` group of its own (`cancel-in-progress: false`) so a manual `workflow_dispatch`
queues behind its scheduled run instead of overlapping it. The current slots:

| Bot | Cron | Minute today |
|---|---|---|
| `issue-bot` | dispatch-only | clock off (issue #2701) |
| `queued-alarm` | `7,37 * * * *` | twice hourly (:07, :37) |
| `engine-bump-rebase` | `41 5 * * *` | daily 05:41 |
| `registry-sync` | `19 5 * * 1` | Monday 05:19 |
| `registry-sync-review` | dispatch-only | clock off (issue #2701) |
| `engine-bump` | `53 6 * * 1` | Monday 06:53 |
| `architecture-bot` | dispatch-only | clock off (issue #2701) |
| `auto-merge` (recheck sweep) | `3,33 * * * *` | twice hourly (:03, :33 — issue #560) |
| `code-review-bot` | `31 7 * * 1` | Monday 07:31 |
| `issue-dedupe` | dispatch-only | clock off (issue #2701) |
| `issue-refiner` | dispatch-only | clock off (issue #2701) |
| `rebase-bot` | dispatch-only | clock off (issue #2701) |
| `search-smoke` | dispatch-only | clock off (issue #2701) |
| `security-bot` | `9 5 * * *` | daily 05:09 |
| `security-scan` | `5 4 * * *` | daily 04:05 (`docs/SCANS.md`) |

The table is the isolation map, not the full cadence record: every scheduled workflow's own file is the
authority for its cron, and a bot missing here is still inside the guards below.

`tests/test_bot_pipeline_isolation.py` (in `make test-unit`) expands every scheduled
workflow's cron into its `(minute, weekday)` slots and fails if any two bots share one, or if
a bot declares no concurrency group — so a future bot that lands on a used slot goes red at
`ci-unit` instead of silently racing.

**Every minute is odd, and that is enforced (issue #560).** GitHub drops the top-of-hour and
half-hour slots under load — this repository measured it: `auto-merge.yml`'s `*/30 * * * *`
(`:00`, `:30`) produced **0** `schedule` runs of 66 while `queued-alarm` (:07/:37, 53 runs),
`issue-refiner` (:43, 45) and `rebase-bot` (:29, 30) all fired normally in the same window
(`fix-bot`'s former `:17` hourly slot is gone — it is manual-only since owner directive 2026-11-08,
#2293). `every-cron-minute-is-odd` is now part of the same guard: a cron whose minute
field expands to any even minute fails `make test-unit`, naming the workflow and the minute, so
`*/N`-at-zero cannot come back. A second guard, `the-auto-merge-sweep-stays-scheduled`, keeps the
sweep's schedule in place: the always()-on-every-CI-completion retry (#558) cannot retry a
deferral that clears with no push at all, and only the cron can.

## A bot's rules are a Hermes project skill, not a Makefile string (issue #577)

Every agent leg runs under a skill in **`.hermes/skills/<name>/SKILL.md`** — Hermes's own layout —
preloaded with `hermes -s <name>`, and the leg's inline prompt is a pointer plus that run's
parameters:

```make
_issue-bot-triage: # (internal) the decision, not the change
	hermes -z "Follow the preloaded skill issue-triage. Its Input is issue.md and its Output is triage.md." -s issue-triage,bot-unattended $(nous-alias) --reasoning $(HERMES_REASONING) --yolo
```

Measured before this (issue #577): prompts of 1005-1629 characters per leg, the same
`UNATTENDED: …` paragraph seven times, and every leg starting with "Load AGENTS.md" to learn what its
own bot may do.

| skill | leg | what it decides |
|---|---|---|
| `bot-unattended` | every leg | the shared unattended contract (never ask, never wait) |
| `issue-triage` | `make issue-bot-triage` | `implement` / `refine` / `close` → `triage.md` |
| `issue-refiner` | `make issue-refiner` | restate the issue or say it is clear → `refine.md` (flags a body without the acceptance-criteria form, #1805) |
| `issue-dedup` | `make issue-dedup` | duplicate or distinct → `dedup.md` |
| `issue-implement` | `make implement-issue` | the change + `pr-body.md` |
| `architecture-doc` | `make architecture-bot-doc` | rewrite `docs/ARCHITECTURE.md` |
| `agent-fetch` | `make agent-fetch` | one masked URL fetch → `$OUT` |
| `rebase-conflict` | `make rebase-bot-agent` | resolve a stopped rebase (caller grants/restores checkout ownership) |
| `pr-fix` | `make fix-loop-image` | repair a red PR check |

**A leg's command must not carry a literal comma (issue #641).** `rebase-bot-agent` is the one leg
that inlines its `hermes …` command inside `$(call scrubbed_run,…)` — it cannot use a `_<leg>` target,
because the container's `Makefile` is the conflicted file (issue #460) — and `$(call …)` splits its
arguments on commas in the **unexpanded** text: `-s rebase-conflict,bot-unattended` kept only
`-s rebase-conflict`, the shell got an unclosed quote, and the leg exited 2 before the agent started
(every conflicted PR stayed `DIRTY`; run 40212644476, #602/#605). The skills now come from
`$(REBASE_BOT_SKILLS)`, and `tests/test_agent_legs_quoting.py` expands **every** scrubbed leg with
`make -n` and fails on an odd number of single quotes or a `-s` list that lost its second skill.

**The conflict leg's checkout is writable for that leg only (issue #3258).** Run
`46224590787` (job `141226696557`, head `e8912bb8`) ended `failed=5` because the image's
`uid=999(agent)` could not create `/repo/.git/index.lock` in a `1001:1001` checkout: every
resolution was computed, then discarded when `rebase --continue` reported `CHANGES.md: needs
merge`. `scripts/rebase_bot.sh` now calls `make rebase-bot-agent-ownership MODE=agent` before the
leg and `MODE=host` after it on **both** exit paths; the short-lived chown container runs as uid 0
because the agent image's uid 999 cannot chown a runner-owned checkout, while the agent leg itself
stays non-root.
If the agent still cannot stage, it publishes `.rebase-resolution/<repo-relative-path>`; the
caller installs only a marker-free artifact (and, for `CHANGES.md`, one byte-identical to
`python3 scripts/changes_index.py render`) before continuing. A failure comment names the
unmerged path, git's error and the first `Permission denied` line of the redacted transcript;
the ownership legs use their own redacted log pair and the caller snapshots the conflict log
before the restore leg runs, so that line cannot be overwritten before it is quoted.

Each skill has three sections: `## Inputs` (the files the host prepared), `## Output` (the ONE file
the leg may write — the deterministic step after the agent does every GitHub write) and `## Rules`
(what it must not do). The fix bot's former `scripts/fix_bot_rules.md` is the `pr-fix` skill now;
there is no second rules file.

**How Hermes finds them.** It reads skills from its own home and from `skills.external_dirs`, so the
agent image registers the checkout's directory once, at build time
(`scripts/hermes_skills_register.py`, called by `scripts/install_hermes_ci.sh`:
`skills.external_dirs` → `/repo/.hermes/skills`, the mount point every leg runs in) and reads the
value back — a registration that did not land fails the build, not a bot run. The script writes a
real YAML **list** because `hermes config set` takes a list on a newer CLI and silently stores a
string on the pinned `hermes-agent==0.20.0`, which then resolves to no directory at all.

```bash
make check-agent-skills       # CI (ci-unit): every leg preloads a real skill, prompts stay pointers
make agent-skills-report      # every leg with its prompt size + preloaded skills, every skill's frontmatter
make hermes-skills-register   # register this checkout's .hermes/skills in a Hermes home (HOME_DIR=, DIR=, CHECK=1)
make test-agent-skills-live   # prove Hermes LOADS each leg's skills (hermes-agent's own preload path)
```

`make check-agent-skills` (`scripts/check_agent_skills.py`) fails a leg with no `-s`, a name with no
skill, a frontmatter `name` that disagrees with its directory, a skill missing one of the three
sections, a prompt over the 400-character pointer budget, an inlined unattended contract, a skill no
leg preloads, a `scripts/fix_bot_rules.md` that came back, or an `AGENTS.md` that no longer states the
rule. `make test-agent-skills-live` is the load proof: it feeds each leg's `-s` list to
`agent.skill_commands.build_preloaded_skills_prompt` — the function `hermes -z … -s <name>` calls
before the model's first turn — against a home registered by the image's own script, and asserts every
name resolved and each skill's content is in the prompt the model receives. It runs in the
`agents-read` job's venv (hermes-agent pinned), so a missing agent is a loud failure, never a skip.

`skills/engines/` is **not** this: those describe inference servers, are read by
`make generate-engine-params`, and are never loaded by an agent.

### The host agents' SOUL and skills live under `agents/` (issue #791)

How the thirteen lanes, the five planner cron jobs, and a red pull request fit
together is [`docs/BOT-FLEET.md`](BOT-FLEET.md) (issue #3470). The procedure they
follow — pipeline, lane table, handoffs, escalation, pacing — is
[`docs/FLEET-SOP.md`](FLEET-SOP.md) (issue #6212), kept honest by
`make fleet-sop-report` (prints, never fails) and `make check-fleet-sop` (fails RED).
This file stays the target catalog.

The map of **who owns what** is derived, not asserted (issue #6213): `make fleet-map-report` prints,
per lane, the make targets its instructions name, the `## CI:` gates among them, the scripts it
produces, the workflows that name it, the workflows that dispatch it, and the lanes it hands work to;
`make check-fleet-map` fails RED when a manifest lane has no entry point, when a fleet document cites
a `make` target `make -qp` does not define, or when a workflow dispatches a profile that
`agents/manifest.json` does not list. `make fleet-map-table` regenerates the Entry point column of
`docs/FLEET-SOP.md`'s lane table from that derived map — the table the reviewer reads is then the map
the gate computed — and the check names the drift when the column has fallen behind.

The fleet's numbers are re-derived the same way (issue #6217): `make fleet-docs-freshness-report`
prints, for each of `docs/ARCHITECTURE.md`, `docs/BOT-FLEET.md`, `docs/FLEET-SOP.md` and
`docs/BOTS.md`, the `Measured <date> against <sha>` stamp it carries and the counts its
`<!-- fleet-measure: ... -->` block asserts, beside the values the tree actually has — profiles in
`agents/manifest.json`, `.github/workflows/*.yml` files, `docs/*.md` files, entity pages and the
`make -qp` roster; `make check-fleet-docs-freshness` fails RED when a fleet document carries no
measurement line, asserts no counts, or states a count the tree no longer supports.

A branch is checked the same way before it ships (issue #6563): `make lane-scope-report` prints the files the branch adds against its base and names the ones outside its scope, and `make check-lane-scope` fails when a branch commits agent scratch — a `.review-records/` or `cache/` file, or a script at the repository root.

Issue reporters are audited the same way (issue #6549): `make issue-producer-survey-report` prints,
for every producer registered in `scripts/issue_body.py::PRODUCERS`, whether its dedupe marker is
keyed on a value that changes every scan (a run id, a `generated_utc`, a head sha) or on a class;
`make check-issue-producer-survey` fails RED when a NEW producer keys on a per-scan value and does not
route its events through the shared umbrella in `scripts/issue_batch.py`. Producers that predate the
rule are grandfathered in `data/issue-producer-baseline.json`, each entry naming the issue that pays it
off, so the debt count only falls.

The fleet's **host** agents are not CI legs. They are Hermes profiles on the owner's machine, and
**all 13 of them** are tree-versioned under `agents/` — one directory per profile, mirroring the
layout Hermes reads — plus `manifest.json` naming the profiles the tree is the source of truth for.
Rounding out the roster are `llgenie-architect`, `llgenie-business-analyst`,
`llgenie-ci-pipelines-maintainer`, `llgenie-documentation-maintainer`, `llgenie-engine-improver`,
`llgenie-issse-implementer`, `llgenie-planner`, `llgenie-pr-merge-conflict`, `llgenie-pr-reviever`,
`llgenie-product-manager`, `llgenie-security`, `llgenie-status-keeper` and `llgenie-tester` (the
authoritative count and list are `agents/manifest.json` and `make agent-profiles-report`, never a
prose sentence). Each keeps the same two kinds of file Hermes loads: `SOUL.md` and
`skills/<name>/SKILL.md`. They used to live only in `~/.hermes/profiles/<profile>/`, so the most
consequential instruction in this repository — the one the agent holding the write credentials runs
under — had no diff, no review and no copy in the tree. `git log --all --oneline -- '*SOUL*'`
returned nothing.

`agents/` is their home now, one directory per profile (the structure below is an illustrative
two-of-N sample, not the whole set — see `manifest.json` for the full roster):

> **Fleet memory wiring** — how the profiles' Hindsight memory is wired on a host (one embedded
> daemon, shared plugin profile, endpoint/model, key source, bank layout) lives in
> [Fleet memory: one Hindsight daemon per host, shared plugin profile](#fleet-memory-one-hindsight-daemon-per-host-shared-plugin-profile-issue-2057)
> below. Read it before adding a profile, a second host, or recovering after a daemon restart.

```
agents/
  manifest.json                                    # which profiles this tree is the source of truth for
  llgenie-planner/                                 # e.g. the orchestrator (triage, refine, dispatch)
    SOUL.md
    skills/llgenie-bot-orchestration/SKILL.md       # + references/ that skill names
  llgenie-issse-implementer/                        # e.g. the implementer (the triple `s` is in the real name)
    SOUL.md
```

```bash
make sync-agent-profile PROFILE=llgenie-planner                       # copy agents/<p>/ into the profile's Hermes home
make sync-agent-profile PROFILE=llgenie-planner CHECK=1               # compare instead; names the first differing path
make provision-agent-profiles                                          # profile-creation/rebuild entrypoint: materialise EVERY lane from agents/ into its home, then gate it back against the tree (issue #2165) — wired into make install so a rebuild cannot skip it
make apply-hermes-base-config                                          # model-chain seam (issue #2929): merge the OWNED keys of agents/hermes-base-config.yaml (model.default, its aliases, fallback_providers — Nous free first, deepseek-v4-flash-0731 last) into every llgenie-* lane profile's config.yaml; `--lanes` scope, the interactive default home's own model config is never touched; CHECK=1 compares instead of writing — HOST-ONLY: the image installs the chain through the SAME seam (install_hermes_ci.sh + provision_agent_profiles.py)
make seed-hermes-profile-env                                           # chain seam for the key (issue #2929): move THIS shell's NOUS_API_KEY into the `.env` files Hermes actually reads — `hermes -p <lane>` resolves `model.key_env` from the profile's own `.env`, not the caller's environment; never invents or prints a value, idempotent; CHECK=1 verifies without writing — HOST-ONLY: the agent image seeds every leg's profiles at leg start through its `/etc/profile.d` hook, so no CI runner needs this target
# model-route report (issue #2931): no separate target — every Hermes leg recipe (mk/bots.mk ×6, mk/agents.mk ×1, mk/engines.mk ×2) captures a start epoch, runs hermes first, then `python3 scripts/hermes_model_route.py --lane <same lane as -p> --since <epoch>`, printing one `model-route: <model-id>` line naming the chain member that served the leg (profile-home-first store read, window-filtered newest session, loud non-zero exits when no evidence backs the line) before `exit $rc` — the leg's status is hermes', never the report's; `make hermes-smoke` names the model of its own proof session the same way
make check-agent-profiles                                             # CI (ci-unit): the tree is honest
make agent-profiles-report                                            # every profile, its SOUL, skills and rules
make profile-drift                                                   # host-only: tree copies that are PREFIXES of the live rulebook (#928)
make profile-drift-alarm                                             # the SCHEDULED caller: file ONE issue on drift (#928)
make check-tick-prompt                                               # host-only: reds when the live tick's jobs.json prompt diverges from agents/llgenie-planner/prompts/ (#2159)
make check-cron-drift                                                # host-only: reds when a live planner cron prompt diverges from agents/llgenie-planner/prompts/ — checks EVERY CRON_JOBS row: auto-approve-merge db0a3e1a3d7c, auto-rebase-resolve 71c5192ebdba, fleet-sync-tick 79ab6036c411 (3 jobs at #3453; third added by #3363), never a hand-kept allowlist (#2359, #3361, #3363), or when a checked sweeper is paused (#3372)
make cron-sweepers-resume                                            # host-only: resume db0a3e1a3d7c and 71c5192ebdba when the live planner cron has them paused (#3372)
make acceptance-head-flag BODY=<file> HEAD=<sha>                      # dry-run: re-tick a stale proven sha only when its command still exits with the recorded rc (#3374); APPLY=1 rewrites the file and does not commit or push
make acceptance-head-flag-install                                     # host-only: copy scripts/acceptance_head_flag.py onto ~/.hermes/scripts and the planner scripts dir (#3374)
make agent-rule-sync                                                  # dry-run: compare each llgenie profile AGENTS.md and SOUL.md with the tree (#3377); APPLY=1 copies them and refuses a soul that would drop a live line
make check-ci-discipline                                             # CI (ci-unit): the schedule allow-list (both directions), the tests-only main pipeline, the Hermes agent-lane allow-list, and the durable AGENTS.md CI-discipline section are intact (#2701)
make check-gh-json-fields                                            # CI (ci-unit): every `gh … --json` field name in scripts/ and the workflow shell lanes resolves against the allowlists captured live from the real CLI (#515)
make ci-discipline-report                                            # what the discipline gate reads: every scheduled lane + its allow-list entry, every agent-lane user, the findings (never reds) (#2701)
make verify-lane-contract                                             # host-only: verifies every live llgenie lane's SOUL commits to the behavioural contract (report line, never-merge, bookend, versioned-edit, own duty, communication + materialised skills), printing N/13 lanes pass (#2260)
make tester-fold-live PROFILE=llgenie-tester                         # host-only: fold live→tree for a lane (or --check only) (#1079)
make skill-parity                                                     # host-only, READ-ONLY: report live↔tree skill drift (#1924)
make check-skill-code-parity                                          # CI (ci-unit): every skill reference cites a real, suite-ran test and repo-owned symbol
```

`make acceptance-head-flag` rewrites a stale `(proven: …)` sha in a local body file only when that command exits with the recorded rc (issue #3374). `make acceptance-head-flag-install` copies `scripts/acceptance_head_flag.py` onto the host script paths. Neither target commits, pushes, or edits a pull request.

`make lane-patch-id` prints the patch-id of this lane's change over `origin/main` (issue #6586). A proof written as `(proven: <command> rc=0 at patch <id>)` binds to the change, not to a commit sha: a rebase onto a moved main rewrites every sha but leaves the patch-id alone, so `check-pr-acceptance` keeps the proof current, and editing the change moves the id so the proof goes stale as it should. Sha-bound clauses keep working unchanged.
`make agent-rule-sync` compares each llgenie profile's `AGENTS.md` with the repository file and each `SOUL.md` with `agents/<profile>/SOUL.md` (issue #3377). `APPLY=1` writes those two files. A soul copy that would drop a live line is refused. Skill files are left alone.

`make sync-agent-profile` (`scripts/agent_profile_sync.py`, stdlib only) writes each file the tree
carries into the profile's home and **reads every one back**, the write-then-verify shape
`scripts/hermes_skills_register.py` uses — a copy that is not read back cannot be trusted, and a
profile that silently kept an older `SOUL.md` is the drift this change exists to end. The destination
is `--dest`, else `$HERMES_PROFILE_HOME` (the profile's own home, not a `profiles/` directory), else
`~/.hermes/profiles/<profile>/`. It never deletes: it writes only the files the tree carries, so the
profile's other skills, memory, `state.db` and `.env` are untouched and no sync can remove behaviour
nobody reviewed. An unknown profile (one `agents/manifest.json` does not list) exits **2**, never a
silent pass.

**One of its findings cannot run in CI, and says so instead of passing** (issue #928): the *live* comparison —
a tree copy that is a prefix of the rulebook under `~/.hermes/profiles/` — needs those profiles, and a runner has
none. The gate therefore prints a counted line rather than a bare green:

```
[check-agent-profiles] live comparisons: 0 (no profiles directory on this host — the live rulebooks were NOT compared)
```

On a host that has them the same line carries the real count, and `make profile-drift` (`check --only live-longer`)
is the caller for that half: it exits non-zero listing each stale copy with both sizes, so drift has something to
run it other than memory. In CI, `--summary` writes the count into the job summary for the same reason.
The live side is measured through ONE snapshot pass per run (issue #2979): each compared live file is read once,
and every finding names that snapshot — `live snapshot <sha12>` next to its size and mtime — while the OK line
names the manifest (`snapshot manifest N file(s) digest <sha12>`). A live home rewritten mid-run cannot change a
finding: the digest printed is the bytes the run actually compared.

`make profile-drift-alarm` (`scripts/profile_drift_alarm.py`) is the caller a timer can run: exit `0` clean,
`3` drift, `2` could-not-compare, and with `--file-issue` it opens **one** issue titled
`profile drift: N tree copy(ies) are truncated seeds` — or comments on the open one — so a recurring condition
does not become a stream of duplicates. The body is a table of tree size, live size and the gap, plus the
direction of the fix: **take the tree copy from the live file**, by allowlist, never the other way round.

`make check-agent-profiles` (`scripts/check_agent_profiles.py`) fails when:

- a profile the manifest lists has no directory, or a profile directory the manifest does not list;
- a listed profile has no `SOUL.md`;
- a skill's frontmatter `name` disagrees with its directory (Hermes resolves a skill by the
  frontmatter name, so the profile would load nothing), it has no frontmatter block, or its
  `description:` is empty;
- a skill's body names a `references/<file>.md` the tree does not carry;
- any committed file of the tree carries a secret-shaped value (`ghp_…`, `hf_…`, `sk-…`, a private
  key …) — these files are read by an agent that holds write credentials;
- a `SOUL.md` no longer states a standing rule its manifest entry declares. The orchestrator declares
  both `never-implement` and `never-merge`; a manifest that declares `never-merge` for **no** profile
  is itself a failure, so the rule cannot be emptied out of the manifest;
- a `SOUL.md` that mentions a declared rule **only inside a quotation** — a fenced code block, a
  blockquote line or a `"…"` span. A rule is read from the file's own voice: quoting the owner's
  instruction (or another lane's block) documents that instruction without putting this profile under
  it, so the `standing-rule-quoted` finding is what a deleted statement looks like (issue #922). A SOUL
  that states the rule *and* quotes it is correct and passes;
- `state.db`, `sessions/`, `memories/`, `logs/` or `.env` appears in the tree — a profile's data is
  not its behaviour, and it is never committed.

A manifest entry with `rules: []` declares no rule, so nothing in that profile's `SOUL.md` is gated.
`check` and `report` name it `UNPROTECTED` instead of counting it as a pass — "no rule to check" and
"the rule held" must not read the same line (issue #922). It is a report, not a failure: a profile may
legitimately declare no rule, and a permanently red gate is a filtered gate.

`check-agent-profiles` is a **fleet-wide** report, but a lane's own PR must judge whether THAT lane is
consistent — so `check --profile <lane>` reports only the lane's own findings plus the manifest/fleet
findings every lane shares (a strict subset of the global set). On a host where another lane's live
profile has drifted, a lane whose own profile is clean passes its own scope instead of red on a peer's
edit (issue #1090). `make check-agent-profiles-ratchet` is the repository-wide backstop: it refuses a
committed-tree finding the recorded `tests/fixtures/agent-profiles-baseline.json` does not carry, read
**without** the live-home comparison so a drifted host cannot move the bar — the fleet tree cannot rot
silently through the scoped view. Re-record deliberately with
`scripts/check_agent_profiles.py --update-baseline`.

**Changing a host agent's behaviour is a change like any other**: its own issue, its own branch, an
OpenSpec change, the text committed under `agents/<profile>/`, a PR a human approves, then
`make sync-agent-profile` to make the profile the repository's copy. `tests/test_agent_profiles.py`
(discovered by `make test-unit`) carries one rejection per rule above and drives the real scripts
against fixture trees and a temporary `HERMES_PROFILE_HOME`.

### Host-lane working takes precedence over CI machinery (issue #2073)

The owner rule (2026-11-08, #2073): **`your own behaviour for working with your bots should always
take precedence on the host.. the CI is just the CI really`**. The fleet's hands are the **host
lanes** — the Hermes profiles under `agents/` that run on the owner's machine; the CI workflows are
**support**, the thing that reports red, never the thing a host lane repairs. On every pass the
planner (and any lane) reaches for the owning host lane first and treats a red CI job as *evidence*
that drives a dispatch, not as an invitation to work on the pipeline itself.

**A host lane owns unblocking a PR.** When a PR needs an action a bot cannot or will not perform
(a stale base, a refused fix, a label no in-repo bot can set), the pass answers *"which host lane
owns unblocking this PR?"* and dispatches it — never re-dispatches the in-repo bot, never repairs
the pipeline locally. The work class → owning host lane map:

| work class | owning host lane |
|---|---|
| rebase / force-push / conflicted `DIRTY` PR | `llgenie-pr-merge-conflict` |
| product code | `llgenie-issse-implementer` |
| docs | `llgenie-documentation-maintainer` |
| workflow / gate / script | `llgenie-ci-pipelines-maintainer` |
| engine / serving | `llgenie-engine-improver` |
| test evidence | `llgenie-tester` |
| review verdict | `llgenie-pr-reviever` |

**The planner files and dispatches, never repairs CI.** Its binds are `never-implement` and
`never-merge`; a branch, commit or code change authored by the planner is a defect. A declined or
blind automation job produces exactly two trails, kept separate: **one issue in the owning code
lane** for the automation defect (the code lane fixes it), and **one host-lane dispatch** (plus an
on-PR anchor) for the unblock. The two are never folded.

The detailed rule lives in
`agents/llgenie-planner/skills/llgenie-bot-orchestration/references/host-lane-precedence.md`
(the source of truth the planner reads at dispatch time); this section records the shape so the
cross-lane ownership boundary is discoverable from the product docs.

## The issue-implementer (issue #248)

Nothing takes an issue and produces its first PR — until now. The
`issue-bot` workflow (`.github/workflows/issue-bot.yml`) implements ONE issue
per run, at most **3 per UTC day**, one at a time, each left as a draft-free
reviewable PR that is **never merged**. It replaces the old host watch-loop
in CI (that loop was removed in #210).

The implement step has its **own 90-minute budget** inside the job's 120 (issue #476), so a leg
that runs long fails by name while time remains; the change detection and the commit+push run with
`always()`, so whatever the agent wrote is salvaged into the branch and opened as a PR.

The **dispatcher** is deterministic (no LLM, stdlib only) and is the
unit-testable core — `scripts/issue_implementer.py`:

```bash
gh workflow run issue-bot.yml          # by hand, with NO issue number: the bot picks the oldest
                                       # agent:implement issue itself (then agent:ready), one per run —
                                       # the same pick the old daily schedule made (#472; the clock is off per issue #2701). Pass
                                       # -f issue_number=<n> only to pin one exact issue.
make issue-bot-dispatch REPO=asimov-agent/llgenie   # cap -> pick -> claim -> issue.md + branch
make issue-bot-open-pr REPO=<repo> ISSUE=<n> BRANCH=agent/issue-<n>-<slug>  # draft-free PR, never merges
make implement-issue      # the shared Hermes agent step: read issue.md + AGENTS.md, implement, run gates, push nothing;
                          # it repairs the checkout's ownership and validates pr-body.md before it returns (issue #770)
make agent-repo-ownership # give the mounted checkout back to the invoking uid/gid after a root-run container leg
                          # (a root-owned .git/objects makes the next `git add` die; OWNERSHIP_DIR= picks the tree)
make issue-bot-pr-body-check  # refuse a pr-body.md whose Issue:/Fix:/Benefit:/Technical: part is missing or
                              # states nothing (BODY_FILE=, ISSUE=), before the leg spends its gates on it
make issue-bot-image      # build/pull the agent image the bot runs in (same image as the fix-bot)
make hermes-smoke          # prove the alias can CALL A TOOL (a terminal call that prints a per-run nonce), die in seconds
make agent-shell-keys-check  # prove the credential is visible in the AGENT's shell (issue #358)
make agent-image-source-check # prove the resolved agent image was BUILT FROM THIS tree: read the
                              # `llgenie.agent.source` stamp the build put in, compare it with the tree's
                              # content hash; a stale published :latest names both hashes and the publish
                              # dispatch instead of dying mid-hermes-smoke (issue #2968)
make issue-bot-triage     # step 1: Hermes REVIEWS the issue.md thread (body + every comment) and writes triage.md
make issue-bot-verdict ISSUE=<n>   # step 2: apply that verdict — implement | refine | close | hold
                                  # (a close citing an OPEN PR that claims the issue converts to a hold, issue #2869)
make issue-bot-changed    # did the implement step change the tree? changed=true|false (run inputs excluded)
make issue-bot-gates      # re-check the FAST gates in order, stopping at the first failure and naming it
make issue-bot-gates-check  # CI: fail when a ci-unit gate is classified nowhere, a fast gate is unwired, or the bot's gate step is not between the detection and the push
make lane-preflight       # a HOST lane's pre-push check: run the FAST gates, one line per gate + a final OK|FAILED verdict, refusing a dirty tree (issue #1058)
make bot-close-reasons-report   # backfill read (issue #2869): every merged PR's closing references via the closing gate's own grammar, every lane-closed issue among them; names each one whose state_reason is `not planned` while a merged PR claims it
```

#### The fast gates are re-checked before the push (issue #475)

The implement leg's agent runs the *slow* gates while it writes the change, and nothing re-checked
the *fast* ones between "the tree changed" and "the branch is pushed" — so CI found the bookkeeping
reds. The run that implemented #407 opened six PRs (#443–#448) that were functionally green and red
only on an unticked `- [ ]` in `tasks.md`, a stale README target list and a wiring count: each
detectable in **seconds** on the host, each worth a CI round trip plus up to an hour of `fix-bot`.

`make issue-bot-gates` runs, in order and failing on the first: `make lint`, `make check-workflows`,
`make check-wiring`, `make check-docs`, `make check-pr-hygiene`, `make openspec-tasks-check`. It
prints each gate as it starts and names the failing one (`FAIL `make check-docs``) so the fix is
obvious; it never runs `test-unit` (the agent already did, and it takes 11–20 minutes). The
issue-bot runs it as a step between `Detect what the implementation changed` and
`Commit + push the feature branch`, conditioned on a changed tree: a red gate fails the job loudly
*before* the branch exists, so nothing red reaches a reviewer and no `fix-bot` cycle is spent. A
`make test-image` step runs first, because `lint` (one of the gates) executes in `llgenie/test`
exactly as `ci-lint` does, and a fresh runner has no such tag — the check fails a workflow that
forgets it.

#### A host lane runs the same gates before its push (issue #1058)

The issue-bot is not the only lane that pushes. A host lane (an implementer, a tester, a
rebase lane) can open a PR whose own head fails a gate `FAST_GATES` already covers, and before
#1058 there was no single command to re-check them: `make bot-preflight` fetches `main` and records
the `AGENTS.md` sha but runs nothing, and 16 workflow files are disabled (issue #902), so in
practice nothing ran the fast set for a host lane. Measured tonight, four PRs each spent a full
`linux/unit` matrix (~16–33 min) to discover a red a host-side gate catches in seconds: a malformed
wiring fixture (`check-wiring`), a missing trailing newline (`lint`), an unchecked OpenSpec task
(`openspec-tasks-check`) and an import-roots ratchet regression (`check-import-roots`).

`make lane-preflight` runs the same set — the `FAST_GATES` tuple imported from
`scripts/issue_bot_gates.py`, never restated, so #475's "one list" property holds — and prints one
line per gate (`<gate>: rc=<n>`) plus a final `preflight: OK` or `preflight: FAILED (n)`. Two things
it does differently from `make issue-bot-gates`: it runs **every** gate (the issue-bot stops at the
first red because it gates a push; a lane wants the whole picture in one pass), and it **refuses a
dirty tree** — a tracked file that differs from `HEAD` means the filesystem is not what the PR would
carry, so the verdict would describe the wrong tree (the #919 failure mode where a change was
verified against a worktree but the pushed head differed). Commit or stash first. A gate outside the
fast six can be run on demand with `python3 scripts/lane_preflight.py run --gates <gate> [...]`,
which is how the import-roots class is checked without widening `FAST_GATES`.

The gate list lives in **one** module, `scripts/issue_bot_gates.py`: `FAST_GATES` (what the target
runs) and `DEFERRED` (every other gate `ci-unit` runs, with the reason it is not re-checked before
the push). `make issue-bot-gates-check` — also a `ci-unit` step — reads the Makefile and the
workflow and fails when a `ci-unit` gate is classified neither fast nor deferred (the lock that
keeps a new fast gate from being silently skipped), when a `DEFERRED` entry goes stale, when a fast
gate is not a `.PHONY` target or no `ci-*` job reaches it, when the target stops running the runner,
or when the bot's step is missing, duplicated, unconditional on a change, or not between the
detection and the push. `tests/test_issue_bot_gates.py` covers all of it and runs in `make test-unit`.

#### The model the bots call (issue #405)

Every bot leg — `issue-bot`, `fix-bot`, `issue-refiner`, `rebase-bot`, `agent-fetch` — runs the
Hermes CLI inside the agent image and calls **one pinned snapshot** through the custom provider alias
`nous-deepseek`:

```
deepseek/deepseek-v4-flash-0731          (alias nous-deepseek, provider=custom,
                                          base_url=https://inference-api.nousresearch.com/v1,
                                          key_env=NOUS_API_KEY,
                                          max_tokens=16000, context_window=1048576)
```

The `-0731` suffix is the **snapshot** (2026-07-31) of DeepSeek V4 Flash. The endpoint has no
`deepseek-v4.1-flash-0731`. Dropping the suffix changes the model: the unsuffixed
`deepseek/deepseek-v4-flash` resolves to `canonical_slug …-20260423` (the April release), and it
also answers `200` — so a bot job cannot tell the two apart. That is the same class of miss as
#405, when a prefix assert let the bots run a different snapshot than the one the pin named.

```bash
make model-pin-report     # the pinned snapshot, every place that declares it, and each finding
make check-agent-model    # the gate (stdlib only, no network, no key) — run by ci-unit
```

The pin lives in **one module**, `scripts/agent_model_pin.py` (`MODEL_ID`, `MAX_TOKENS`,
`CONTEXT_WINDOW`), and `make check-agent-model` compares it with the two files that carry it: the
agent Dockerfile's `ARG HERMES_MODEL_ID` default and the install script's `MODEL_ID` default. Both are
build inputs of the image hash, and the build itself asserts the alias landed with the model id, its
`max_tokens` and its `context_window` — so a half-written alias fails the build, not a 120-minute run.
**To move the pin:** change the three values in `scripts/agent_model_pin.py` and the two defaults,
then `make check-agent-model` (it names any place still behind).

#### The chain is probed before the image is built (issue #6238)
`check-agent-model` referees the *shape* of the chain; it never asks the endpoint whether the ids still
exist. A fleet that boots on an id the Nous catalog stopped publishing reaches `make hermes-smoke` and
fails there as `[hermes-smoke] FAIL: hermes exited 2` — after the whole image build. Two targets close
that gap, both run in the `publish-agent-image` lane ahead of the build:
make chain-probe-report          # one line per declared id: catalog listing, declared budget, endpoint reply — always exits 0
make check-agent-model-chain     # the gate: exits 1 when NO declared hop answers the request Hermes sends
Membership and budget come from `GET /v1/models` (no auth, issue #2930); reachability from a minimal
`POST /v1/chat/completions` per id — first with the tag set Hermes itself builds, then, only if that 400s,
again with a `user=<identity>` tag (`model.probe_user_tag` in `agents/hermes-base-config.yaml`, or
`PROBE_USER` / `LLGENIE_PROBE_USER_TAG`). A hop that answers as Hermes asks is live; a hop that answers
only with the identity tag is a request-shape finding (issue #6240), not a live hop; a hop the catalog has
no such id for is a dead hop; a 5xx is a transport hiccup, reported and never called dead. One live hop is
enough to keep the gate green — a dead member beside it is printed, not fatal. `NOUS_API_KEY` is required:
without it the probe still measures membership and says reachability is inconclusive.

#### Every hop carries the identity the Portal requires (issue #6240)
The Nous Portal 400s a chat request whose tag set carries no identity. Hermes 0.23.x builds only
`product=`, `client=` and `conversation=` (`agent/portal_tags.py`), and a chain hop that resolves as
a plain custom provider sends no tags at all — measured 2026-12-06: no tags → 400 "missing tags",
Hermes's own set → 400 "missing user tag", the same request plus a `user=` tag → 200. So every hop
of the fleet chain names one provider, `providers.nous-portal`, whose `extra_body.tags` the
transport merges into the top level of the request body.
make portal-tags-report    # the declared tag set, and the live reply when NOUS_API_KEY is present
make check-portal-tags     # the gate: RED when no `user=` identity is declared or the endpoint rejects the shape
`check-portal-tags` reads the declaration without the network; the wire probe runs only when a key
is available. A 404 or 402 on the model is not a tag finding — the request passed tag validation —
and is the chain probe's business (`make check-agent-model-chain`, issue #6238).

#### What `make hermes-smoke` proves (issue #407)

The smoke used to ask for the sentence `ok` and assert it came back — and a model whose tool calling is
broken, disabled, or unsupported on the current snapshot answers `ok` too. Every leg it guards is a
tool-using agent (`implement-issue` runs `make` gates through its terminal tool, the fix loop hands the
agent a failing check, the refiner writes `refine.md`), so the smoke proved the one capability it did
not need and missed the one it did.

It now proves the tool call, with a value the model cannot produce without one:

```bash
make hermes-smoke     # inside the agent image: nonce file -> terminal call -> transcript verdict
python3 scripts/hermes_smoke.py run --alias nous-deepseek    # the same proof, from the host
python3 scripts/hermes_smoke.py prompt --token-path /tmp/x   # just the prompt it would send
```

1. it writes a random `smoke-ok:<nonce>` into a token file; the prompt names the **file**, never the value;
2. the agent is told to run one exact command with its terminal tool —
   `printf 'smoke-ok:%s\n' "$(cat <file>)"` — and to reply with only that output;
3. the run passes only when the session it created (read from `$HERMES_HOME/state.db`, the store
   `hermes sessions list` reads) carries a `role='tool'`, `tool_name='terminal'` result containing the
   nonce **and** the final answer carries it too.

Every other outcome fails in seconds with a named reason: no new session / no readable transcript, a
tool call to anything but `terminal`, a terminal call that did not print the nonce, or an answer that
does not carry it. A `tool_call_count` above zero is not evidence — only the transcript is. So a model
whose `tools` were dropped, disabled or broken by a snapshot change reds the smoke before the
120-minute step it protects, which is the whole reason the smoke exists. `issue-bot.yml` runs
`make hermes-smoke` in the same place as before; `tests/test_hermes_smoke.py` locks the prompt, the
four verdicts and the wiring (`make test-unit`), so a future edit cannot turn it back into a sentence.

**The bot decides before it implements.** It reads the issue *and its whole comment thread*
(`gh issue view <n> --json number,title,body,state,author,labels,comments` — the comments come with the
JSON, and `gh` **refuses** `--comments` together with `--json`, which is what broke every dispatch
until #268 fixed it), because the thread is where an issue is usually specified: a body
that says "add `--foo`" with a later comment "only for CPU builds" is a different issue. It then
picks ONE verdict, written to `triage.md`:

- **`implement`** — actionable as written; the branch/gates/PR path runs as before.
- **`refine`** — a real decision is still open or the acceptance criteria are missing: the bot
  posts ONE comment with an implementable restatement and labels the issue `agent:refined`. No PR
  that run; it does not rewrite someone else's issue body.
- **`close`** — already implemented, superseded, a duplicate, or not a change this repo can make:
  the bot comments the reason **with the evidence it checked** and closes the issue. A close
  whose verdict carries no evidence is **refused**, because "hard" or "vague" is a refine.

An issue labelled `agent:closed` is never picked again, so a close cannot loop, and it opens no PR — so
it does not consume the 3/day PR cap. **`agent:refined` is a marker, not a decision (issue #522):** the
restatement makes an issue *more* implementable, so a refined issue stays in the picker and the refine
verdict also adds `agent:ready` when the issue carries no queue label. While `agent:refined` sat in
`DECIDED_LABELS`, every issue the refiner touched became invisible to the implementer — a refine was
a one-way door.

**Every agent leg is unattended, and its prompt says so** (issue #543). `--yolo` auto-approves shell
commands and `--accept-hooks` auto-approves hooks, but neither answers the agent's own `clarify` tool: a
question in a detached run makes Hermes print `Input required; detached without cancelling` and exit 3,
leaving the tree unchanged and the leg reporting "changed nothing". Each of the five `hermes -z` prompts
(triage, implement, refiner, architecture, fetch) and `scripts/fix_bot_rules.md` therefore require: never ask,
never wait; a genuinely open decision becomes a `refine` with its `REASON` (or the safest reversible choice,
stated in the output). `issue-bot.yml` reports `rc=3` as "the agent asked for input" instead of
"changed nothing".

**A `close` queues what it cites** (issue #521). The picker only lists `agent:implement` (then
`agent:ready`), and the canonical issue a duplicate points at usually carries neither — so retiring
the copy left the real work queued nowhere. Measured: #400 was closed as a duplicate of the
unlabelled #254, and two days later #440 was closed as a duplicate of the unlabelled #399, with the
defect never once implemented. `apply-verdict` now reads the `EVIDENCE:`/`REASON:` blocks, and every
cited issue that is **open** and carries **no** agent label gets `agent:implement`, so the next run
implements the canonical issue. A cited PR number, typo or closed issue is printed and skipped, and
the issue being closed is never re-labelled.

#### The implementer edits `/repo` in place (issue #426)

`make implement-issue` runs Hermes in a `--rm` container with **one writable mount** —
`-v "$(CURDIR):/repo" -w /repo` — so the leg tells the agent, as a hard rule, that `/repo` is the only
tree it can write and the tree the job commits: edit it in place, **no git worktree**. AGENTS.md's
worktree rule is for a host agent with a real filesystem; inside this container `../llgenie-wt` is
`/llgenie-wt`, outside the mount, and it is deleted with the container — measured:

```
$ docker run --rm -v "$PWD":/repo -w /repo alpine:3 sh -c 'mkdir -p ../llgenie-wt/probe && echo lost > ../llgenie-wt/probe/f'
inside the container it exists: lost
$ ls ../llgenie-wt/probe
ls: cannot access '../llgenie-wt/probe': No such file or directory
```

The job — not the agent — commits and pushes, and `make issue-bot-changed` measures `/repo`, so work
done elsewhere is a loud failure rather than a silent one. `tests/test_bot_in_place.py` pins the prompt
rule and the single mount.

#### "Implemented" is measured from the tree (issue #428)

Hermes exits 0 whenever the conversation ends — including a run whose work was written outside the
checkout (run 39513850754 "committed" a file inside a container worktree that `--rm` deleted). The
workflow therefore never infers the outcome from the exit code: a `Detect what the implementation
changed` step runs `make issue-bot-changed`, which answers from
`git status --porcelain --untracked-files=all` with the bot's own run inputs excluded. The push step
requires `changed=true`, and the "fail loudly" step fires when the agent failed **or** the tree changed
nothing — so a no-op run pushes nothing, opens no PR, and reds the job naming the issue. A `git` that
cannot read the tree exits 2: an unreadable tree must never look like a green run.

#### A bot's run inputs are never repo content (issue #427)

Every leg writes its run input at the repo root: `issue.md` (the dispatcher), `triage.md` (the verdict),
`refine-in.md` / `refine.md` (the refiner), `pr-body.md` (the implementer), `comment.md` (the outcome
comment). They are **run inputs, not a change**, and `.gitignore` carries the whole set — so the push
step's `git add -A` stages repository content only and a run that implemented nothing stages nothing.

That is enforced, not remembered: `tests/test_bot_scratch_ignored.py` asks **real git** whether each
name is ignored, cross-checks the roster against the files that write them, and fails if a workflow
answers a missing entry with a `git reset -- <file>` exclude — that denylist is what committed
`triage.md` (`TRIAGE: implement`) as the "implementation" of #407 in PR #424. A new run input therefore
needs its `.gitignore` line (and the roster), not a wider `git reset`.

#### A bot PR's description comes from the run (issue #429)

The PR body used to be a fixed string — `--title "issue-bot implementation"` plus
`--wants "Verification notes land on the PR as CI runs it."` — so every bot PR opened with the same
three lines and no description of the issue, the fix or the benefit, while carrying `closes #<n>`.

Now the implement step writes `pr-body.md` (a run input, ignored like `issue.md`) with the four AGENTS.md
parts, and `make issue-bot-open-pr` builds the PR from it:

* the subject is the issue's own typed Conventional Commit (else `feat: <title>`) plus `(#<n>)`;
* `Issue:` must name `#<n>`, and `Issue:` / `Fix:` / `Benefit:` / `Technical:` must each carry real
  content — otherwise the command **refuses before it calls `gh`**, naming what is missing;
* the pushed commit's own file list (`git show --stat`) is appended, then `closes #<n>`.

`tests/test_bot_pr_body.py` is the rendered check `make check-pr-hygiene` cannot be: it runs the real
renderer, so a body that says nothing fails `make test-unit` instead of reaching a reviewer.

`make check-pr-agents-line` is the #792 AGENTS-preflight mounted in CI: it refuses a bot PR (any
commit from a bot email, `support@docondee.com`) whose body omits or mis-cites the `AGENTS:` line —
and the `BASE:` companion (issue #845) — whose rulebook is not reachable from both head and base.
It cannot run in the hermetic `ci-unit` chain (it needs the LIVE PR body), so both `ci.yml`'s
`guard` job and `scope.yml`'s docs gate run it beside `check-pr-closing`, fetching that body via
`gh api` (issue #1589) so a body-only fix clears on rerun; a push to main has no body and prints a
`nothing to validate` note instead of failing. Implemented as issue #1675.

`make check-pr-wiki-line` is the same shape for the `Wiki:` line (issue #6384): it reads the LIVE PR
body and reddens a bot PR that changes the wiki corpus or the agent skills without naming the wiki
record it consulted; `make wiki-line-report` prints what the gate reads.

`make check-pr-acceptance` is the #1792 issue-side verdict mounted beside `check-pr-closing`: it reads
the LIVE linked issue at merge time and holds a PR whose `closes #N` targets an issue with an unmarked
`## Acceptance criteria` `- [ ]` item (unless the PR names it out of scope under `## Not covered` with a
linked work item) or whose own body ticks a criterion the linked issue still has unchecked — the
acceptance-side sibling that stops a merge verifying green against an issue's unproven "done" (issue
#745). Its linked-issue set is taken from the PR body AND the joined squash commit messages (issue
#1815): GitHub's native close-on-merge reads the SQUASH text, so a `(closes #N)` that lives only in the
commit messages would otherwise auto-close a multi-lane rollout umbrella while its criteria are still
unticked — the gate now holds it (and the close parse is negation-aware: `does not close #N` is not a
close). Since #2187, an unticked box whose PR carries a TRUSTED approve verdict at the current head (a
`bot_verdict` marker, #852 — trusted author, APPROVER != MERGER, exact head) is reported
`acceptance-proven-awaiting-writer`, a distinct and non-red state: a verdict whose `reviewer=` names a
merge-path identity (`asimov-agent` owner PAT, `github-actions[bot]` APPROVER/job token) is the merger
approving its own gate evidence and proves nothing (issue #2244), and the write-back that ticks the box
(`acceptance_writeback`/`review_finalize`, #1644/#1808) is verdict-gated. Since #3337 that write-back
has a NARROW consumer: an `issues.edited` body carrying `(proven: (comment|review)=…/head=<sha>)` citing an
open PR at that exact head re-runs this same gate at that head; when the gate is genuinely green it
re-runs ONLY the failed `guard`/`scope` jobs there (`gh run rerun --failed`, same tree, never a full
fan-out or a push) and dispatches the manual `ci-verdict` re-judge, so the stale red rows are replaced
by real rows at the unchanged head (a distinct diagnostic check-run is posted but cannot substitute
for them). An unticked box or a non-ancestor head is never re-judged and stays red. A reviewed-green
close must not read as unproven. A genuinely
unproven box — no verdict, a `changes`
verdict, or a verdict at another head — still reds `acceptance-unchecked`; the gate exits non-zero only
when a BLOCKING finding exists. A criterion that demands the acceptance gate's OWN job verdict be green
(issue #2094) is reported `gate-circular`, a distinct non-red state: the box names `guard` /
`check-pr-acceptance` / `ci-verdict` / `judge` / `ci-scope-decision` — the very CI that must pass
before a peer criterion is provable — so the gate cannot pass until the box is ticked and the box cannot
be proven until the gate passes (measured 2026-11-08: item 2 of #2046 on PR #2051). Classifying it as
`acceptance-unchecked` would park a finished PR forever and force reviewers into a false tick or waive;
`gate-circular` names the loop and never holds a close whose other criteria are proven. The same
classification covers the run-fixer reactor's self-CI wording (issue #3402) — "green in the fixing
PR's CI run", "the guard firing on that job id", "green in CI on the same job that failed" — which
is the identical closed loop in different words: the fixing PR's own `guard` / `check-pr-acceptance`
job is the very CI that must pass before the criterion is provable. A product "guard" or an ordinary
"green in CI on the linux unit job" is never trapped — only the self-CI shape. When the canonical `## Acceptance criteria` section is ABSENT but
`- [ ]` checkboxes sit under
another `##` heading (issue #1811), a found-headings canary names those headings and refuses the
unproven close instead of silently passing. It is VERIFICATION only: it never ticks a box — that stays
`acceptance_writeback`'s verdict-gated seam (issue #1644). Both `ci.yml`'s `guard` job and `scope.yml`'s
docs gate run it beside `check-pr-closing`, fetching that body via `gh api` (issue #1589) and passing
the live squash range via `PR_BASE`/`PR_HEAD`; a push to main has no body and prints
a `nothing to validate` note instead of failing. Implemented as issue #1792, canary as issue #1811.
The gate also refuses a close on a rollout umbrella while a referenced LANE issue is still open
(issue #1859): even when the umbrella's own `- [ ]` boxes are all ticked, a `#<n>` the umbrella cites
in its body that is still OPEN and cites the umbrella back is held as `rollout-lane-open` — the half
#1816's unticked-criteria hold cannot see (measured #1849: #1856's squash auto-closed it while its
lanes were in flight). A referenced number that is a **pull request** is never a rollout lane
(issue #2088): the issues API answers `state: open` for a PR too, so the gate skips `pull_request`
whatever its state — otherwise the PR that implements an umbrella registers as that umbrella's own
open lane and holds its own close. A `closes` target already **CLOSED** (`stateReason COMPLETED` or a
merged PR) is likewise skipped as a lane, because an umbrella's closed lane is not open work — its
unticked criteria are still unproven, which is the *other* half and is reported separately. The lane
set is derived from the umbrella's own citations and probed live, never a hand-kept roster
(issue #301).

`make check-pr-sync-line` is the #1724 profile-propagation preflight mounted in CI: it refuses a bot PR
whose diff changes a directory under `agents/<profile>/` (a SOUL/skills/rule change) without reporting
its live re-sync — a `SYNC: <p> make sync-agent-profile PROFILE=<p>` line naming each touched profile.
The owner's rule is that behaviour-versioned changes must propagate from the tree INTO the live profile,
and that re-sync must be REPORTED so a reviewer can verify propagation happened, not just a commit.
It cannot run in the hermetic `ci-unit` chain (it needs the LIVE PR body and a live diff), so both
`ci.yml`'s `guard` job and `scope.yml`'s docs gate run it beside `check-pr-closing`/`check-pr-agents-line`,
fetching that body via `gh api` (issue #1589); a push to main has no body and prints a `nothing to
validate` note instead of failing. Implemented as issue #1724.

`make check-pr-commit-checkboxes` is the #2519 checkbox-parity preflight: a squash merge concatenates the
branch's commit messages into the commit that lands on `main`, so the COMMIT TEXT is the permanent record of
the acceptance checklist — measured on PR #2509, squash `49f0cc3be` carries `checked=0 unchecked=3` because
the bot pasted the issue's unticked `## Acceptance criteria` into its commit message and nothing read it.
The gate refuses a bot range whose commit text carries an unticked `- [ ]` under an acceptance heading
(`commit-unchecked-acceptance`), and refuses a PR body that declares N acceptance items while the commit
text carries fewer than N ticked `- [x]` boxes (`commit-acceptance-unmirrored` — the tick happened somewhere
but never reached the permanent record). `ci.yml`'s `guard` job runs it with the LIVE PR body beside
`check-pr-closing` (same `gh api` fetch, issue #1589); `ci-unit` runs the commit-side rule hermetically; and
the auto-merge lane re-runs the SAME findings against the live commits immediately before `gh pr merge`,
holding a green + CLEAN PR with a `commit-checkboxes: <finding>` deferral comment — one tick, three mirrors
(issue body, PR body, commit text); closing stays the ONE automatic act and the gate itself never ticks.
Implemented as issue #2519.

`make check-pr-openspec-change` is the #1807 OpenSpec-presence preflight mounted in CI: `ci-openspec`
(openspec-validate-all + openspec-tasks-check) validates the STRUCTURE and task ticks of every ACTIVE
change, but both only iterate EXISTING changes — an implementing bot PR that adds no change dir is
structurally invisible and CI-green. AGENTS.md (lines 27-53, MANDATORY) requires every change to start as
an OpenSpec change (`make openspec-new NAME=<name>` before the branch). This gate closes the presence
half: it refuses a bot PR whose final diff adds no file under `openspec/changes/<name>/` unless the body
names an ACTIVE change it implements against (`OPENSPEC: <name>`) or the PR is a pure docs/regen change
(nothing to spec-track). It never re-validates structure or ticks — the two existing openspec gates own
those, and they are not weakened. It cannot run in the hermetic `ci-unit` chain (it needs the LIVE PR
body and a live diff), so both `ci.yml`'s `guard` job and `scope.yml`'s docs gate run it beside
`check-pr-sync-line`, fetching that body via `gh api` (issue #1589); a push to main has no body and
prints a `nothing to validate` note instead of failing. Implemented as issue #1807.

`make check-pr-acceptance-form` is the #1796 PR-body form preflight mounted in CI: it refuses a bot
PR whose body carries no own `## Acceptance criteria` `- [ ]` checklist — the owner's universal form
rule that every issue a lane files AND every PR body it opens has a tickable acceptance section, each
criterion a `- [ ]` checkbox, one per provable outcome (a criterion a reviewer cannot tick is not one,
issue #745). It is the PR-BODY half of #1792 (the #1792 gate verifies the *linked issue's* criteria are
ticked at merge; this surface catches a body that never had the boxes at all). It reuses
`acceptance_writeback.acceptance_items` (imported, never restated) and is VERIFICATION/surface only —
never a #1088 merge-blocker, never a tick (that stays #1644). Both `ci.yml`'s `guard` job and
`scope.yml`'s docs gate run it beside `check-pr-closing`/`check-pr-acceptance`, fetching that body via
`gh api` (issue #1589); a push to main has no body and prints a `nothing to validate` note instead of
failing. Implemented as issue #1796.

`make check-pr-acceptance-body` is the #2352 PR-body acceptance gate mounted in CI: it refuses a PR
whose OWN `## Acceptance criteria` checklist is the SOLE vehicle for its acceptance record — an
engine-bump PR that closes no issue — when a box is unticked at the current head, or a `- [x]` tick
names no re-producible run id / command+rc+sha (`acceptance-body-unchecked` / `acceptance-body-tick-unprovable`).
The #1644 write-back seam and the #1792 issue-side check only read the ISSUE body, so an engine-bump
PR's body checklist was read by no gate: measured #2267 merged via armed auto-merge with all four
boxes unticked, `ci-verdict` SUCCESS, and the published-pin criterion FALSE at the merge head, the
manifest appearing only after the post-merge `engine-build push=true`. It fires ONLY in the sole-vehicle
scope: a PR that closes an issue stays with the issue-side `check-pr-acceptance` (#1644/#1792), and a
body with no checklist with `check-pr-acceptance-form` — neither is weakened. It is VERIFICATION only,
ticks nothing. Both `ci.yml`'s `guard` job and `scope.yml`'s docs gate run it beside
`check-pr-acceptance` with the LIVE PR body (`gh api`, issue #1589); `guard` is a row of the judged
`ci_scope.JOBS` table, so a red box reds the judged run → `ci-verdict` → auto-merge cannot arm. A push
to main has no PR number and prints a `nothing to validate` note instead of failing. Implemented as
issue #2352.

`make publish-scope-gates` is the per-gate verdict publisher mounted as the last step of `scope.yml`
(issue #3354). Before it, all ten `make check-*` gates ran as sequential steps of ONE job, so GitHub
published ONE `scope` check-run and only the first failing gate was readable from
`gh pr view <n> --json statusCheckRollup`; measured on the 20 PRs named in #3352 at `b6b404309`, 19
were red across four DIFFERENT gates (15 acceptance, 2 closing, 1 acceptance-body, 1 openspec), all
behind that one row. The publisher gives each gate its own named check-run — `scope/check-docs`,
`scope/check-wiring`, `scope/check-issue-bodies`, `scope/check-pr-closing`,
`scope/check-pr-acceptance-form`, `scope/check-pr-acceptance`, `scope/check-pr-acceptance-body`,
`scope/check-pr-agents-line`, `scope/check-pr-sync-line`, `scope/check-pr-openspec-change` — each
carrying the gate name, run id, and head sha in its output, beside the aggregate `scope` row the
ruleset requires. No gate is removed, re-ordered or weakened: every gate step uses
`continue-on-error: true` only to CAPTURE its outcome, and the publisher re-asserts that outcome as
the job's own exit status (1 when any gate failed); a gate that never ran publishes `skipped`, never
a green it did not prove. Posting is best-effort — a fork PR's read-only token cannot write
check-runs, which must never be mistaken for a gate passing. `make publish-scope-gates RESULTS=<path>
RUN_ID=<id> HEAD_SHA=<sha> REPO=<owner/repo> [RUN_URL=<url>]` reads `gate=outcome` lines; the guard
in `tests/test_ci_scope.py` derives the gate list from `scope.yml` and REDS naming any gate whose
publication line is missing. #3352 remains the mitigation for PRs already red; #3354 is the root
contract fix. Implemented as issue #3354.

#### Each write uses the token that can perform it (issue #430)

The PR step makes two different writes and needs two different tokens. `GH_TOKEN: ${{ github.token }}`
(`issues: write`) posts the comment that claims the issue and the `pr-open` marker;
`PR_TOKEN: ${{ secrets.BUMP_TOKEN }}` (the PAT) opens the PR, because a PR opened with `github.token`
does not trigger CI. One token for both is how a run created PR #424 and then died on
`addComment` — red after the side effect, with the issue looking unclaimed.

`open_pr()` therefore takes a per-call token (`_gh(…, token=)` sets `GH_TOKEN` for that child process
only) and posts the **comment before the PR**, so a token that cannot comment costs a comment attempt
and never a PR nobody has claimed. `tests/test_bot_pr_tokens.py` runs a real fake `gh` that records the
token it actually received, per call.

make rebase-bot-sweep     # which ONE open PR needs rebasing (BEHIND/DIRTY against main), with the reason for every pass-over
make rebase-bot PR=<n> HEAD_BRANCH=<b> HEAD_REPO=<owner>   # rebase it (agent resolves a conflict), verify, push --force-with-lease
make rebase-bot-abort     # abort a stopped rebase and return the tree to main (the run loops over many PRs)
make rebase-bot-agent     # the conflict hand-off: it asks Hermes to resolve a stopped rebase (the conflict prompt arrives on STDIN) and runs INSIDE the agent image
make rebase-sweep-record RECORD=<issue> DISPATCHED=<n> REBASED=<n> FAILED=<n> [LINES=<file>]  # the rebase lane's own sweep summary as ONE comment on the tracker (#2652, issue #2950); in CI it runs on the job token under rebase-bot.yml's `issues: write` grant (issue #3163)
**Every open PR is kept on `main` by a third bot** (`rebase-bot.yml`, issue #246), because
AGENTS.md's rule is that a branch behind `main` cannot be merged — so a stale PR blocks itself.
It runs on a manual dispatch (its 6-hourly clock `29 */6 * * *` was removed by issue #2701; the lane is classified keep-dispatch-only by issue #2703) and drains the backlog: **every eligible PR per run**, oldest first,
bounded by the `max_prs` dispatch input (default 10) and by the sweep's daily cap. A PR whose
rebase fails is aborted (`make rebase-bot-abort`), reported, and the run carries on.
rebase failures, but the run **records itself on the tracker**: the drain step names every
deferral (`UNKNOWN` deferrals and **check-in-flight** deferrals read from the sweep's
`deferred=#<n>` lines, failed picks from its own note) as a `- PR #<n>: <reason>` line, and the
record step (`if: always()`) posts `make rebase-sweep-record RECORD=2652` with the run's counts —
one `[rebase-sweep <UTC>] dispatched=N rebased=N deferred=N` comment per run, even when the drain
failed, so a passing sweep and a stalled one are distinguishable by reading #2652 (issue #2950,
same tracker as the merge lane's records; #3257). The only silent case is a decision that CRASHED
before it produced any output: the guard says so rather than recording zeros it never measured.
- `make rebase-bot-sweep` decides *which* PR — an open, non-draft PR against `main` whose merge
  state is `BEHIND` (a clean rebase) or `DIRTY` (conflicts). GitHub computes mergeability
  **lazily**, so a PR the list reports as `UNKNOWN` is re-asked through `gh pr view
  <n> --json mergeStateStatus` (bounded: `UNKNOWN_ATTEMPTS` re-queries, `--unknown-attempts` /
  `--unknown-delay`); a PR that stays `UNKNOWN` is reported as **deferred to the next run**,
  never silently counted as "needs nothing" (issue #453). It states a reason for every PR it
  passes over, never picks the same PR twice in one run (`SKIP=`, issue #467), and counts today's
  `<!-- bot-done: rebase-bot … rebased -->` markers toward the daily cap **without** treating them
  as a bar: a PR that a later merge re-dirtied is rebased again the same day. A **plain comment
  holds nothing** — a status note on the PR does not stop a rebase of a branch that is behind
  `main`. Only a `bot-claim` marker from another bot does, and only while it is fresh. A claim or a
  `gave-up` from a failed attempt is never the record (issues #457/#467) — so no label is invented
  and no PR is rebased in a loop — and it skips a fork it cannot push to.
- **It keeps out of the other bots' way.** It skips a PR with checks **in flight** (rebasing
  would cancel the run deciding it), but that pass-over is no longer silent: it is a named
  deferral — `deferred=#<n>` on stdout, a `- PR #<n>: …` line on tracker #2652, and a
  `<!-- bot-defer: rebase-bot … -->` marker on the PR itself, once per run. That marker is a
  **durable next-attempt record, not a claim**: it holds nobody, and the next sweep re-measures
  the live head before it pushes anything (issue #3257). A red PR whose only red is the
  staleness gate and is **measured behind** is taken here — the rebase is the precondition for `check-pr-base`, so
  "fix-bot owns a red PR" cannot swallow a stale one (#2071); a PR red for a real failing test
  stays the fix-bot's, the narrowing keying on the measured-behind fact, never the state
  string. It still takes a **conflicted** red PR, since a rebase is the precondition for fixing
  anything on it. The implementer cannot be raced (it pushes
  a new branch and only then opens the PR, so its PRs are fresh by construction), and the refiner
  never touches a branch. If the rebase bot and the fix-bot ever do collide, the fix-bot's plain
  fast-forward push and this bot's `--force-with-lease` mean the **second one is rejected loudly**:
  nothing is clobbered in either direction.
- **A third deferral class is an unowned, stale-behind PR** (issue #3316, at `d0d2cc7ea7`). Before
  the decision loop's first pick, the sweep scans every open PR and emits one read-only
  `deferred=stale-behind #<n> state=OPEN head=<sha> behind=<n> mergeStateStatus=<s> main=<sha>
  live-runs=<n> head-repo=<r> at=<ts> next-owner=llgenie-ci-pipelines-maintainer
  next-event=next-main-move` line for each qualifying PR. Four suppressing seams keep the line
  honest: the PR must be at least `STALE_BEHIND_MIN = 5` commits behind, carry no live
  `bot-claim:`, belong to no active landing task, and have no check-run in flight at its head; an
  unreadable answer is `None` and never becomes a deferral. The scan re-measures a fork's head by
  immutable sha and reports it — it never pushes to a different remote. These lines only read:
  they never claim, post, push or feed the decision, and `rebase-bot.yml` copies them verbatim
  into the persisted sweep artifact with `stale-behind=N` on its first line, so the named next
  owner and next event travel with the readout. Nothing is rebased for staleness alone: #1015
  still governs. The behaviour's own record is the existing
  `agent-wiki/2026-11-29-stale-behind-readout-3316.md` note and its `docs/changes.d/` row; this
  paragraph names the output class in the governing contract, it does not restate that change.
- **A conflicted PR has NO checks, and that is an answer rather than a crash** (issue #801). A
  `DIRTY` PR gets no CI run at all — GitHub cannot build a merge ref for it — so
  `gh pr checks <n> --json state` exits **1** with `no checks reported on the '<branch>' branch`
  for exactly the PR this bot exists to rebase. That one exit is read as "neither in flight nor
  red"; every OTHER non-zero read is still a hard failure, and a failed read now **names the PR it
  could not judge** (`error=#<n> (<branch>): …` on stdout, quoted by the run's `::error::` line)
  instead of leaving a bare exit code with no PR attached — the shape that let a red run and the
  dead PR never meet. The drain step's `failed_prs` lists every PR it picked and did not rebase, and
  each of those carries the reason on the PR itself.
- `make rebase-bot` does the work: rebase with `rerere` **off** (a recorded resolution from an
  earlier rebase is not trustworthy), and on a conflict hand the stopped rebase to Hermes with what
  each side means plus the hard rules (preserve both sides, never weaken a test, keep a recipe's
  TAB). The agent is reached through a **snapshot of `Makefile` taken before the checkout**
  (`make -f <snapshot> rebase-bot-agent`) and the container runs Hermes directly (still through
  the one `$(nous-alias)` model pin), because a conflict
  can be *in* `Makefile` and `make` cannot parse a file that is mid-rebase (issue #460). Then it
  checks the result structurally — `make -n ci-unit` parses, `make lint`, and the
  wiring guard — every gate chained with `&&`, so ANY failure blocks the push (`;` used to report
  only the last one), and the runner provides the test image `make lint` runs in (issue #455).
  The gate mounts the checkout, not `$(REPO)`: the job exports `REPO` as the slug, and Make would
  otherwise hand docker `asimov-agent/llgenie` as a volume name and abort a rebase it had already
  resolved (run 39727049030). It pushes with **`--force-with-lease`** to the **PR's own head remote**: a fork
  PR goes to the fork, never to `origin`. It never merges, and a resolution it cannot finish is
  reported on the PR and left for a human — with its stopped rebase **aborted**, so the run's next
  decision still has a parseable `Makefile` (issues #460/#464). The step that runs it exports
  `GH_TOKEN`, because the
  outcome comment (and the `done` marker inside it) is a `gh` write: without it the push landed
  and every comment failed (issue #453).
make issue-refiner-pick   # keep the backlog implementable: spare capacity -> the oldest issue that is not decided/claimed
make issue-refiner        # step 1: Hermes REVIEWS that issue (refine-in.md) and writes its verdict to refine.md
make issue-refiner-apply ISSUE=<n>  # step 2: ONE comment + the agent:refined label (never a PR)
make issue-dedup-pick               # which two UNCLAIMED open issues look like the same defect -> dedup-in.md
make issue-dedup                    # the agent decides: DUPLICATE: #<older> + EVIDENCE, or DISTINCT: + REASON
make issue-dedup-apply COPY=<n>      # retire the copy (comment citing the canonical + agent:duplicate) and queue the canonical
**A companion bot reviews the backlog — the issues that have not been implemented yet.** It is a
separate workflow (`issue-refiner.yml`) that runs **on a manual dispatch** (its hourly clock `43 * * * *` was removed by issue #2701; classified keep-dispatch-only by issue #2703) and reviews **one issue per run**: open,
oldest first, not already reviewed (`agent:refined`), not claimed for implementation, and not already
linked to a pull request — i.e. an issue no PR answers yet. It opens **no PR at all**: its outcome is
ONE comment plus the `agent:refined` label, which is what stops it reviewing the same issue twice.

**The duplicate sweep (`issue-dedupe.yml`, issue #553) ran FOUR times a day** (`51 */6 * * *`; clock off per issue #2701, dispatch-only now) because
neither the refiner nor the implementer ever compares two issues: one improves an issue per run, the other
implements one, so the same defect filed twice is implemented twice — or the better specification is retired.
The host picks the most similar pair of **unclaimed** open issues deterministically (title+body token Jaccard,
older as canonical) and the agent decides `DUPLICATE: #<older>` with an `EVIDENCE:` block or `DISTINCT:` with a
`REASON:`. A duplicate close retires the **copy** only — one comment citing the canonical, the
`agent:duplicate` label, the close — and the canonical issue is queued (`agent:implement`) when it carries no
queue label, so the work is never lost. **An issue carrying any agent label is never a candidate and never a
target**: `agent:implement`, `agent:ready`, `agent:refined`, `agent:closed`, `agent:duplicate` — and a
**bot-generated tracker issue** (its body carries a `<!-- <name>-bot:` marker) is skipped too, because two
architecture-refresh issues are near-identical by construction and would pair at 0.78 with no real answer
(measured: #494/#517); the first live run then picked #411/#423, which really are the same filed-twice failure. The sweep
therefore cannot race the implementer or the refiner, and cannot re-open a decision.
The only thing it refuses to do is race the implementer: while an issue is *waiting* for it
(labelled `agent:implement`/`agent:ready` with no PR yet) the run says so and yields; once that issue
has a PR it is not waiting for anyone and the next dispatch proceeds. Hermes does the *review* —
explicit acceptance criteria, scope in/out, the surfaces it would touch, and any open decision
**named as a question** rather than decided. It never rewrites an issue body and never merges.

- **Cap**: at 3 PRs already opened today, the run logs `cap reached: N/3 today, next issue
  tomorrow`, exits 0 and changes nothing. The numerator counts the bot's own PRs by the branch
  shape the dispatcher creates (`agent/issue-<n>-<slug>`, read with `gh pr list --json
  headRefName,author,createdAt`), never by a login: the bot opens its PRs with the owner PAT, so
  they are authored `asimov-agent`, and counting `github-actions[bot]` read 0 every day (issue #409).
  Never a batch.
- **Pick**: exactly ONE issue — labelled `agent:implement` first (oldest label
  first), else the oldest open `agent:ready`. When you want a specific issue
  implemented, add the `agent:implement` label to it (or run the workflow
  dispatch with its number).
- **Claim**: a marker comment plus the branch slug, so a second concurrent run
  cannot grab the same issue.
- **The agent step** (`make implement-issue`): Hermes reads `issue.md` +
  `AGENTS.md` at the repo root and implements — Makefile-driven verification,
  no weakened or mocked tests, nothing dead (a script/test must be named by a
  make target), the issue → branch → OpenSpec → code → PR lifecycle, never
  pushes, never merges, never touches `main`. Every token (the model key, the
  owner PAT, the Nerve/JEV provider key) comes from a CI secret at run time and
  is never baked — the container's supervision is wired by #238, below.
- **Follow-ups**: once the PR is open, issue #246 keeps it rebased (one PR per
  day) and #222 repairs it when a check goes red — the implementer does not
  grow its own loop.

### The JEV decision layer in the container (issue #238)

The agent image carries the host's **Nerve plugin**, so the bots run with the same JEV decision
layer the host runs. That layer is what makes an autonomous run *cheaper and more accurate*: it
answers the cheap decisions — which step next, is this edit the right one, does this satisfy the
check, is the turn even worth starting — so the expensive model calls are spent only where they
are needed. The intended trade is **more JEV calls, fewer LLM calls**: fewer tokens, better
accuracy, and a faster run, with the context curation keeping the prompt to the part of the repo
that matters.

It is **not** a gate on the bots and not a stand-in for the review a PR gets. The bots are
autonomous: nothing in this path may stop a run.

```bash
make agent-jev-preflight   # report whether the layer is available for this run (never blocks)
make nerve-profile-check   # prove the rule the build enforces: a setting whose module the profile
                           # does not register is inert, so the build fails (issue #611)
make agent-image           # the image: Hermes CLI + the pinned nerve plugin + its settings + the profile
make agent-image-ref       # ghcr.io/<registry>/llgenie/agent:latest (publish points it at the content hash)
make issue-bot-image       # the same image, for the issue-bot (alias of agent-image)
```

- **Build** (`containers/agent/Dockerfile` → `scripts/install_nerve_ci.sh`): the plugin is
  installed at an immutable commit (the v0.3.1 release commit) in **three steps, not one** (issue
  #585): `hermes plugins install keeltrace/hermes-nerve --ref <40-char sha> --no-deps` clones and
  records provenance without resolving anything, the script then **drops the plugin's optional
  `laya` extra** from the installed `pyproject.toml`, and `hermes plugins enable nerve` resolves
  what is left. Why: `--yes-deps` makes Hermes take a **universal** `uv lock` (every marker split,
  not just this image's), and `laya==0.3.3` requires `torch>=2.0.0`, which publishes no wheels for
  `python_full_version >= '3.14'` or `sys_platform == 'android'` — so the lock had no solution, the
  plugin was never admitted, and **every agent image build failed** (which is every bot job, since
  `agent-jev-preflight` is each one's first step). The extra is dead weight here: the bots run the
  plugin's default `reflex_backend` (`jev`), never the Laya sidecar backend, and the plugin imports
  laya lazily inside a function. Adding `[tool.uv] environments` to the plugin's own pyproject does
  **not** help (measured) — Hermes generates its own workspace and does not inherit it. The removal
  is asserted, not assumed: a pin that stops declaring `laya` fails the build and names #585 instead
  of resolving extras blind. The wiring follows the plugin's own `docs/SETUP.md` and mirrors the
  host:
  - the documented **nervous-system block** under `plugins.entries.nerve.settings` (a value
    written one level up is never read): `nervous_enabled`, `nervous_turn_admission`,
    `nervous_mode: correct_next`, `nervous_challenge_confidence: 0.86`,
    `nervous_call_threshold: 0.58`;
  - the provider: `jev_provider: typesafe`, `typesafe_model: jev-latest`;
  - `context_engine_mode`/`context_curation_mode: apply` (`apply` is where prompt tokens are won;
    the schema default is `shadow`, which only measures) — and they only do anything because the
    profile below registers `context_governor`;
  - the **action gate in `advisory`**, the host's mode: the pre-tool decision is logged and steered,
    never blocked, so a run still opens its reviewable PR. It needs the `action_gate` module, which
    the profile below registers (`gate_scope: all`, `allow_tool_override: false` — the model may not
    overrule the layer);
  - `work_supervision_mode: shadow` by default, because the host's `operator` profile does **not**
    register `work_supervision`: a non-shadow mode would ask a module that is off to do something.
    `advisory`/`enforce` are available as build args, together with a profile that enables it
    (`lean`, `marie_kondo`);
  - the **profile sidecar** `${HERMES_HOME}/nerve/profile.json` = the host's profile `operator`
    (reflex, nervous, action_gate, context_governor, receipts, local_learning), written through the
    plugin's *own* `save_profile` so it is validated and atomic, and carried in the settings as
    `nerve_profile` too (the host writes both places). A named profile decides which modules
    register at all — and settings cannot switch one **on**, only off — which is why issue #611
    shipped "apply" curation and an advisory gate that were both inert under `lean`;
  - the **parity check** (`scripts/nerve_profile_check.py`, run by the build against the *installed*
    plugin's `PROFILES` table): it fails the build when a written setting's module is not enabled by
    the profile (`gate_mode` ≠ `off` → `action_gate`; `context_engine_mode`/`context_curation_mode`
    not `shadow|off` → `context_governor`; `work_supervision_mode` ≠ `shadow` → `work_supervision`;
    `nervous_enabled` → `nervous`), and prints the resolved module set. `make nerve-profile-check`
    runs the same rule on two synthetic tables, so `make test-unit` locks both directions without an
    install.
  - the dead pre-0.3.1 block `plugins.entries.hermes-nerve` is removed if a base image has it:
    Hermes never reads it, and nerve warns about it at startup.
  The build **fails** when the plugin did not land, when the ref is not an immutable SHA, when the
  profile is not one the plugin knows, or when a provider key is present in the *build*
  environment — a key in a build layer is a leak.
- **Run** (`scripts/agent_jev_preflight.sh`, reached through `make agent-jev-preflight`, and run by
  `make implement-issue` / `make fix-loop-image` before any agent work): it reports whether the
  plugin is in this `HERMES_HOME`, whether the key is available, whether the plugin is *enabled*,
  and whether the provider answers a real decision call (the plugin's own
  `scripts/live_api_smoke.py`, no stand-in). The key travels as `-e TYPESAFE_API_KEY` from the
  `TYPESAFE_API_KEY` repo secret (`issue-bot.yml`, `fix-bot.yml`) and is written into the image's
  `HERMES_HOME/.env` (mode 600), because Hermes resolves credentials per home rather than from the
  environment; the value is never printed. **When the layer is unavailable the run continues**,
  loudly: a missing key, a plugin that is not installed, a provider that does not answer — each is
  reported with what to do about it, and the bot does its work with more LLM calls and more
  mistakes for the reviewer to catch than a JEV-assisted run would make. In a workflow the run is
  **annotated** either way (`::notice` when the layer is ready, `::warning` when it is not, plus a
  line in the job summary), so "is JEV on?" is answerable from the run page instead of a log grep. `NERVE_REQUIRE=1` turns
  the report into a failure instead, and **both bot workflows arm it** (`make agent-jev-preflight
  NERVE_REQUIRE=1`): a bot run does not start with the JEV engine off — the layer is a precondition
  for an autonomous run, and an ordinary manual or local invocation keeps the report-and-continue
  behaviour.
  A bot job whose step runs the required mode does it through `make jev-preflight-required
  REPO=<owner/repo> RUN_URL=<run>` (issue #802): the exit status is unchanged (the step stays red), but
  a failure now names its failing class (`key-missing`, `plugin-missing`, `plugin-disabled`,
  `hermes-missing`, `smoke-missing`, `provider-unsupported`, `provider-no-payload`,
  `provider-unreachable`, `unknown`), the measured line and that class's fix in the run's own output,
  and files ONE issue per class — deduped by `<!-- jev-preflight: <class> -->` on the body's first line,
  labelled `agent:implement`. A later run of the same class prints the existing issue and files
  nothing, so "the bot did not run" is answerable from the issue list instead of a step name. A LOCAL
  invocation of the same target files nothing at all (`--local` whenever `GITHUB_ACTIONS` is not
  `true`): a host-local precondition is not a repository failure, and a person running the target must
  not write to the issue list (measured 2026-10-28, that mistake filed #809, now closed). The
  `issue-dedupe` job carries `TYPESAFE_API_KEY` for exactly this, and the `issue-dedup` recipe forwards
  it into the leg's container (`-e TYPESAFE_API_KEY`, as `issue-refiner` does) — until #802 neither
  did, every picked pair died in the preflight at 13:34Z on 2026-10-28, and no issue tracked it.
A bump PR publishes the images it built (`make push-engine` is a step of every
`engine-image-*` job), but those jobs run in parallel with the `install` job, so
`make ci-install` waits first: it runs `make ci-wait-engine-images ARCH=cpu` before
`make ci-install-run`. It resolves exactly the tags `make install` pulls and polls
the registry manifest until each one is published, naming and failing on a tag that never
appears (it never builds an image and never pulls a different one).

**An absent tag has two causes and the gate names which one it saw (issue #893).** The
`install` job runs in the same runner queue as the `engine-image-*` cells that publish the
tags it wants, so under queue pressure the producer is still `queued` when the wait's
budget runs out — and a 404 after 30 honest minutes reads exactly like a wrong pin.
`scripts/install_engine_launchers.py` therefore reads its producers' own job state from the
Actions API (`GET /actions/runs/<id>/jobs`, which is why the job carries `actions: read`),
joining on the cell name `engine-image-<engine>-<variant>`:

- `queued` / `in_progress` — the runner queue, not the tag. The wait keeps going, up to
  `PUBLISH_WAIT_QUEUE_MAX_S` (75 min), and then fails as **`BLOCKED — the producer cell
  <job> is still queued after N minutes with no runner: this is the runner queue, not a bad
  tag`**, telling the reader to re-run rather than touch the pin.
- `completed` with any conclusion — the producer has published its tag or never will, so the
  wait shortens to a two-minute grace (a registry manifest can lag its own push, and a verdict
  at zero would be a flake dressed as a defect) and then fails as **`NOT FOUND`**, naming the
  cell and its conclusion (`concluded success and <ref> was never published` / `concluded
  failure`). This is the real defect case.
- no state readable (a host run, or a token without `actions: read`) — the old 30-minute
  budget, and the message says the queue *cannot be ruled out* rather than pretending to know.

Both bounds are finite and the relation to the job's ceiling is pinned by
`tests/test_ci_publish_order.py`: 75 + the 20-minute reserve for the pull/install/dry-run/
uninstall stays under the job's `timeout-minutes: 120`, so a hung producer can never hold a
runner for GitHub's six-hour default. The OS branch lives in the gate target: macOS pulls
no engine image, so its run of the gate does no lookup and
`ci-install` stays the same on both OSes. Without that gate the first run of a new pin fails
`[install] FAIL llama.cpp/cpu: not published` while its own build job is still pushing
the tag (issue #169).

The same race used to red `make test-unit`, from the other side: the real-registry case in
`tests/test_ci_publish_order.py` resolved the **current checkout's** plan, so a bump PR asked GHCR
for the tag it was itself publishing, and every bump PR arrived `1 failed` (`#665`, `#663`). That
case now checks exactly the engines whose committed params this change did **not** move, and prints
the ones it defers (`[publish-order] deferred to ci-wait-engine-images: [...]`): a repinned engine's
brand-new tag is `make ci-wait-engine-images`' business, which is the gate that can wait. On `main`,
where nothing differs from the base, every engine is still checked (issue #672).

> **Why a wrapper?** `scripts/llgenie_serve.py` imports the `gguf`/`numpy` packages that live in the
> venv, so it must be launched with the venv python. The `~/bin/llgenie` wrapper does
> exactly that; the `llgenie.py` symlink keeps editors/`--list` pointing at the real file (which lives at
> `scripts/llgenie_serve.py`).

## No secret value reaches a log (#283)

Every key this repo uses travels the same way: a CI secret, `docker run -e VAR` (the **name**, never
`VAR=value`), and a guard that echoes only the variable's name when it is missing. `make
check-secret-output` (in the `ci-unit` job) keeps that true for **all** of them — `NOUS_API_KEY` /
`NOUS_PORTAL_API_TOKEN`, `GH_TOKEN` / `BUMP_TOKEN` / `GITHUB_TOKEN`, `HF_TOKEN`, `TYPESAFE_API_KEY`,
`FIRECRAWL_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`:

The list is ONE (`scripts/check_secret_output.py::SECRET_VARS`) and it is the same list the transcript
redactor reads, so a key cannot be half-covered. `tests/test_secret_output.py` compares it against both
the `secrets.<NAME>` a workflow reads **and** the Makefile's `AGENT_SHELL_KEYS` (the credentials the
agent image receives), so a newly forwarded key that is missing here reds `make test-unit` (#379):

| rule | what it fails on |
|---|---|
| `secrets-in-run-block` | `${{ secrets.X }}` — or GitHub's own `${{ github.token }}` / `${{ github['token'] }}` — interpolated **inside** a `run:` block: it becomes part of the script text and of its output; pass it through `env:` |
| `prints-secret-value` | a printing command that expands a secret's value, e.g. an echo of a token variable. Printing the variable's *name*, and redirecting a value into a `chmod 600` file, are not violations |
| `xtrace-with-secrets` | `set -x` in a file that also reads a secret: xtrace prints every expansion |
| `value-in-argv` | `-e VAR=$VAR` / `--build-arg VAR=$VAR`: the value lands in the process list, not only in the environment |
| `env-dump` | a bare `env` / `printenv` whose output reaches the log |
| `key-shaped-literal` | something that looks like a live credential, committed (a deliberate test value carries `secret-output: test value` in its file) |
| `whole-stdout-into-output-file` | a command's whole stdout redirected into `$GITHUB_OUTPUT` (`cmd | … >> "$GITHUB_OUTPUT"`, `$(cmd) >> "$GITHUB_OUTPUT"`): the file must hold `key=value` only — `make` echoes its recipe line, which is enough to fail the step with `Invalid format` after the work is done. The quoted form `echo "k=$(…)" >> "$GITHUB_OUTPUT"` is correct and stays green |
| `whole-stdout-into-log` | `… \| tee /dev/stderr`: the whole stream copied into the job log, where only *registered* values are masked, so a transformed one sails past. `tee <file>` is fine |

GitHub masks a registered secret in its own logs, and that is **not** enough: masking is a filter over
the log stream, so a transformed value (base64, a URL, a slice) sails past it, and nothing is masked in
a log a job uploads itself. `make secret-output-report` shows which files name a secret and whether any
of them prints it.

### A committed credential VALUE is scanned for too (#360)

The rules above read the *shapes a script prints*; they cannot see a key written in another provider's
shape (a PAT, a JWT, an AWS-style key, a bearer inside a URL). gitleaks runs in its own pinned image for
that, and CI runs it in the linux job before the gates:

```bash
make secret-scan            # working tree (the finding is redacted; the file and rule are named)
make secret-scan-history    # git history — refuses a worktree, where .git is a file
make secret-scan-self-test  # plants a fake credential; the scan MUST catch it (a scanner that
                            # silently does nothing is a false green)
```

A finding is removed and its key rotated — never allowlisted. `.gitleaks.toml` extends gitleaks'
default rule set (a config without `[extend] useDefault = true` scans *nothing*) and allowlists only
documented non-live fixtures, each named by path so a reviewer sees the decision. `make secret-scan`
needs a container engine, so it runs on Linux; macOS runs the rest of the loop.

`make secret-scan` reads the **committable set**, not the whole filesystem (issue #382):
`scripts/secret_scan.py` exports `git ls-files -c -o --exclude-standard` — the tracked files plus the
untracked files that are not ignored, i.e. exactly what `git add` would take — and points the same
pinned image and config at that export. gitleaks' own `dir` mode honours no `.gitignore`, so scanning
the checkout directly reported findings inside `tests/__pycache__/*.pyc` (gitignored bytecode carrying
the test suites' own sentinels) on a tree with no uncommitted change, and printed the "rotate the key"
remediation for files nobody can commit. `make secret-scan` also separates the two non-zero exits: `1`
means the scanner **found** something, anything else means the scan **could not run** and says so —
a scanner with no verdict is never reported as a clean tree or as a credential.

## The credential reaches the AGENT's shell (#358)

Every key the bots use also has to survive **Hermes's own terminal filter**. Hermes strips provider
credentials from the terminal tool on purpose (`NOUS_API_KEY`, `GH_TOKEN`, `FIRECRAWL_API_KEY`,
`HF_TOKEN` … are on its blocklist, and `env_passthrough` can never re-allow one), so a key forwarded
as `-e NOUS_API_KEY` reaches the container and the Hermes process while the **agent's own shell reads
it EMPTY** — the bot then does nothing and the run stays green. Measured on a host with the real
Hermes, with sentinel values only:

```console
$ NOUS_API_KEY=SENTINEL python3 scripts/agent_shell_keys_check.py NOUS_API_KEY
[agent-shell-keys] NOUS_API_KEY: container=set agent-shell=EMPTY (MISMATCH; _HERMES_FORCE_NOUS_API_KEY NOT forced; value never printed)
rc=1
$ NOUS_API_KEY=SENTINEL _HERMES_FORCE_NOUS_API_KEY=SENTINEL python3 scripts/agent_shell_keys_check.py NOUS_API_KEY
[agent-shell-keys] OK: 1 credential(s) visible in the agent's shell.
rc=0
```

The one sanctioned way through is the `_HERMES_FORCE_<NAME>` form. The Makefile keeps **one list** —
`AGENT_SHELL_KEYS` (`NOUS_API_KEY`, `GH_TOKEN`, `HF_TOKEN`, `TYPESAFE_API_KEY`) — exports
`_HERMES_FORCE_<NAME>` from `<NAME>` **by reference** on the host (the value is never on a command
line, in a recipe or in a log, so `ps` cannot see it), and every agent leg carries
`$(AGENT_SHELL_FORWARD)`, so the plain name and its forced twin always travel together.

```bash
make agent-shell-keys-check                                    # prove it, inside the agent image
make agent-shell-keys-check AGENT_SHELL_CHECK_KEYS="NOUS_API_KEY TYPESAFE_API_KEY"
                                                               # narrow it to the keys this job has
```

The check drives Hermes's **real** terminal environment (`LocalEnvironment`, the code the agent's
`terminal` tool uses) inside the agent image, prints lengths only (never a value or a prefix), and
fails closed: a key that is missing from the container, or a Hermes that cannot be found, exits 2 —
`--allow-unconfigured` is the sole local opt-out and no workflow uses it. `issue-bot.yml`,
`fix-bot.yml`, `issue-refiner.yml` and `rebase-bot.yml` each run it before their agent work, so a job
whose credential cannot reach the agent stops in seconds instead of after a 120-180-minute run.

## The agent's transcript is redacted before it prints (#359)

A bot's agent stream is the job's console output, and GitHub's masking is a filter over the stream —
a transformed value (URL-encoded, base64, a slice) sails past it, and nothing is masked in a log a job
uploads itself. So every public agent leg (`issue-refiner`, `issue-bot-triage`, `implement-issue`,
`hermes-smoke`, `rebase-bot-agent`, `agent-jev-preflight`, `fix-loop-image`) runs through ONE seam:
the command's stream is captured to `hermes-run.log` (gitignored, never printed, never uploaded), the
console prints only the redactor's bounded tail, and `hermes-run.scrubbed.log` is what the bot
workflows upload as the `agent-transcript-redacted` artifact.

```bash
make scrub-log LOG=hermes-run.log OUT=hermes-run.scrubbed.log   # redact a captured stream by hand
make fix-loop-image LOG=/tmp/fix-loop.redacted.log   # LOG= now receives the REDACTED copy
```

`scripts/scrub_log.py` reads the secret values **by name** from the environment (the list lives once,
in `scripts/check_secret_output.py::SECRET_VARS`), masks every raw / URL-encoded / base64 spelling of
each, plus credential shapes (`ghp_…`, `hf_…`, `sk-…`, `Bearer …`) it never had in its environment,
and prints a redaction COUNT — never a value, never a prefix. A missing input exits 2: a stream that
cannot be read must never read as a clean run. `make scrub-log LOG=… TAIL=120` (or `HERMES_LOG_TAIL=120` for a leg) widens the printed tail.

## The agent's masked web reach (#362)

Hermes ships a bundled `browser-firecrawl` plugin keyed by `FIRECRAWL_API_KEY`, so the capability is
already in the agent image — what was missing is a sanctioned leg that uses it with the key never
printed, and a smoke that dies in seconds when the key is dead instead of returning an empty result a
run reports as success.

```bash
make agent-fetch URL=https://example.com OUT=fetched.md   # one URL -> its markdown, INSIDE the image
make search-smoke                                         # one real request, hard budget, loud on 401/402/403
make search-smoke BUDGET=4000                             # how much markdown to keep/print
```

The key travels through the #358 seam: `FIRECRAWL_API_KEY` is in the Makefile's ONE `AGENT_SHELL_KEYS`
list, forwarded by NAME plus its `_HERMES_FORCE_` twin, so `make agent-shell-keys-check` proves the
**agent's own shell** can see it (Hermes strips provider credentials from its terminal tool). The
prompt reads the value from the environment, states that it is never printed, echoed or written, and
writes only the fetched text. `scripts/fetch_smoke.py` reads the key by name, makes one request with a
bounded response, and fails with the HTTP code on 401/402/403 or on a 200 that carries no
`data.markdown` — "no results" is never healthy. A missing key is exit 2 with the variable's name.

`search-smoke` runs on the repository secret: the `search-smoke.yml` workflow (issue #381) fires on a
hand dispatch by the owner/collaborators (its daily slot 07:11 UTC was removed by issue #2701; classified
keep-dispatch-only by issue #2703), where
`make agent-shell-keys-check AGENT_SHELL_CHECK_KEYS=FIRECRAWL_API_KEY` proves the **agent's own shell**
sees the key *before* `make search-smoke` spends it. The key travels by NAME (`docker run -e`) and never
on a command line. While the secret did not exist the target was human-run only and recorded in
`tests/fixtures/host-only-wiring.json`; that record is deleted, because `make check-wiring` fails a
recorded exception CI now reaches.

### The reach is deployed: a bot leg uses it, and the URLs are checked (issue #380)

**Issue #362** built the leg and the smoke, and **no bot leg called either** — so the capability was unreachable
from a run, and nothing said which URLs the bots depend on. That half is now wired:

```bash
make web-coverage                                    # one line per URL with its HTTP status; non-zero on a dead one
make web-coverage ISSUE_FILE=refine-in.md            # ... for the URLs a given issue names
make issue-evidence ISSUE_FILE=refine-in.md OUTDIR=fetched MAX=3   # pre-fetch them for the agent
```

`make issue-refiner` (the bot leg) runs, in order: `make agent-shell-keys-check` with
`AGENT_SHELL_CHECK_KEYS=FIRECRAWL_API_KEY` (the key must reach the **agent's** shell first, #358), then
`make issue-evidence`, which extracts the URLs the picked issue names and pre-fetches each with the
**real** `make agent-fetch` leg (capped at 3 — each fetch is a model call), writing `fetched/index.md`.
The review prompt reads that index as evidence, and a URL it could not fetch is recorded as UNKNOWN,
never as false. `make web-coverage` is deterministic — no model call and no key: a 404 is dead for a bot
too, and a `401/403` is **reachable** (the resource exists; the bot simply has no credential), which is
a different problem from a link nobody can read. `tests/fixtures/bot-facing-urls.md` is the declared
list it checks when no issue names a URL, and `search-smoke.yml` runs it on each dispatch.

## A bot leg refuses to start on a missing key (#363)

A leg that forwards a key its job never set used to spend the runner first — pull the agent image,
start a container, then fail inside Hermes on a 120-180 minute-timeout job, with a log that reads like
a model problem. Every leg now runs the guard **before** the image is ensured:

```bash
make require-env KEYS="NOUS_API_KEY TYPESAFE_API_KEY"   # name-only, exit 2 when one is missing
```

`scripts/require_env.py` prints the variable's name, never a value, and exits 2 — a missing secret is
a loud failure, never a skipped check. The suite derives the roster from the Makefile (every target
that starts the agent image must run the guard before `scripts/ci_images.py ensure agent`), so a new
leg without one fails `make test-unit` instead of costing a run. That includes the web-reach legs
(`agent-fetch` keys on `NOUS_API_KEY` + `FIRECRAWL_API_KEY`, `search-smoke` on `FIRECRAWL_API_KEY`),
which landed while this change was open (#362/#369).

## The implementer's step exports `GH_TOKEN` (#364)

`make implement-issue` forwards `-e GH_TOKEN`, and the issue-bot job now exports it on the step that
runs the leg (`github.token`; the PUSH keeps the owner PAT). The suite enforces the general rule — for
every bot workflow, the step that runs a leg must export each key that leg forwards, and a sibling
step's `env:` does not count — so a leg whose token the job never sets fails `make test-unit` instead
of forwarding an empty value that looks wired.

## The code-review bot (issue #269)

A bot that reads the **tree and the pipelines** and files issues for what is actually wrong. It is
**analysis, never implementation** (AGENTS.md, #231): it never edits a file, opens a PR, merges, or
comments on anyone's PR — its entire output is one issue per finding, and every issue carries the
evidence the finding came from, so a reviewer can check the claim without re-deriving it.

```bash
make code-review-scan REPO=asimov-agent/llgenie            # the checks: tree + pipelines -> findings (writes nothing)
make code-review-scan REPO=asimov-agent/llgenie STATIC=1   # skip the two checks that read the GitHub API
make code-review-file REPO=asimov-agent/llgenie            # file ONE issue per NEW finding, capped (CAP=, default 3)
make code-review-file REPO=asimov-agent/llgenie DRY=1      # preview what it would file
```

`.github/workflows/code-review-bot.yml` runs it weekly (Monday 07:31 UTC, its own slot) and on
`workflow_dispatch` for the owner/collaborators, guard first, then scan, then file.

The checks, and the two limits they are held to:

| check | what it catches |
|---|---|
| `workflow-inline-scripts` | a workflow `run:` that invokes a repo script directly instead of a make target (a step whose whole job is gh/git orchestration is exempt, as the rule says) |
| `secrets-not-defined` | a workflow reads `secrets.X` and X is not one of the repo's secrets — GitHub substitutes an **empty string**, so the job does not fail at startup, it fails later wherever that value is used |
| `workflow-never-ran` | a workflow with its own events that has never run — never verified, only reviewed. `workflow_call`-only files are exempt: GitHub counts a reusable workflow's runs under its **caller** (`ci.yml` calls `pipeline.yml` three times and reports 892 runs while `pipeline.yml` reports 0) |
| `cron-collisions` | two workflows scheduled at the same minute+hour on overlapping days (only fixed slots are compared — an hourly cron fires many times a day by design) |
| `reusable-orphan` | a `workflow_call` pipeline that nothing calls, so nothing can run it |

**Idempotent by contract**: a filed issue carries `<!-- code-review:<key> -->`, the filer skips any
key it has already filed, and a cap (3 per run) bounds a bad run — a weekly run on an unchanged tree
files nothing and stays quiet. The two API-backed checks need a token with admin to read the secret
list; without one they warn loudly and skip rather than filing a claim they cannot support.

## Agents push to the base repository, never to the fork (issue #910)

A PR whose head lives in another repository is a **cross-repository** PR, and it costs three things this
repository has already paid for: a `pull_request` run from a fork receives **no repository secrets** (the
empty `secrets.BUMP_TOKEN` that made the old in-workflow merge job report `success` while merging nothing —
#481, which is why `auto-merge.yml` is a `workflow_run` workflow); approval follows the **fork's** own review
semantics instead of this repository's; and every sweep then needs two remote rules, "push back to the PR's
own head" and "never push a fork head to upstream", whose ambiguity has already produced near-misses.

So the rule is: **agents push branches to `asimov-agent/llgenie`.** The two remotes on a checkout are not
interchangeable, and their names have been known to move — read `git remote -v` before any push.

| remote (as configured on this host) | URL | what agents push here |
|---|---|---|
| `upstream` | `asimov-agent/llgenie` | **yes — this is the one**; a branch here makes a same-repository PR |
| `origin` | `andyholst/llgenie` (the owner's fork) | no; it is the historical path, kept so existing PRs still resolve |

On the second main repository on this host (`/home/asimov/repository/git/llgenie`) the same two URLs are
called `origin` (base) and `fork` (the owner's) — the **names** differ per clone, the **rule** does not.
Push to whichever remote's URL is `asimov-agent/llgenie`.

**What the check does about it:** `make check-pr-heads` reports every open PR grouped by head repository and
**names each cross-repository one** with the reason and the remedy. It is a **warning, never a failure** —
the fifteen existing cross-repository PRs are legitimate and merge as they are, and a check that fails on
them would teach the next person to skip it. `make pr-heads-report` prints the same view without the check's
one-line verdict. A caller that has decided cross-repository heads are unacceptable can ask for the strict
form (`python3 scripts/pr_heads.py check --strict`), which is how the policy stays a decision rather than a
default.

### The merge intent is armed when the PR is created (issue #912)

`allow_auto_merge` is on and `auto-merge.yml` can approve and merge a green PR, but a PR that nobody armed
sits `MERGEABLE/BLOCKED` with `auto=none` until a human clicks. Measured on one night: **32 of 41** open PRs
had to be armed by hand, after the fact. So arming is a producer default, not a sweep:

```bash
make arm-auto-merge AUTHOR=<login>        # arm every open PR that is not a draft and not already armed
make arm-auto-merge DRY=1 AUTHOR=<login>  # print what would be armed, call nothing
make arm-auto-merge-report                # the unarmed ones, with author and mergeable state
```

`scripts/arm_auto_merge.py` runs `gh pr merge <n> --auto --squash`. It never merges by itself — `--auto` only
arms, and GitHub (or `auto-merge.yml`) performs the merge when the required checks pass. It skips a **draft**
on purpose: arming one would queue a merge intent for something nobody can review, and drafts are banned
outright (#873). It skips a PR that is **already armed**, so running it twice is a no-op rather than churn.

A live `make arm-auto-merge-report` is the honest status line for this rule: `44 open PR(s): 11 unarmed, 33
already armed or draft`.

## A stacked PR has no CI verdict at all (issue #945)

`.github/workflows/ci.yml` triggers `pull_request` with `branches: ["main"]`, and on a
`pull_request` event **`branches` filters the BASE branch, not the head**. So a PR whose base is
another feature branch is not "waiting on CI" — it gets **no run at all**, and `gh pr checks`
prints `no checks reported`, which reads like an unfinished job rather than an absent one.
Measured on three stacked PRs (`#944`, `#929`, `#921`, all based on
`feat/agent-profile-implementer-skill`): `statusCheckRollup` had **0** entries each, `gh run list
--branch <head>` returned **0** runs, and closing/reopening the PR (the `reopened` activity) did
not change that — the filter is on the base, not on the activity type.

Two consequences that decide how a stacked PR is handled:

- **A stacked PR can never be "green",** so it must never be merged on the strength of its checks:
  merging it into its base is the only correct move, and the base's own PR carries the verdict for
  `main`.
- **The rebase-first rule is not stylistic.** Stack to keep review small, but the moment the base
  lands, retarget (`gh pr edit --base main`) or rebase onto `main`, because until then no gate in
  this repository is inspecting the head.

`AGENTS: <sha>` in a PR body is the check a reader can make by eye: if the base is not `main`, the
`AGENTS` line is quoting a tree the PR will not merge into.


## A green, conflict-free PR is merged by CI (issue #482)

Landing a PR no longer waits at a keyboard. The `auto-merge` workflow
(`.github/workflows/auto-merge.yml` — a `workflow_run` on `CI` **and** on the docs-class `ci-scope`
completion, see #493 below; issue #1227 makes a green docs-only head reach it too) squash-merges a pull request
the moment its run is green **and** the PR is conflict-free, and deletes the branch. The shape is
`trending-local-llms`' `auto-merge` job in `qa-validate.yml`, which is the model for every bot in this repo.

**A finished PR is armed when it is done, not when it is approved (owner directive 2026-10-29, #873).** A rule of
that directive: arm only on a PR whose base is `main`; a stacked PR arms on retarget.
The last
push or the last green check is the trigger: the producing lane moves the PR into the merge queue itself —
`gh pr merge <n> --squash --auto` — and then **reads `autoMergeRequest` back** and states the arm time in its
comment, because that command exits 0 while arming nothing when the base is not the default branch (issue #964)
or auto-merge is disabled. A finished but unarmed PR is invisible to every sweep. One exception: a PR the owner
explicitly forbade is reported `auto=none (owner instruction)` with the line where that instruction lives.
(This paragraph is itself measured against `upstream/main` `98466eb`.) Companion: `do-not-merge` is only for a
real defect with the resolving issue named in the same comment, and never on a merged PR — a hold with no
removal condition is abandonment, and a hold on a merged PR blocks nothing.

```bash
make auto-merge PR=<n> REPO=asimov-agent/llgenie [HEAD_SHA=<sha>] [APPROVE=1] [DRY=1]  # the decision + the merge
make auto-merge-explain PR=<n> REPO=asimov-agent/llgenie     # why it was (or was not) merged — writes nothing
make auto-merge-recheck REPO=asimov-agent/llgenie [MAX=5] [DRY=1] [RECORD=<issue>]  # retry the PRs the gate deferred at their current head; RECORD posts the sweep's own `[sweep <stamp>] merged=… approved=… deferred=…` record comment on that issue (issue #2652); in CI the record comment runs on `RECORD_TOKEN` (the job token, `issues: write`) because the owner PAT behind `BUMP_TOKEN` cannot post ISSUE comments (issue #2953)
make check-merge-on-red PR=<n> REPO=asimov-agent/llgenie  # exit non-zero when the head has a red check (issue #1386)
make alert-merged-red REPO=asimov-agent/llgenie [MAX=20] [DRY=1]  # comment once on a merged PR whose head was red
make stacked-merge-detect REPO=asimov-agent/llgenie [MAX=20] [DRY=1]  # report PRs merged into a non-`main` base (issue #963)
make verify-closure PR=<n> REPO=asimov-agent/llgenie         # did `closes #n` actually close?
make auto-merge-resolve REPO=<owner/repo> RUN_ID=<id> HEAD_OWNER=<owner> HEAD_BRANCH=<branch>  # run -> PR number
make auto-merge-channel REPO=<owner/repo> HEAD_SHA=<sha>  # which engine merges the head: CI, or this sweep (a docs-only head has no CI run)
```

**Every number this box reports names the sha it was measured at (fleet rule 15, #873).** `auto-merge` fetches
`upstream/main` and notes the sha it branched from before it measures anything, `make` exposes it as
`HEAD_SHA=<sha>` on the merge commands, and every line that carries a count — a baseline, a decision, a
deferral — states the head sha it was taken against. A number without its sha reads like a fact about time,
not about one tree: #953's ratchet recorded `34/14` at the cut, and by the time the rebase arrived `main`
measured `107/151` — a guard asserting a board its own repo had already outgrown. The same shape as a `0`
printed while `#904` carried the label (issue #948): an instrument that does not say which tree it looked at is
believed, and believed about the wrong one. This box's own work is bookended the same way — one PR comment when
work starts (issue, branch, the main sha, what "done" means) and one when it finishes (head sha, the proof,
what is left open), and a measurement answered at a stale head replies with the sha the correction is taken at
plus the command that showed it. A gate's baseline is re-asserted against the fetched `main` before it is
trusted, never quoted from the moment it was cut.

What it will and will not touch:

| condition | result |
|---|---|
| every PR-relevant job **succeeded** + `mergeStateStatus: CLEAN` | **merged** (squash, branch deleted, head pinned by `--match-head-commit`) |
| `DIRTY` (conflicts), `BEHIND` (stale), `BLOCKED` (check/review pending) | deferred to a human, job prints the reason, exits 0 |
| draft PR, a **third-party** fork (only `andyholst/llgenie` is trusted), head branch `main` | never merged |
| head moved after the run started | deferred: the newer run decides |
| `do-not-merge` label | **held** — the human escape hatch; remove it and the next green run merges |
| a head check-run concluded `failure`, `timed_out`, or `startup_failure` (`scope`, `ci-verdict`, `linux / unit`, or any other job) | **not merged** — the gate defers and does not use `--admin`. `skipped` and `cancelled` are not a red pipeline (issue #1386) |
| `gh pr merge` **refused** because a sibling run already landed the same PR (a concurrent merge — issue #2236) | **success, never a red run** — the gate re-reads the PR, sees `MERGED`, and verifies the closure; there is nothing to defer |
| `gh pr merge` **refused** while the PR is still open | deferred to a human with the refusal reason **on the PR**, exits 0 — never a red run |

**It publishes what it acted on (fleet rule 14, #873).** The automation is a lane too, so every act is
written where a reader looks rather than only in a job log: a merge posts one comment naming the
**run id** (`GITHUB_RUN_ID`), the **head sha judged** and the decision, and a deferral posts the
one-line reason (`BLOCKED: review required`, `stale head`, `held`, …). The merge announcement is posted
*after* the merge call returned, so a run whose merge GitHub refused never announces one, and it is
idempotent per head — a recheck of an already-merged PR adds nothing, while a moved head announces
again because the earlier marker described a different tree.

The merge runs with the owner PAT (`secrets.BUMP_TOKEN`), never the job token: a merge made with
`GITHUB_TOKEN` starts no workflows, so the post-merge run on `main` — the one that publishes the engine
images — would never happen. Right after merging, `make verify-closure` reads the PR's own
`closingIssuesReferences` and **fails, naming the issue**, when a claimed `closes #n` did not bind, so an
unbound keyword is a red run instead of an issue left open on the board.

**A landing has two halves and each carries its own exit code (issue #5024).** Run 46992887298 merged PR
#5021 and then read `[verify-closure] #5015: OPEN` five seconds before the close landed, exiting 1: the
closure read was the last statement of `make auto-merge`, so the lane reported a landed merge as a failed
merge. `scripts/auto_merge.py::landing_verdict` now names the halves — `0` (`LANDING_OK`) landed and
verified, `3` (`CLOSURE_UNVERIFIED`) landed with an unbound keyword, `2` (`NOT_MERGED`) never merged — and
the workflow passes `CLOSURE_STEP=1` so the merge step exits on the merge decision alone, writes
`landed=true|false` to `$GITHUB_OUTPUT`, and the closure read runs as the step
`verify the merged PR closed its issues`, gated on `steps.merge.outputs.landed == 'true'`. A merge that
landed is never reddened by the keyword read, and an unbound keyword still reddens the lane — on the step
that can actually fix it.

**The merge runs in `.github/workflows/auto-merge.yml`, a `workflow_run` workflow — not a job in `ci.yml`**
(issue #493). A `pull_request` run **from a fork** receives no repository secrets, so the job that used to live
in `ci.yml` saw `secrets.BUMP_TOKEN` as the empty string: #481's run was green and the job `succeeded` while
merging nothing. A `workflow_run` workflow executes in the base repository with the base repository's secrets,
acts only on a pull-request run that concluded `success`, checks out the **base** branch (it holds a write
token, so it never runs PR code), resolves the PR from the run, and calls the same `make auto-merge`. The
runs endpoint 404s for a fork run, so that lookup falls through and the fallback searches by
`head:<branch>` — `gh pr list --head owner:branch` matches a same-repo branch only and found nothing for
**Follow-up #502.** The fallback is `make auto-merge-resolve` (`scripts/resolve_run_pr.py`, issue #508): `gh api`
prints a 404's error *body* on stdout, so run `39735179724` read that JSON as a PR number, skipped the
fallback it was meant to trigger, and then died writing it to `$GITHUB_OUTPUT` (`Invalid format`) — the
gate never reached `make auto-merge`. Only a digits-only value is a PR number now; anything else is
"no answer" and falls through, nothing resolving is a loud failure, and the workflow runs the make
target so CI and the host run the same tested code. A missing
token is a red run (exit 2), never a silent deferral. It merges a PR only when its author is the repository
owner, a collaborator with write access, or the bot (a bot PR is authorised by who triggered the CI run) —
the same gate `ci.yml`'s `guard` job applies to a run. A stranger's green PR is deferred, even from the
trusted fork.

**The decision asks `gh pr view` only for fields `gh` actually has (issue #513).** `gh` refuses the whole
`--json` call on an unknown name, so an invented field (`authorAssociation`) killed every run before the
decision — no PR was ever auto-merged. The requested names now live in one constant
(`PR_VIEW_STATE_FIELDS` / `PR_VIEW_FIELDS` in `scripts/auto_merge.py`), the bot rule reads `author.login`
alone (an `app/github-actions` or `…[bot]` opener is allowed only when the run's ACTOR is the owner, a write
collaborator, or the bot), and `tests/fixtures/gh-json-fields.json` (issue #2975, re-homed from the
older `tests/fixtures/gh-pr-view-fields.json`) records each guarded `gh … --json __probe__`'s
own allowlist — a unit test fails on any name that is not in it, and every fake-gh in the suite
enforces the same roster via `tests/gh_fake.py`, so the next invented field is a red
`make test-unit` instead of a silent exit 2 in the merge workflow.

Two things make a deferral honest rather than silent (issue #491):

- **A green PR blocked only by a required review is approved by the OTHER identity, then merged**
  (issue #524). GitHub refuses a pull request approving its own author, so the job approves as the account
  that did *not* open the PR and then merges the pinned head with a plain `gh pr merge` — the path
  `trending-local-llms` gets for free because its `master` carries no review rule. `--admin` is only the
  last resort, for a PR whose author *is* the merge token's account; GitHub refuses that bypass wherever the
  review rule is enforced for admins (measured: PR #523, run 39816912388), so such a PR defers with the
  reason on itself. Setting the optional `APPROVER_TOKEN` secret to the other allowed identity's PAT lets
  those bot-authored PRs be approved and merged too. A stranger's green PR is never approved. Conflicts, a
  stale branch, a draft and `do-not-merge` are still deferred. **The job then waits, bounded, for the
  approval to take effect** (issue #531): GitHub computes `mergeStateStatus` asynchronously, so an instant
  re-read still says `BLOCKED` — the job polls for up to ~30 s and merges as soon as the PR is `CLEAN`. A PR
  that never converges defers with the state it stayed stuck in, never an empty reason.
- **Every deferral posts one comment per head SHA** with the reason and what would unblock it, so the PR
  answers "why is this not merged?" itself. `make auto-merge-explain` prints the same verdict at any time. **A deferral is retried, not parked**
(issue #545): `make auto-merge-recheck` (on every `CI` completion, and on a 30-minute cron backstop at **odd
minutes**, `3,33 * * * *` — issue #560: the `:00`/`:30` cron it replaced produced 0 runs of 66, while every
odd-minute cron in this repo fires) re-runs the same
decision for every open PR whose deferral marker names its current head, so a blocker that clears without a push — a secret added, a review
posted, `do-not-merge` removed, a pending check finished — is finished by the next sweep. A read that answers `mergeable: UNKNOWN` — GitHub computes it asynchronously right after a run — is **waited for** (`settle_mergeable`, bounded 6 × 5 s) instead of being treated as a verdict (issue #558).

The agent still never runs `gh pr merge` itself (AGENTS.md rule 7): it pushes, drives the PR green and
stops — CI lands it, or a human does when the job defers.

### A bot's review verdict is a comment, never an approval (issue #852)

**A bot review is a verdict written on the thread, and a bot never approves and never needs a second
identity.** Every bot here pushes with the owner's PAT, so the PR author *is* the owner account and GitHub
refuses the approval itself: `gh pr review --approve` answers `Can not approve your own pull request`, and
`reviewDecision` can never leave `REVIEW_REQUIRED` on a bot-authored PR. Adding a second PAT to dodge that
would only move the problem (the author is whoever pushed) and would put an owner credential in the review
path, so the verdict is machine-readable instead:

```text
<!-- bot-verdict: head=<40-hex sha> run=<run id> verdict=approve reviewer=<login> -->
```

`scripts/bot_verdict.py` is the ONE producer and the ONE parser of that mark:

```bash
make bot-verdict VERDICT=approve|changes HEAD=<full sha> RUN=<run id> REPO=asimov-agent/llgenie PR=<n> [REVIEWER=<login>] [NOTE=] [DRY=1]
make bot-verdict-read REPO=asimov-agent/llgenie PR=<n> [HEAD=<sha>]   # what the merge gate would read
```

**A write-back is claimed on the PR, not announced only in prose (#3272).** Before a trusted-verdict
write-back the reviewer posts a machine-readable `bot-claim:` naming the `verdict` work, its `ttl=`
deadline and the run/task id; immediately before writing it re-measures `headRefOid` and refuses a
moved head; and it posts a `bot-done:` release when the verdict lands or is abandoned:

```bash
make bot-verdict-claim REPO=asimov-agent/llgenie PR=<n> BOT=llgenie-pr-reviever TTL=45 [RUN=<run-or-task-id>] [DRY=1]
make bot-verdict-claim-check REPO=asimov-agent/llgenie PR=<n> HEAD=<full-sha> BOT=llgenie-pr-reviever
make bot-verdict-done REPO=asimov-agent/llgenie PR=<n> BOT=llgenie-pr-reviever WHAT=done [RUN=<run-or-task-id>] [DRY=1]
```

`RUN=` on the release is the token the claim was held under (issue #5034): pass it and the
`bot-done:` marker carries `run=<id>`; omit it and the release recovers the token from that bot's
newest live claim (#5030). A leg that never posted its own claim gets a nameless release only when
it also omits `RUN=`.

`claim-check` exits 2 when the head moved, no live claim from that bot holds, a later `bot-done:`
released it, or `ttl=` elapsed. The `verdict` work value is added to the shared claim registry by
sibling issue #3270; rebase-bot's use of the marker is #3271. The rule itself is stated in the
reviewer's `agents/llgenie-pr-reviever/SOUL.md` and versioned in its skill body and reference (#3282).

**A claim ages by the system that owns its token (issue #5027).** `run=` is opaque, and a token can
only be aged by the system that issued it. A decimal id is a GitHub workflow run, so the reader asks
GitHub; a kanban task id (`t_…`, #3358) names no run at all, so the same reader asks the board
(`HERMES_KANBAN_DB`, default `~/.hermes/kanban.db`) and a task whose status is `done`, `archived`,
`released`, `crashed`, `timed_out` or `failed` releases the claim instead of freezing the subject for
the whole TTL. A board the reader cannot read — no file, no table, no such task, a blank status —
answers `None`, and `None` never releases: "we could not check" is not "it is gone" (#291). The whole
probe, both branches, stays in `scripts/bot_claims.py`, which `make check-claim-reader` enforces (#799).

**The verdict is CALLED, never definition-only (issue #1550).** The producer shipped with no caller
(`#852`'s `## Not covered`: *"No lane posts a verdict yet"*). The caller is `review-verdict.yml`,
triggered on a submitted `pull_request_review`: it resolves the exact head the review judged and the
run that measured it, and runs `make bot-verdict VERDICT=approve|changes HEAD=<head> RUN=<run id>
REPO=asimov-agent/llgenie PR=<n>` — posting the marker as the workflow's own token
(`github-actions[bot]`, a trusted relay) and naming the TRUE review event's author in the `reviewer=`
slot — so the gate accepts a workflow-authored marker only when that reviewer is a genuinely DISTINCT
identity, and this caller DROPS an approve review authored by a merge-path identity (`asimov-agent`
owner PAT, `github-actions[bot]` APPROVER/job token), because the merger approving its own gate
evidence is never an independent verdict (issue #2244, approver != merger). `tests/test_bot_verdict.py`
greps `.github/workflows/`, `agents/` and
`scripts/` for a caller and fails when none exists — a producer can never again ship with no caller.
The reviewer lane (`llgenie-pr-reviever`) is updated to run the same target from the host (its own
SKILL/SOUL, routed separately); it covers the heads this workflow's read-only fork event cannot.

Three rules make it safe, and each is a test rather than a convention:

- **The head is written INTO the verdict, and a stale verdict does not count.** `auto_merge.decide()`
  accepts "reviewed by a bot verdict at head `<sha>`" only when `<sha>` equals the PR's CURRENT
  `headRefOid`: a verdict describes one tree, and a push after it would otherwise merge unreviewed code.
  The producer refuses a short sha for the same reason — a prefix is not a head.
- **The run that proved the head is written too, and a head must actually be verified.** `make bot-verdict`
  requires `RUN=<id>`, the marker carries `run=<run id>`, and the producer refuses a post without it —
  a verdict that names only a sha cannot be audited (#1551). And a verdict can only clear the block on a
  head that has a *concluded green* Actions run: the shared `auto_merge.no_concluded_green` read asks the
  same question the CI-triggered merge job's `conclusion == 'success'` carries, so both the CI-triggered
  path and the scheduled recheck defer a verdict on a head with zero runs, an unfinished run, or no
  completed-success exit — absence-of-red is not green (#1551).
- **An approve verdict's `run=` must itself be a concluded-success run at that head (#2035).** The `run=`
  slot is the record of WHICH run proved the tree, so resolving it as the newest *completed* run could
  name a red sibling at the same head (a flaky re-run, a cancelled superseded attempt). Both producers
  gate it: `review-verdict.yml` resolves `select(.status=="completed" and .conclusion=="success")`, and
  `bot_verdict.post` refuses (rc 2) an `approve` whose `--run` is not a concluded-success run at `--head`.
  A `changes` verdict may cite any run — it names the run that found the problem, not one that proved
  the tree green.
- **The marker is not an approval and not a label.** It cannot flip `reviewDecision`, it cannot be
  mistaken for a human sign-off, and it posts one comment per (head, verdict) — a repeated run is quiet.
- **It cannot be forged, and the approver must be distinct from the merger.** A PR comment may be
  written by anyone, so a verdict counts only when the comment's author is one of the repository's own
  identities or a bot login. When a repo identity or the reviewer lane writes the marker directly, the
  `reviewer=` must equal that author — a stranger cannot write `reviewer=andyholst` and borrow a
  trusted name. When the review-verdict workflow token (`github-actions[bot]`) authors it, `reviewer=`
  is the TRUE review event's author and must be a genuinely distinct identity; an APPROVE verdict that
  names a merge-path identity (`asimov-agent` owner PAT, `github-actions[bot]` APPROVER/job token) is
  the merger approving its own gate evidence and never counts (issue #2244, approver != merger). A
  `changes` verdict from any trusted reviewer still holds the PR — asking for work is always safe.

Because the required review cannot be moved by a marker, the merge of a verdict-cleared PR is the
`--admin` path (the block is the identity, not a check — this branch has no required check in its
protection), and a refusal is a deferral with the reason on the PR, never a red run. A `changes` verdict
at the current head holds the PR even when its merge state is otherwise clean. The workflow that reads all
of this must keep firing by itself, which is the guard
`tests/test_bot_pipeline_isolation.py::test_auto_merge_fires_by_itself_when_a_pr_run_completes` (issue
#874) — a verdict reader is worthless behind a workflow that only runs when a human clicks it.

### Green ⇒ merged is permanent policy, and the tree half is guarded (issue #874)

**A pull request whose pipeline is green and whose state is `CLEAN` is squash-merged by CI, and this
behaviour is never removed from these pipelines** (owner instruction, 2026-10-28). #874 was filed because it
was switched off by hand and nothing in the tree failed: the file was still there, the workflow was
`disabled_manually`, and green PRs simply accumulated at `BLOCKED`. Three properties are policy now, and a
change that breaks one is a red `ci-unit` instead of a review argument:

| property | where | guarded by (`make test-unit`) |
|---|---|---|
| the workflow stays in the tree, named `auto-merge` | `.github/workflows/auto-merge.yml` | `tests/test_bot_pipeline_isolation.py::test_the_auto_merge_workflow_is_in_the_tree_and_keeps_its_name` |
| it fires **by itself** when a `CI` run on a pull request completes (`on.workflow_run`, `types: [completed]`), and its `merge` job still demands `conclusion == 'success'` | same file | `tests/test_bot_pipeline_isolation.py::test_auto_merge_fires_by_itself_when_a_pr_run_completes` |
| the decision keeps `REQUIRED_STATE = "OPEN"`, `REQUIRED_MERGEABLE = "MERGEABLE"`, `REQUIRED_MERGE_STATE = "CLEAN"` and the `do-not-merge` hold — `UNSTABLE`, `BLOCKED`, `DIRTY` and `BEHIND` all defer | `scripts/auto_merge.py` | `tests/test_auto_merge.py::test_the_merge_gate_still_requires_a_clean_pr` |

The `schedule` (`3,33 * * * *`) is the retry **backstop** for a deferral, never the trigger the guard
accepts: a workflow whose only automatic trigger is a cron merges nothing until that slot arrives, and one
reachable only by `workflow_dispatch` merges nothing until a human clicks it.

**A repo-level mute is not visible from the tree, and the guard says so.** `disabled_manually` is GitHub's
own state, readable only through the API, so a hermetic `ci-unit` cannot assert it; what the tree half can
prove is that nothing in the repository makes the workflow unreachable or inert. `allow_auto_merge` — the
repository-level switch `gh pr merge --auto` needs — is owner-only for the same reason.

Since #902, the API half is guarded where the API is reachable — the **all-pipelines sweep**
(`make all-pipelines-sweep`, issue #1102), which already reads live `gh api .../actions/workflows`
state for every workflow. `scripts/all_pipelines.py` reads `bots/pause.toml` (`never_pause`) and a
workflow in that set that the API reports `disabled_manually` is **FORBIDDEN disabled**: it fails the
sweep loudly instead of being a benign `DISABLED` row, because a green PR has no path to a merged one
(the `state == disabled_manually` half of the #874 guard). The tree half below stays the hermetic
boundary; the API half makes the mute itself a red run instead of a review argument.

**A second API half exists for the daily security scan** (issue #1285). `security-scan.yml` — the
daily vulnerability admission gate — is *not* in `never_pause` (it may legitimately be paused under
#902's recorded starvation pause), but a `disabled_manually` or never-ran (no recent run within the
daily cadence) gate is nonetheless a red industrial alarm, not a benign `DISABLED` row: `make
all-pipelines-sweep` renders it `ADMISSION GATE DOWN`/`ADMISSION GATE STALE` and FAILS the sweep, so
the board can never read a silently-silent scanner as "scanned clean".

**A third half guards the sweep itself** (issue #1291). `all-pipelines.yml` is itself a pipeline — a
weekly Saturday watcher with a `workflow_dispatch` trigger — and a gate nobody runs is not a gate, so
the observatory must prove it is still on cadence. `make all-pipelines-sweep` reads the sweep's own
previous run (its own `SWEEP_GATE_MAX_AGE_HOURS` window, mirroring the daily `50 h` admission gate);
when that run is older than the weekly cadence it renders `SWEEP UNSEEN (last run \<date\> @ \<sha\>)`
and FAILS the sweep, so a stopped weekly watcher is as red as a stopped daily scan — the sweep can no
longer read as "nothing to report" merely because it stopped running.


### A queue is not a verdict — measure runner supply before any merge, rebase or cancel (issue #817)

A CI run that sits `queued` or `in_progress` is, first, a runner that has not started — it is **not**
a signal that the PR it carries is broken. On 2026-10-28 a saturated runner pool made 18 runs
`queued` with 0 `in_progress`, every open PR read `BLOCKED`, and `auto-merge` / `fix-bot` /
`rebase-bot` correctly did nothing: a backlog of PRs read like a backlog of broken ones, and one
recommendation was to *merge to drain the queue*, which cannot work. The rule that stops that
misread is the sentence in the heading: **a queue is not a verdict on the PR it carries.** (The
written rule is this lane's own proposal on issue #2655; carrier PR #825 was closed unmerged by the
owner and its diff is not revived verbatim.)

Measure supply before touching anything — two commands answer "is the queue the problem?":

- `gh run list --limit 100 --json status` — the status mix. Repo-wide `queued` with nothing
  `in_progress` is runner supply; a **single** PR with an empty check-rollup and
  `mergeStateStatus: DIRTY` is a branch needing a rebase. The two lookalikes are told apart by
  scope, not by patience.
- `gh run view <id> --json jobs` — the per-job wait, to see the one matrix cell that starved.

Then the no-push rule, with its measured cost (#817): `ci.yml` sets `cancel-in-progress` on the
`pull_request` trigger, so a push re-queues the whole matrix and deepens the queue it was meant to
clear. **Freeing a queue is not a fix; letting one long matrix finish is.** Do not "merge to drain
the queue", do not cancel a live matrix to free slots, and do not open a fresh PR against a healthy
branch to route around a starved one. A job cancelled mid-flight and one that never started look
identical from an alarm. When the defence already exists, use it: `make queued-alarm`
(`scripts/queued_run_alarm.py`, `minutes` default 30) and the restore measurement
(`make bots-restore-health CMD=measure`) make the same read; trust their verdict over re-deriving
the distinction.

One queue shape is not supply at all but a **ghost squat — its own issue, the sibling of this rule
(#2656)**: runs parked `queued`/`in_progress` for days with no linked PR and a deleted head branch
(or whose job records have expired, so `in_progress` can never conclude). That shape reads like
starvation but is neither a broken PR nor a live matrix — report it for owner action and let the
alarm classify the squat. Never cancel ghosts on your own authority: the fleet reserves cancellation
for the owner's explicit word.

### The pause is recorded as data; the restore condition is a measurement (issue #902)

The 2026-10-28 pause (16 bot workflows `disabled_manually`, 15:50–15:51Z, under runner starvation
#817) is recorded as data in **`bots/pause.toml`** — the pause's *source of truth*: `paused`
(the set), `never_pause` (the workflows that must never be paused: `auto-merge`, `ci`, `pipeline`,
`published`), `restore_first`/`restore_after` (the re-enable order), and `restore`
(N/K/L — the queue-health measurement). `gh workflow list --all` is the *observation* that confirms
or contradicts it; a workflow the API reports `disabled_manually` that `pause.toml` does not list is a
silent break, not a decision.

The restore condition is measured, not guessed: `make bots-restore-health CMD=measure REPO=owner/repo`
samples the live queue and the queue is healthy when N consecutive readings, K minutes apart, each
show every queued `pull_request` CI run reaching `in_progress` within L minutes of creation
(`bots/pause.toml` `restore.*`). When healthy, `make bots-restore-health CMD=restore` prints the
ordered re-enable list — the cheap common bots (`fix-bot`, `security-bot`, `registry-sync`,
`engine-bump`, `issue-dedupe`) first so the board wakes early, the heaviest (`security-scan`,
`engine-build`) last so they do not re-saturate a just-drained queue.

Every engine producer cell now carries a disk floor derived from the base image it pulls:
`make engine-headroom-report` prints each cell's derived floor and runner label from
`mk/engines.mk` and the registry, and `make check-engine-headroom` fails RED when a producer cell
declares no base image, so its headroom cannot be derived (issue #6341). The point is that an
oversized cell is measured against the image it actually builds on rather than a hardcoded guess,
which is what lets `make ci-free-disk` and the engine lane plan the bump without exhausting the
runner disk.

### Which workflows may be paused — and which never

Pausing a bot leg is legitimate. Pausing the merge path is the defect #874 is about. Measured 2026-10-28
(`gh workflow list --all`), the paused set — the **only** workflows that may be paused — is the bot fleet:

> architecture-bot, code-review-bot, engine-build, engine-bump, engine-bump-rebase, fix-bot, issue-bot,
> issue-dedupe, issue-refiner, publish-agent-image, queued-alarm, rebase-bot, registry-sync,
> registry-sync-review, run-failure-reactor, search-smoke, security-bot, security-scan

**Never paused, in any pause: `auto-merge`** — the merge path itself. `ci.yml`, `pipeline.yml` and
`engine-build.yml` are `active` for the same reason: each is what makes a green PR a mergeable, tested,
published one. (`bench-disk` also reads `disabled_manually` but has no file in the tree — a stale
registration, not a workflow a pause can touch.)

## The acceptance-tick audit — closed-issue ticks stay honest (issue #2631, follow-up #2288)

`#2288` made NEW acceptance ticks provable; this tool owns the WHOLE corpus:
it re-measures every closed issue's ticked criteria against the LIVE conclusion
of the runs they cite, and resolves the recorded-stale ones append-only with
supersession notes — never by rewriting a tick or re-minting one without a
green run.

```bash
make audit-ticks        # re-measure all closed issues; exit 0 only at zero unsuperseded stale ticks
                        # and zero vehicle-red closing PRs (the vehicle leg, issue #5911)
make audit-ticks-notes  # render the supersession note bodies (the one renderer) into audit-out/notes
make audit-ticks-post   # post each note once per issue; marker-idempotent, never edits an issue body
```

- **The denominator excludes covered ticks.** A criterion is stale only when no
  cited run is `completed/success` AND no `<!-- SUPERSEDE-2288 -->` comment on
  the issue quotes it; the counting method is printed with every run and stored
  in the roster.
- **The vehicle leg reads only the lanes the verdict judges (issue #5913).** A
  closing PR's head is vehicle-red when a check posted by a workflow listed as
  `judged` in `data/verdict-roster.json` (`ci.yml`) concluded
  `failure`/`cancelled`/`timed_out`. A red from a lane the verdict does not judge
  (`scope.yml`, `holds.yml`, `engine-build-pr-trigger.yml`) is recorded in the
  roster as `vehicle_unjudged`, labelled with its workflow, and printed as a
  demoted line — it never reddens the sweep. A check row whose run cannot be
  attributed stays a finding: the leg narrows only on attribution it can read.
- **Supersession, not rewrite.** 172 stale criteria on 44 closed issues
  (measured 2026-11-13 over 1308 closed issues; 40 cited runs at 39 distinct
  heads, zero green runs of the cited workflows there) resolve as notes that
  record the measured conclusions and per-head green surveys; `post` skips any
  issue that already carries the marker, so re-runs are no-ops.
- **The vehicle leg remembers its heads (issue #5912).** The census reads each closing PR's
  check set at its head, and writes a per-head record to `audit-out/vehicle-cache.json`
  (schema `vehicle-cache/1`, atomic write). A later run answers from that record when the head
  and its closing PR are unchanged and the record is inside the TTL (`--cache-ttl-hours`,
  default 6 h); a moved head, an expired record, or a record whose read failed is measured
  again. The report prints `vehicle heads: N reused from cache, M read anew` with the cache's
  write time, so a stale-looking count is identifiable.

## The architecture bot — `docs/ARCHITECTURE.md` follows the code (issue #449)

The repository's other recurring readers (issue-bot, code-review, registry-sync, engine-bump)
each own one kind of drift; architecture had no bot and no document. `architecture-bot` runs
**its clock is off (issue #2701)** and it runs on `workflow_dispatch`, re-reads the real
tree and rewrites `docs/ARCHITECTURE.md` to match it. The refresh lands as **ONE linked issue +
ONE reviewable PR**; it never merges and never pushes to `main`.

```bash
make architecture-bot REPO=asimov-agent/llgenie          # brief -> doc -> issue + PR
make architecture-bot REPO=asimov-agent/llgenie DRY=1    # ... stopping at the preview
make architecture-bot-brief                              # real tree + git drift -> architecture-brief.md
make architecture-bot-doc                                # Hermes rewrites the doc (agent image)
make architecture-bot-publish REPO=asimov-agent/llgenie  # ONE issue + ONE PR, nothing without drift
```

- **The deterministic half decides.** `scripts/architecture_bot.py brief` derives the surface
  (tracked layout, `scripts/` modules with their docstring, public make targets, workflows and
  crons, `data/`, `skills/`, `containers/`, `tests/`) and the drift: the commit that last wrote
  the doc, the commits after it, and the paths that changed. No model call, and it writes only
  the brief. A doc with no history is a **full rebuild**.
- **The rename guard is applied to the WRITER, before anything is written** (issue #573). The
  CLI was renamed to `scripts/llgenie_serve.py` (#251) and the retired spelling may appear only in
  its deprecated shim, `agent-wiki/` and `openspec/changes/` — a doc that names it fails
  `make test-unit` and `make check-module-names` (the same rule, run as a CLI by `ci-unit`; its
  own test is the one file the CLI excludes, through `SELF_EXCLUDED`, issue #812). The rule lives
  once, in `scripts/module_name_guard.py`, imported by both
  `tests/test_rename_llgenie_serve.py` and `publish()`, which runs it on the regenerated doc and
  refuses **loudly** (no branch, no commit, no PR) instead of discovering it 25 minutes later as
  two red unit jobs (PR #572). The brief also tells the agent the rule, so the refresh should not
  trip it in the first place.
- **One agent leg, one writable file.** `make architecture-bot-doc` runs Hermes inside the
  pinned agent image with a prompt that may modify `docs/ARCHITECTURE.md` and nothing else — no
  branch, no commit, no push, no issue. Its transcript goes through the `scrubbed_run` seam and
  the workflow uploads `hermes-run.scrubbed.log`, never the raw capture.
- **A lost GitHub answer is not a failure.** `publish` retries `gh pr create` on a transient
  502/503/504 or timeout, and if the create's answer never arrives it adopts the open PR on the
  branch it pushed; only a real failure exits non-zero, naming the issue and branch it made so a
  human can finish it (issue #479).
- **Quiet unless the tree moved.** `publish` re-checks the working tree: an unchanged doc files
  nothing, a doc shorter than 200 characters is refused, and an already-open
  `agent/architecture-*` PR makes the run `action=pending` (no second issue on a repeat run).
- **What it files.** One issue (Issue / Fix / Benefit / Technical), one branch
  `agent/architecture-<UTC stamp>`, one commit carrying only the doc, authored
  `Asimov Agent <support@docondee.com>`, and one PR to `asimov-agent/llgenie:main` carrying
  `closes #<issue>` plus the `AGENTS:`/`BASE:` pair — the pair is stamped at composition by
  `bot_preflight.stamp_body`, measured before any GitHub write, so the body the gate judges is
  the body `render_pr` built (issue #2110).
- **The PR is opened with the owner PAT, the issue with the job token** (issue #497). A pull request
  created with `GITHUB_TOKEN` starts **no** workflows, so it would carry zero checks and could never be
  green — `gh pr checks` on such a PR answers "no checks reported". `publish` therefore reads `PR_TOKEN`
  (the workflow sets it from `secrets.BUMP_TOKEN`) for `gh pr create` only, while `gh issue create` keeps
  `github.token`, the only one of the two with Issues write (#412). Both travel in the child's
  environment, never on a command line. A PR authored by this repo's own bot is approvable by the
  auto-merge job's other identity (#529).
- **Who may run it.** The trigger guard runs first, before any secret: the repository owner, a
  collaborator with `admin`/`maintain`/`write`, or the repository's own bot when the run's head is a
  branch in this repository (a bot-opened PR is such a head, issue #510). A stranger cannot dispatch
  it.

## Holds need a remedy (issue #948)

`do-not-merge` means **a known defect with a tracked remedy** — never "this lane would rather not". The owner's
ruling: never place it unless the PR is totally wrong or conflicts with something concrete, and if you do, **file
the issue that makes the tag removable and say so where a reader can see it**. A PR a bot implemented cannot carry
it by default.

`mergeStateStatus` reads `BLOCKED` either way, so no existing check could tell a hold with a remedy from one
without. Two ways to read a hold:

```
make check-holds      # CI (holds.yml, daily + on labelled PRs): fails on any hold with no named remedy
make holds-report     # every held PR and the issue it names — exits 0, so a bad board can still be read
```

The remedy must be a **resolve-verb phrase next to an issue number** — `resolves #NNN`, `blocked by #NNN`,
`until #NNN` — in the PR body or any comment. A passing mention (`supersedes #786, see #892`) is **not** a
remedy: measured on this repo when the issue was filed, all three held PRs named issues and none named a remedy
for the *hold*, which is why an "any `#N`" rule would have passed every hold ever placed.

The lane that placed the hold removes it when its fix lands, and says so with the sha or run id that proves it.

## The main ruleset's required status checks are measured, not trusted (issue #1400)

The repository's only branch protection is the `main` ruleset. GitHub applies `required_status_checks` as a
merge block ONLY when the ruleset lists them; the ruleset carried none, so a red CI run could land on `main`
entirely authorised at the platform layer and nothing in the repo read the ruleset to alarm. The guard closes
that gap on the measurement side — the platform mutation itself (the scripted apply) is owner-admin-only, so
the guard is what makes the missing rule loud until the owner applies it:

```
make check-main-ruleset     # main-ruleset.yml (daily-except-Monday + dispatch): read the live ruleset, fail
                            # when required_status_checks is missing or a pinned context is not listed; the
                            # red run is routed by run-failure-reactor (a consumer exists, issue #1400)
make main-ruleset-report    # print the measured state + the pinned contexts, always exit 0
make main-ruleset-apply     # DRY: print the add-only required_status_checks PUT body (APPLY=1 with an ADMIN
                            # token performs it — ruleset writes are owner-admin-only, measured 404)
```

The required-context floor is pinned in `scripts/check_main_ruleset.py` from the check-runs a real merged PR
emits (additive: adding a context the pipeline grows into is not a finding; `linux / top-tier` is deliberately
NOT pinned because its check-run spelling is `ci:slow`-label-dependent). This monitor never mutates — `apply`
is a separate owner command.

### A proof must bind to the head it is cited for (issue #1293)

The strongest evidence a lane hands a reviewer is a build-and-verify run that went green at a named head. But a
run's `head_sha` is a claim about the tree at the moment it ran — a run that proved `abc1d3ac` is not automatic
evidence that the same cell is green at a later push, and `mergeStateStatus` reads `BLOCKED` for a superseded
proof's hold exactly as it reads `BLOCKED` for a gate that genuinely fails at the current head. The two collapse
into one unreadable red (the `#1250` shape). So a proof is bound, not trusted:

```
make bind-proof PR=<n> RUN=<run-id>   # exit 1 (superseded proof) unless the run's head_sha == the PR's current head
```

Run it BEFORE handing a run id to a reviewer as current-head evidence: it names the sha and fails loudly when the
run predates the PR head (`re-push or re-run`). The engine-build workflow records `head_sha` beside its SUCCESS
verdict (self-binding evidence), and `make check-holds` labels a held PR whose proof is superseded
`superseded-proof` (fix = re-push or re-run) instead of reading every red as the `#948` no-remedy shape.

### A reporting leg names the evidence a sha, or stays silent about ownership (issue #1292)

A finding in this fleet is measured at a sha and names its evidence. Ownership-blame is the one measurement a
harness cannot make from a diff — a changed file has no author-of-record in the commit graph — so "whose work
did that" is always a guess unless a specific sha is named. When two lanes touch the same files, report the
collision as an **order-of-operations** with the two side shas (the producer's advance, the consumer's stale
proof) — never as "another lane advanced it", "someone else's fault", or any blame sentence that says whose
work did an adverse thing without anchoring it to a sha. Name the evidence or stay silent: the #1250
"another lane advanced it" misattribution is exactly this guess, and a reporting leg that reintroduces it
reds `make check-report-hygiene` (`scripts/check_report_hygiene.py`, in the `ci-unit` job and classified in
`scripts/issue_bot_gates.py`).

`make report-hygiene-report` prints every reporting leg the guard reads and its verdict.

The **report-header guard** (issue #1615) is the sibling contract: a reporting leg that emits a status
line must carry the FULL six-field header `BOT <name> · working on #<id> · branch <ref> · since
<hh:mmZ> · blocked on <x|none> · next <y>`, or stay silent - a report without an id, a branch or a run
id is not a report. `make check-report-header` (`scripts/check_report_header.py`) reds `ci-unit` when a
leg emits a `·`-separated `BOT` status line or a concrete `working on #<id>` fragment missing any of the
six fields; a bare `BOT` config variable, an em-dash prose story, a docstring quote, and a full
placeholder template that only teaches the rule never red. `make report-header-report` prints every
reporting leg the guard reads and its verdict.


## The run-failure reactor (issue #286)

A bot that reacts to a **failed CI run** — any run, not just a PR check — and routes it to a remedy.
It is MANUAL-ONLY (owner directive 2026-11-08, #2293): a red PR is no longer an automatic issue
factory, so the reactor starts only on `workflow_dispatch` with a `run_id` input — a person (or the
all-pipelines sweep) hands it ONE run and it routes that run. It no longer runs on
`workflow_run: [completed]`, and a re-added auto trigger fails `make check-workflows` (#2293). The
route decision lives in `scripts/run_failure_reactor.py` (stdlib only, no LLM), never in a job `if:`
that can silently skip (issue #107):

```bash
make run-failure-reactor REPO=asimov-agent/llgenie RUN_ID=<run>   # route a failed run
make run-failure-reactor REPO=asimov-agent/llgenie RUN_ID=<run> DRY=1   # preview, dispatch/file nothing
```

- **Route A** — the failed run reports a PR this bot can **push**: the reactor claims the PR
  (`scripts/bot_claims.py`, issues #279/#285) and dispatches the **existing** `fix-bot` for it,
  reusing `scripts/fix_bot_sweep.py`'s eligibility rules. Pushable means this repository **or the
  owner's fork** (`andyholst/llgenie`, where every agent PR lives): a fork `pull_request` run's REST
  `pull_requests` array is empty (measured, #277/#170), so the PR is resolved from the run's
  `head_branch` + `head_repository.owner.login` with `scripts/resolve_run_pr.py` — the resolver
  auto-merge uses (issue #555). A **fifth-party** fork is still never dispatched: no token this
  repository holds can push it. The dispatch carries the repository-scoped `github.token` (the job's
  own `GH_TOKEN`, `actions: write` — issue #412/#2091) because fix-bot's guard now admits the
  repository bot on a `workflow_dispatch` of this repository (issue #1571); it is taken from the
  environment by NAME (`GH_TOKEN`), never argv (issue #555). A missing credential is a loud failure,
  never a red no-op rumor.
- **A REFUSED dispatch is reported on the PR, and does not red the job (issue #2086).** A dispatch
  credential without the endpoint's scope is refused `HTTP 403 … Resource not accessible by personal
  access token` (measured run `42442836444`, head `e51f2fd0`): the whole repair leg is dead and only
  red PRs ever reach it, so nothing else names it. `scripts/run_failure_reactor.py` parses the status
  and the scope the credential lacks (`workflow` on a classic PAT, `Actions: write` on a fine-grained
  one), **posts `repair unavailable: HTTP 403 — missing scope: …` on the PR** together with the
  claim's release (`bot-done`), and stays green with an `::warning::` annotation — the reactor's own
  reds must keep meaning "the reactor broke", while the board reads *no repair* instead of nothing.
  An unparseable refusal is surfaced the same way, with `HTTP ?`, never swallowed.
- **Route B** — no pushable PR (a red `main` push, a red scheduled bot run, a red publish job):
  the reactor files **exactly ONE** issue whose title names the workflow + failing job, whose body
  carries the failing job, its step, a tail of `gh run view --log-failed`, and the owning lane
  (`**owned by lane:**` + `**failure class:**`), deduped by the class-level marker
  `<!-- run-fixer: WORKFLOW/STEP -->` (the failing STEP, not the run sha — so N runs of one broken
  gate collapse into one issue, issue #2076) searched `in:body`. It is labelled with the OWNING
  LANE's label (`classify_workflow`, issue #2076): a pipeline/gate/bot failure carries
  `agent:ci-pipelines-maintainer` (not the product implementer), a product-workflow failure keeps
  `agent:implement`, and an unclassified workflow is filed with NO implementation label and the
  class named in the body — never defaulted to the implementer. An OPEN issue already carrying the
  marker files nothing.
- **Route B files only work that is still work (issue #565).** "No pushable PR" covers two very
  different states and only one of them is a work item. A `pull_request`-event run is filed only
  while an **open** PR exists for its head — a draft, or a PR whose repair attempts are spent. A
  merged/closed PR (its branch deleted) is history: nothing is left to repair. A `push` run is filed
  only when no **later run of the same workflow on the same branch concluded `success`**, because a
  later green run on that branch proves the failure was transient or already fixed. The verdict is
  printed — `[run-fixer] run <id> is SUPERSEDED: <reason> - filing nothing` — never a silent skip,
  and an unreadable answer (a failed `gh` read) is UNKNOWN, never a supersede. Measured on
  2026-10-23: **6 of 6** open `agent:implement` issues the reactor had filed were this second state,
  and with the issue-bot's `MAX_PER_DAY = 3` they were two days of agent runs spent re-deriving
  failures that were green before their issues existed. The sha-scoped marker stays: a same-job
  failure on a *different* head can be a different defect (`macos / unit` failed on the engine-image
  digest, the README dispatch table and a cron collision within six hours).

`.github/workflows/run-failure-reactor.yml` routes the ONE run a dispatch hands it
(`inputs.run_id`). It **never** repairs, commits, pushes or merges in the file-issue path — it files;
the issue-bot owns implementation, the fix-bot owns PR repair. A run it cannot diagnose is reported
loudly, never silently dropped.

Its former `workflows:` roster is gone with the `workflow_run` trigger (owner directive 2026-11-08,
#2293), so those workflows' reds are no longer auto-routed: each is recorded in
`tests/fixtures/workflow-run-exemptions.json` with a dated reason (the reactor is manual-only now).
The roster rule still applies to the rosters that remain — `make check-workflows` fails `ci-unit` when
a `workflow_run` name is no workflow's `name:` (a rename stops matching silently — measured on
`rebase-bot.yml` after #463, whose failures then routed nowhere for a week), when a workflow's
completion is routed nowhere and no dated exemption records it, when the list names the workflow
itself, or when an entry in `tests/fixtures/workflow-run-exemptions.json` has no `reason` or names no
workflow (a stale exemption).

### A scheduled sweep must not queue behind itself (issue #917)

A `schedule:` workflow fires again on its slot whether or not the previous run finished. Two different
failures follow, and the second one is the one that bit here:

1. with `cancel-in-progress: false` a new run **waits** for the old one, so a slow sweep becomes a queue of
   identical sweeps — measured on `auto-merge`: **nine sweeps stacked in 36 minutes**;
2. and the flag does **not** protect a *pending* run at all. GitHub keeps one running plus one pending per
   group, and a newly queued run replaces the pending one whatever the flag says — the flag only protects the
   run already executing. With a per-branch group the scheduled sweeps (which carry no `head_branch`) all
   collapsed into one empty-name group and cancelled each other's pending slot: **16 of the last 25 runs were
   cancelled with no job rows**, so nothing drained and churn looked like backlog.

So `auto-merge` uses **one repo-wide group with `cancel-in-progress: true`** — only one sweep decides at a
time, absolutely. That is safe here specifically: a sweep holds no state between runs (it re-reads every PR),
each merge is one atomic `gh pr merge` call so a cancellation lands before or after a merge and never inside
one, and a PR whose sweep is preempted is picked up by the next sweep, including the scheduled recheck.

`make sweep-concurrency-report` lists every other scheduled workflow whose runs stack, split into *"stack with
no stated decision"* and *"stack on purpose"*:

- **reads fresh state, then acts** → `cancel-in-progress: true` under a group that cannot preempt a different
  unit of work;
- **mutates shared state** (a registry sync, an image build, a branch force-push) → serialising is right: keep
  `false` **and state it in the file** as `# concurrency: stacking is intended — <reason>`, so the next reader
  knows it was decided rather than copied. `tests/test_ci_concurrency.py` refuses an unexplained
  `cancel-in-progress: true`; the marker is the escape, and it is reviewed in the same diff as the setting.

### The board backfill: `make monitor-triage-sweep` re-reads the reactor's own filings (issue #3049)

The reactor files an issue for a red it saw once, and the board then carries filings whose red a later
completed `main` run already replaced (issue #3048's single-incident rule makes such a red history, not
an incident). `make monitor-triage-sweep` (DRY by default, `APPLY=1` to act) re-reads every OPEN filing —
the reactor filing marker alone (the label is recorded, not required — #3044 is a marker-bearing
filing with no labels) — through `ci_monitor.classify_main_runs` with the
age window off, so a sweep verdict and a monitor snapshot can never disagree: `superseded-by <run>` closes
the filing (claim comment first, then a comment naming the superseder, then `gh issue close`, then the
`bot-done` stamp), `live newest-red=<run>` records the current red on the issue, `no-newer-run` is left
open with nothing sent, and a live `bot-claim` held by another bot skips the filing. One `SWEEP` line per
filing plus the `SWEEP-TALLY` line. The leg never touches a pipeline (AGENTS: queue-pumping is forbidden)
— its `gh` verbs are `issue list/view/comment/close` and `run list` reads only.

## Dispatching a bot by hand (issue #276)
Every workflow a human can start by hand states **what work the run will do** — in its name, in its
dispatch form, and in the header block at the top of the file (`Trigger surface` / `Flow` / `Never`).
A bot you cannot dispatch without reading its YAML is a bot only its author can operate.
`make check-dispatch-forms` enforces it (in the `ci-unit` job): every dispatchable workflow must
- have a `name:` that states the work, not the file name — `issue-bot — implements ONE issue per run
  as a reviewable PR (never merges)`, so the Actions list reads as a list of jobs;
- give every `workflow_dispatch` input a `description:` (written as the instruction a user needs) and
  a `default:` or `required: true` — a bare `workflow_dispatch:` is allowed only with an explicit
  `# dispatch: no inputs — <reason>` line, so "it takes no input" is a decision, not an oversight;
- carry the header block, where `Flow` names the make target behind each stage and `Never` states the
  invariants (never merges, never pushes to `main`, never edits code).
The table below is generated from the workflows by `make dispatch-forms-report` and verified against
them by `make check-dispatch-forms`, so the documentation you read before dispatching cannot drift
from the pipeline that will run.

<!-- dispatch-forms:begin -->
| workflow | what the run does | dispatch inputs |
|---|---|---|
| `acceptance-writeback-reeval.yml` | refresh one stale acceptance check-run after a write-back (#3337) | `issue_number` (required, default `3321`) — The edited issue's number; its body must carry a (proven: comment=…/head=<sha>) or (proven: review=…/head=<sha>) write-back marker<br>`head_sha` (optional) — Optional: the exact cited head to re-evaluate (defaults to the marker's head)<br>`pr_number` (optional) — Optional: the open PR at that head (defaults to the PR the probe finds) |
| `all-pipelines.yml` | weekly sweep of every dispatchable pipeline (awaits each run, reports every disabled one) | none — the sweep has nothing to parameterise: it sweeps every dispatchable workflow in the |
| `architecture-bot.yml` | rewrites docs/ARCHITECTURE.md from the tree and opens a linked issue + PR (never merges) | `dry` (optional, default `false`) — Preview the issue and PR bodies this run would file, filing nothing<br>`doc` (optional, default `docs/ARCHITECTURE.md`) — Repository-relative markdown document to refresh |
| `arms.yml` | fails when an open, mergeable, default-based PR is finished but carries no auto-merge (rule 16, #873) | none — it audits the whole board; a hand run just re-checks what the daily sweep checks. |
| `ci-frozen-reaper.yml` | cancel + re-run a run stuck in_progress past its threshold, every 2 hours | none — the reaper takes no target: it sweeps every in_progress run. The threshold is a |
| `ci-hf-live.yml` | the merge-to-main real-Hub test pipeline (HF live tests + the committed-link liveness gate), never a PR check | none — the pipeline runs exactly the @pytest.mark.network ownership set, gated first |
| `ci-verdict.yml` | holds a finished CI run to its published scope decision, and says "no verdict" out loud | `run_id` (required) — the finished run id to re-judge (a `CI` run that has published a scope decision)<br>`head_sha` (optional) — the commit the verdict is about; empty = the judged run's head sha |
| `code-review-bot.yml` | reviews the tree and the pipelines and files one issue per finding (never edits code) | `dry` (optional, default `false`) — Preview the issues it would file (owner only) |
| `engine-build-pr-trigger.yml` | a pin-bump PR starts the producer and waits on it (issue #1633) | `base_ref` (required) — the git ref (branch or sha) the head's repin diff is measured against (the PR's base)<br>`branch` (required) — the head ref (branch or sha) whose params or image inputs may repin engines — the ref the producer dispatch targets |
| `engine-build.yml` | builds and verifies EVERY engine at its committed pin, in parallel (never merges) | `engine` (optional) — Engine id to sweep (e.g. llama.cpp); empty = every engine in the committed params<br>`arch` (optional) — One backend to sweep (cpu|cuda|rocm|vulkan); empty = every variant of each engine<br>`push` (optional, default `false`) — Publish the built images to GHCR (true) or build and verify only (false)<br>`force` (optional, default `false`) — Rebuild from scratch, ignoring the layer cache (true) or reuse a cached/available image (false)<br>`moving_tags` (optional, default `true`) — Move the :<arch>/:latest tags to what this run publishes (true = main-scope behaviour). A PR-repin trigger dispatches false: the run publishes the unique pinned tag ONLY and the aliases stay wherever main left them (issue #178).<br>`producer_run` (optional) — Run id of the workflow instance that fired this dispatch (issue #2578); registry-liveness passes its own github.run_id. A human/PR-lane dispatch leaves it empty and the provenance step records the actor instead. |
| `engine-bump-rebase.yml` | rebases every open engine-bump PR onto the latest main | `dry` (optional, default `false`) — print the PRs it would rebase and push nothing (no branch is touched) |
| `engine-bump.yml` | bumps pinned engines to their newest upstream release and opens the PR | `engine` (optional) — Only bump this engine (id); empty = all |
| `fix-bot.yml` | repairs a failing PR branch until its checks pass (never merges) | `pr_number` (optional) — PR number whose branch should be repaired<br>`branch` (optional) — PR head branch (used when pr_number is empty)<br>`check` (optional, default `make ci-unit`) — the deterministic check to drive the loop<br>`rounds` (optional, default `5`) — repair attempts (default 5)<br>`report_file` (optional) — path to the failed run's captured log (repair context; empty = run the check locally) |
| `fleet-architecture-review.yml` | weekly Hermes review of the documented bot fleet (files one issue, never edits code) | `dry` (optional, default `false`) — Preview the issue body this run would file, filing nothing |
| `fleet-sync-runner.yml` | fast-forward a clean checkout and sync llgenie profiles | none — the tick reads its state from the checkout and the fleet clone; there is |
| `holds.yml` | fails when a do-not-merge label names no resolving issue | none — it reads every held PR and fails on any hold with no named remedy, so a hand run just |
| `issue-bot.yml` | implements ONE issue per run as a reviewable PR (never merges) | `issue_number` (optional) — Issue to implement (owner only). Leave BLANK and the bot picks the oldest agent:implement issue itself - one issue per run, exactly like the schedule |
| `issue-dedupe.yml` | retires a duplicate of an issue, FOUR times a day, never a claimed one | none — the bot decides by itself which ONE pair to compare (scripts/issue_dedup.py). |
| `issue-refiner.yml` | reviews ONE not-yet-implemented issue, never opens a PR | none — the bot decides by itself which ONE issue to review (scripts/issue_refiner.py); |
| `main-ruleset.yml` | fails when the main ruleset has no required status checks (the missing merge-block gate) | none — it measures the ruleset and fails on the gap; a hand run re-checks the board. |
| `publish-agent-image.yml` | builds + pushes the Hermes agent image when its hash is not on GHCR yet | `force` (optional, default `false`) — Rebuild + push even if the hash tag is already on GHCR |
| `queued-alarm.yml` | reports CI jobs queued far too long, once per affected run | `minutes` (optional, default `30`) — report jobs queued longer than this many minutes |
| `rebase-bot.yml` | keeps every open PR current with main, every eligible PR per run (never merges) | `max_prs` (optional, default `10`) — Most PRs this run may rebase (the sweep's daily cap still applies on top)<br>`pr` (optional) — Aim this run at ONE open PR (#2446): only that PR is evaluated; leave empty for the board-wide sweep |
| `registry-sync-review.yml` | a GREEN registry-sync PR is reviewed into ONE agent:implement issue | `dry` (optional, default `false`) — Preview the brief and the issue body this run would file, filing nothing |
| `registry-sync.yml` | syncs the vendored registry and regenerates the derived tables, then opens the PR | none — the sync has no modes: it always fetches the upstream registry, regenerates |
| `review-verdict.yml` | record a submitted review as the bot-verdict marker at the head it judged | `pr_number` (required) — the PR whose review verdict to (re)record at its current head<br>`head_sha` (required) — the 40-hex head sha this PR must currently be at — a stale name is a finding, not a pass |
| `run-failure-reactor.yml` | routes a failed run to a fix or a deduped issue (never merges) | `run_id` (required) — the completed CI run id to route to a fix or a deduped issue (from `gh run list` / the Actions page)<br>`context` (optional, default `manual`) — what triggered this dispatch (a red PR, a red main push, a scan red) — recorded, not used by the route |
| `scope.yml` | selects the CI stages a diff needs, and runs the docs gates a docs-only PR still needs | none — dispatch re-classifies the current tree against `main`; the selected set is a |
| `search-smoke.yml` | one real Firecrawl request proves the masked web reach | none — the smoke takes no target: it always proves the same leg with one request. |
| `security-bot.yml` | turns ONE auto-fixable vulnerability issue into a green PR (never merges) | `dry` (optional, default `false`) — Preview the issue it would take and the edit it would make, pushing nothing |
| `security-images.yml` | build and publish the scanner images, only the tags GHCR is missing | `scanner` (optional, default `all`) — Which scanner image to publish: all, or one of trivy / grype / semgrep / syft<br>`force` (optional, default `false`) — Rebuild and push even when the content-hash tag is already on GHCR |
| `security-scan.yml` | the daily vulnerability pipeline (Trivy + Syft + Grype + Semgrep), never a PR or push check | `tools` (optional, default `all`) — Which scanners to run: all, or one of syft / trivy / grype / semgrep<br>`enforce` (optional, default `full`) — Failure policy for THIS dispatch: full = the daily policy, report = never gate |
| `semgrep-rules-refresh.yml` | re-resolves the semgrep rules pack from upstream p/default and opens the re-pin PR (never merges) | none — the refresh has no modes: it always re-resolves p/default through the pinned scanner image and opens the re-pin PR only when the pack changed. |
| `stale-branch-cleanup.yml` | delete non-main branches with no live vehicle, older than 3 days (daily cron) | `APPLY` (optional, default `false`) — delete the selected stale branches (default false = report-only, never mutates) |
<!-- dispatch-forms:end -->

## The weekly umbrella sweep (issue #1102)
`.github/workflows/all-pipelines.yml` is the one pipeline that exercises every pipeline. It runs on a weekly
`schedule` (Saturday 04:27 UTC — its own odd minute, never a busy slot, issue #275) and on `workflow_dispatch`
(a hand run re-audits the board exactly like the weekly one). It dispatches every **dispatchable** workflow in
the tree **except itself**, awaits each dispatched run's own verdict (a `gh workflow run` exit 0 is never a
verdict), and prints a table plus a `N ok · M failed · K disabled` summary.

- A workflow whose live state is not `active` is rendered `DISABLED (owner re-enable required)`, excluded from
  ok/failed, and named in the printed excluded list — so a green summary can never hide dead pipelines.
- **The one exception is the security admission gate** (`security-scan.yml`, issue #1285). A `disabled_manually`
  or never-ran (no run within the daily cadence) daily scan is NOT a benign `DISABLED` row: it renders
  `ADMISSION GATE DOWN`/`ADMISSION GATE STALE`, is named in a dedicated alarm line, and FAILS the sweep — a
  down daily scan means main has no answer to "is a package old today", and a green summary that hides it is
  exactly the silent gap #1285 exists to close.
- A `cancel-in-progress: false` concurrency group means the sweep never cancels a lane's in-flight matrix.
- **Failure isolation:** one red pipeline does not abort the sweep; the full table is printed and the job fails
  at the end iff any non-disabled dispatched run failed **or the admission gate is down**.
- The report states the sha it swept, so a green is a fact about a tree, not a date.
- The sweep dispatches each target at the ref it is running from (`github.ref_name`) rather than a
  hardcoded `main` (issue #1571): the umbrella verifies the pipelines of the tree it is sweeping, so a
  PR-head sweep exercises the PR-branch workflows (whose trigger guard carries the bot dispatch
  carve-out) and a weekly-on-main sweep exercises main — see "Who may start a bot" below.
- `make all-pipelines-sweep REPO=owner/repo [REF=main]` drives it (the workflow's one make target;
  `scripts/all_pipelines.py`).

**`make targets-coverage`** is the sibling audit: it lists every `Makefile` target (from `make -qp`) with the
callers found — a workflow step, a script reference, or none — marking `_`-prefixed targets **internal**, so
"which targets does nothing run" becomes a measurement rather than a guess (`scripts/targets_coverage.py`).

### The tick's dispatch producer: the outbox is written before the state (issue #1125)

The orchestrator tick dispatched work that had **already merged** — `#919` as "rebase it, head
e21e7b22" 2.5 h after it merged, `#1049`/`#1050` and `#885` after theirs — and every receiving lane
spent a turn proving the dispatch stale. A stale dispatch reads exactly like a fresh one, which is
what made it expensive.

The mechanism was an order of operations, not a stale queue: the producer advanced its **durable
state** (what it had already said) *before* the side effect that consumes its output (the delivered
message). When the delivery failed — `queue_full` is measured on that job — the delta existed
nowhere, so the next pass diffed against the already-advanced state, found nothing, and re-sent a
task list from memory.

`scripts/orchestrator_tick.py` is the producer, and it encodes the four properties that make a lost
delivery recoverable. It mirrors the shape the rebase lane proved in its own delta reporter
(`tally-delta.py`), with the ordering corrected:

1. the delta is appended to an **append-only outbox** (`~/.llgenie/tick/outbox.log`, one JSON record
   per fact) and `fsync`ed **before** the state advances, so a lost delivery is retried from the file;
2. every emitted line carries the **measurement time of the fact it reports** —
   `REBASE-NEEDED   #919 @e21e7b22  mergeStateStatus=DIRTY  [measured 21:14:07Z]` — persisted in the
   record, so a re-emitted line is visibly old instead of looking fresh;
3. at **emit time** the subject's live state is asked (`gh pr view <n> --json state,mergedAt`,
   `gh issue view <n> --json state`); a subject whose PR merged or whose issue closed is dropped and
   recorded as suppressed, and no later pass emits it;
4. the delta key is the **fact set** (`REBASE-NEEDED #919 @e21e7b22 mergeStateStatus=DIRTY`), never
   the run time — a second pass over unchanged state emits nothing and leaves the outbox
   byte-identical.

The facts are the two things the tick dispatches: an open PR that is `DIRTY`/`CONFLICTING` (dispatch
the rebase bot) and an open `agent:implement` issue with no live claim, read through
`scripts/bot_claims.py` (dispatch an implementer).

```bash
make orchestrator-tick           # measure -> outbox (durable) -> state -> emit -> acknowledge
make orchestrator-tick NO_ACK=1  # print and acknowledge nothing: exactly a delivery that was lost
make orchestrator-tick-pending   # print what the outbox still holds undelivered, acknowledge nothing
make orchestrator-tick-report    # facts / records / acknowledged / suppressed / pending, no dispatch line
```

A delivery that fails to print does not acknowledge, and the next pass re-emits the same bytes — so
`queue_full` is a retry rather than a loss, and `orchestrator-tick-pending` is how a reader recovers
what the message would have said. A failed `gh` read exits 2 and leaves the outbox and the state
untouched: a read that failed must never look like "no change". `STATE=` / `OUTBOX=` point the
producer at another pair of files (the tests do), and `NOW=` pins the clock.

**STDOUT IS THE PAYLOAD.** The three recipes are prefixed with `@` so `make` does not echo its own
command line onto the stream the receiver reads — measured before the fix, a 53-fact pass produced 54
stdout lines, the first being the command. The producer's counts go to **stderr**, which is not the
payload. `diff <(make orchestrator-tick-pending …) <(jq -r .line ~/.llgenie/tick/outbox.log)` is therefore
an exact identity, and is how a lost delivery is checked after the fact.

## Verification, loop & CI (containerized — same everywhere)

Every verification stage runs **inside the test container** so behaviour is
byte-identical on your local host (docker; on macOS through Colima) and on GitHub
Actions CI. Stages are driven **only through `make`** — the container is never
started directly.

```bash
make loop              # == make loop-harness: run ALL stages in order, GREEN gate
make test-image        # the test image (python+pytest+deps + hf + docker CLI; no inference server): pulls the
                       # published ghcr.io/asimov-agent/llgenie/test:<hash of its Dockerfile + lockfiles>,
                       # builds it here only when that hash is not published yet (an edited Dockerfile/lockfile)
make openspec-image    # the OpenSpec CLI image, the same way (hash of openspec/Dockerfile)
make ci-image-refs     # print both GHCR refs for the current files
make ci-<job>          # one CI pipeline job (ci-lint, ci-unit,
                       # ci-agents-read, ci-openspec, ci-cpu-health, ci-top-tier, ci-install): what CI runs
make ci-scope         # classify a diff into the CI classes/jobs it selects (scripts/ci_scope.py, the
                       # `scope` workflow's step; issue #824): BASE=<ref> to diff against instead of the
                       # PR base
                       # ci-install chains, in this order: test-env -> ci-install-run (make install)
                       # -> ci-install-dry (the installed launcher, bare --dry) -> ci-install-dry-args
                       # (the INSTALLED launcher's argument surface over the mocked arch x vram x ram
                       # grid, issue #236) -> ci-install-uninstall
make lint              # linefeed/editorconfig lint (fail-closed)
make test              # the loop's fast stage: the hermetic files in ONE named group the roster records
                       # (`groups.fast` in tests/fixtures/unit-suite.json, issue #403), run through
                       # scripts/unit_tests.py — the recipe names no test file; then the install
                       # assertions run on the host where ~/bin/llgenie + ~/models live
make test-unit         # hermetic unit tests — the suite is DISCOVERED by scripts/unit_tests.py (every
                       # tests/test_*.py minus the dated exclusions in tests/fixtures/unit-suite.json),
                       # never a hand-written list in the recipe (issue #393)
make openspec-tasks-check  # every ACTIVE OpenSpec change has no unchecked `- [ ]` task box — the
                       # completion half of the openspec gate (the loop's last stage, and ci-openspec)
make test-agents-read  # AGENTS.md threat-pattern guard + its tests, in a make-built Python 3.12
                       # venv (~/.cache/llgenie/agents-read-venv: hermes-agent==0.20.0 + pytest;
                       # needs python3.12)
make test-install      # install tests (run in-container; host-artifact asserts — no skips via test-install-ci)
make test-install-ci   # REAL install tests, NO SKIPS: make install + model + assert in ONE container
make test-uninstalled  # after make uninstall: no launcher/shim/llgenie-engine-* left, no engine container
make test-install-host # verify the REAL host install: ~/bin/llgenie + symlinks + ~/models (runs on host)
make engine-launchers  # pull this host's published engine images (default llama.cpp + Prism; ENGINES=all|id,id;
                       # BUILD=1 builds unpublished ones) and write ~/bin/llgenie-engine-<id> + the
                       # llama-server / prism-server shims
make test-install-trend # after make install: ~/bin/llgenie with NO model in a pty -> recommended list from
                       # data/models.json -> pick 1/1 -> REAL GGUF download -> the engine container answers
                       # "hi" (issue #105)
make test-published-engine ENGINE=<id> ARCH=<arch>  # issue #102: pull ENGINE's :ARCH image AS PUBLISHED
                       # (no build, digest == the :ARCH tag), then the binary reports its version and the
                       # container serves the tiny model and answers "hi" on /v1/chat/completions.
                       # The binary-flag check runs in the TEST IMAGE like every other test stage
                       # (issue #621): the runner's own python3 has no pytest
make ci-engines BACKEND=metal  # the engine stage (issue #120): cpu|cuda|rocm|vulkan -> container engines, metal -> every native engine
make test-native-engines       # Apple Silicon: make install path for EACH native-Metal engine, tiny model on Metal + "hi"
make test-native-engine        # Apple Silicon: REAL TensorFold install / update / reuse through the llgenie pick
make test-native-engine-serve  # + llgenie --select 1 --engine tensorfold downloads Qwen3.8-27B, serves on Metal (context 65536), "hi"
make test-native-engine-light  # lightest TensorFold model (Qwen3.5-9B MLX 4-bit) via the start script: Metal "hi", or the budget refusal on a 7 GB runner
make test-interactive-tensorfold                          # plain interactive llgenie: pick Qwen3.8-27B, then TensorFold -> installs, serves on Metal, "hi"
make test-interactive-tensorfold TEST_LAUNCHER=~/bin/llgenie  # the same through the launcher `make install` wrote
make test-interactive-tensorfold-ci                       # macOS CI runner variant: same picks (--dry, 48 GB emulated) + real install
# The native targets above are Metal-only: on Linux (any backend) they print that the host
# has no native engine and exit 0; Linux engines are tested in their images (make test-engine).
make test-health       # Linux: 0.5B answers "hi" through the llama.cpp image. macOS: refuses --arch cpu, no image
make test-health-host  # after make install: the same through ~/bin/llama-server (on the host, no container)
make test-board-ownership-host  # HOST-ONLY proof of the tick board-ownership invariant (issue #2353 AC3): runs the REAL hermes kanban CLI (create/reassign/read-back) against a throwaway HERMES_KANBAN_DB — no CI job reaches it (a runner has no live board and no hermes in the hermetic image), so it is recorded host-only-wiring.json + unit-suite.json and run on the tick host
make test-top-tier     # REAL acceptance (no mocks): live HF trending + fit gate + real download
make test-top-tier-serve  # Linux: lightweight model through the llama.cpp image, "hi". macOS: no engine image
make test-top-tier-ci        # REAL top-tier acceptance inside the test container (CI/CPU; hf + gguf are bundled)
make test-top-tier-serve-ci  # Linux: serve the lightweight model through the llama.cpp image. macOS: no engine image
make test-top-tier-cli-ci # REAL CLI dry-run in the CI container: llgenie --download-top-tier --dry --count 2
make test-variant-image      # CUDA toolkit + python variant-build image, built locally (the matrix job is retired)
make download-test-model  # fetch Qwen2.5-0.5B into ~/models/Qwen/8GB (via `hf` CLI)
make lint-fix          # append a missing trailing newline to tracked text files (containerized)
make check-registry-keys     # fail when the vendored registry dropped a key, model or measurement vs the committed copy
make check-strata-models     # fail when data/strata_models.json differs from the VENDORED pinned Strata
                             # source under data/vendor/strata/ — hermetic since #519: never git, never
                             # network (issue #519; `make check-strata-models-live` is the explicit
                             # upstream audit that fetches the pinned commit and compares the LIVE source)
                             # A FAMILIES entry with no Hub URL (e.g. the vendor-hosted `nvfp4`) is vendored as
                             # "hub": false with no repo — it is not downloadable here, and it no longer breaks the
                             # vendor step (a family with a URL keeps the committed shape byte for byte; issue #416)
                             # A map that breaks the family SHAPE — a family is Hub-hosted (repo + revision +
                             # subdir, no `hub` key) or explicitly not-Hub (`hub: false`, no repo), never both,
                             # never neither — is now reported by family and defect, not just as a diff
make queued-alarm      # report CI jobs stuck in `queued` too long (a runner that never picks them up, issue #254);
                       # COMMENT=1 delivers it to the run's pull request (else ONE deduped issue per stuck runner
                       # label, for runs no PR tracks) and a delivery that fails is exit 3, never silent; DRY=1 previews.
                       # It also prints and (with COMMENT=1) files a RUN-LEVEL ghost-queue squat report (issue #2656):
                       # orphan-queued runs (no OPEN PR, head branch deleted / 404) and runs stuck `in_progress`
                       # whose job records have all concluded (read as JOB EXPIRY, #1889 — never a live matrix),
                       # reported ONCE PER EPISODE and NEVER cancelled by this alarm.
                       # #2888 adds two NAMED, NEVER COUNTED buckets to that scan: rows retired in the
                       # zero-job ledger (#2600) are named RETIRED without the squat scan re-asking GitHub
                       # jobs/branch/PR about them, and CONFIRMED-CONCLUDED GHOSTS (past GitHub's own 24h
                       # queued window, every instantiated job concluded, no OPEN PR, head branch gone —
                       # GitHub's own cancel refuses them) are named in their own bucket. Only LIVE squat
                       # reddens the lane and files an episode. DRY=1 runs the full scan, prints the full
                       # report, files nothing — the host-side proof replay.
                       # Issue #5037: the scan reads every non-terminal status GitHub emits (`queued`,
                       # `pending`, `in_progress`) - a dispatch that has not started reports `pending`,
                       # and a `queued`/`pending` row whose (workflow, branch) pair is held by an
                       # `in_progress` sibling is queue backlog (#1704), named in the counts line and
                       # never classified as a squat.
make check-zero-job-pending  # fail when a dispatched run has been pending/queued longer than MINUTES with ZERO
                       # jobs instantiated (a runner-starvated dispatch neither queued_run_alarm's job-row scan nor
                       # run-failure-reactor's conclusion gate names; issue #1410); FILE=1 files ONE deduped issue
                       # per stuck run (idempotent by run-id marker) — run every 2 hours at :11 by
                       # zero-job-pending.yml's own clock (issue #5052: its `workflow_run` pairing on
                       # ci-frozen-reaper never fires, because GitHub delivers no `workflow_run` event for
                       # a schedule-originated source run — measured: 54 runs, newest 2026-11-15T09:58Z),
                       # with ci-frozen-reaper's completion (:19/:27, allow-listed) kept as the secondary
                       # trigger so the run-level sweep still follows the frozen-run sweep. It
                       # originally rode queued-alarm (:07/:37), but queued-alarm is dispatch-only since
                       # #2701 and never completes for this follower, so the monitor never fired (#1442);
                       # it rode ci-requeue until issue #2702 retired that lane. It reads the
                       # three statuses GitHub uses for a run that has not produced work — `queued`,
                       # `pending`, `in_progress` — because a stranded dispatch is reported `pending`, not
                       # `queued` (issue #5036: 40 `pending` rows vs 2 `queued` at head 9ba8435c723f), and a
                       # `pending` zero-job run behind an `in_progress` sibling of the same workflow+branch
                       # is queue-behind (#1704), not stranded. SWEEP=1 adds the cross-branch dead-head sweep
                       # (issue #5055): every queued dispatch of --sweep-workflow (default `engine-build`)
                       # whose head sha is NOT the live head of the OPEN PR owning its branch is cancelled —
                       # the residue a superseded push leaves in the producer's FIFO group, which no trigger
                       # run can reach (PR #5056 expires only its own branch's dead heads). Measured 2026-12-03:
                       # 98 queued engine-build dispatches, 72 of them dead-head (22+19 on #5048's superseded
                       # heads, 18+12+1 on #5013's) against 26 live-head. A swept dispatch that did instantiate
                       # jobs is SKIPPED (the #1822/#1823 rule), a cancel that races a conclusion is `already`,
                       # and a cancel that truly fails is a DELIVERY FAILED exit 3 (#294). The verdict line
                       # carries the producer's queue depth BEFORE the sweep and the depth re-read AFTER it
                       # (`engine-build queue 98 queued -> 26 queued`) — a fresh read, not `before - cancelled`,
                       # so a phantom row GitHub never evicts still counts as queue depth (#2600). Consecutive
                       # clock passes are the trend issue #5057 reads (issue #5057)
make check-stalled-jobs  # name a run whose jobs DID instantiate but where one job hangs `in_progress` while its
                       # siblings concluded, past a per-job-name budget (1.25x median wall time of that job name,
                       # floor 15 min, 60-min fallback without history) — the shape queued-alarm (queued rows),
                       # the zero-job sweep (zero rows) and the frozen reaper (90-min updated_at) all miss
                       # (issue #2992: run 44863652918 idled 26 min on linux/unit and silenced the verdict +
                       # merge sweep). FILE=1 posts ONE deduped comment on the run head's PR; it NEVER cancels
                       # (cancel policy stays with the zero-job/frozen lanes). Run as the first step of
                       # zero-job-pending.yml, so it names stalls while they are still actionable.
# ---- Orphan-queued runs: the handling rule (issue #2656) ------------------------------------
# A run that sits non-terminal far past the `--minutes` threshold with NO open pull request AND a head
# branch GitHub answers 404 for (deleted) is an ORPHAN-queued run: the stale leftover of finished/past
# work squatting the queue. A run still `in_progress` whose job records have ALL concluded is JOB EXPIRY
# (#1889 wording): its verdict is expired, and it is never counted as a live matrix.
#   * Reporting — the queued-alarm reports the squat ONCE PER EPISODE (a deduped issue keyed on the sorted
#     run-id set), naming the run ids and the orphan/live/expired split; a newly-added run is a fresh episode.
#   * Cancellation is the OWNER'S word, always — this alarm never cancels nor deletes any run (the fleet
#     standing rule; see #817). To clear an orphan/expired run a human runs `gh run cancel <id>` (and, for
#     the confirmed-concluded phantoms that 404 even a cancel, marks them retired per issue #2600).
#   * A deleted phantom row is admin-only; the zero-job zombie retirement (issue #2600) is the pattern for
#     keeping a confirmed-concluded run out of every later scan without a delete arm.
#   * #2888: a squat GitHub itself confirms concluded is EVIDENCE, not news. Ledger-retired rows are
#     named RETIRED — the ledger, not GitHub, is the authority, and the squat scan pays no jobs/branch/PR
#     round-trip on them. Confirmed-concluded ghosts (past GitHub's own 24h queued window, every
#     instantiated job concluded, no OPEN PR tracking them, head branch gone — cancel refused with
#     "Cannot cancel a workflow run that is completed") are named GHOST. Neither bucket counts toward
#     the episode, files an issue, or reddens the lane; only LIVE squat (orphan-queued runs whose jobs
#     never instantiated, and job-expiry residue still inside 24h) does.
make stale-branch-cleanup  # report non-main remote branches >=3 days old (issues #1344, #3448);
                           #   a branch is delivered when a same-name PR merged/closed, its tip is
                           #   behind main, OR positive proof names its issue in a main commit that
                           #   changes a path the tip changed (delivery under a DIFFERENT PR vehicle);
                           #   an unproved ahead-of-main/no-PR branch is named unproved-residue with
                           #   a count, sha, age and an owner-disposition note — never auto-deleted;
                           #   REPORTING never deletes a branch with an open PR or one younger than 3d;
                           #   default report-only, APPLY=1 deletes, AGE_DAYS= overrides the threshold
make stale-ref-scan        # list origin branches whose tip is no longer reachable from origin/main
                           #   and which no OPEN PR heads (issue #4993) — reachability, not the PR
                           #   list, is the guard, so a scratch branch with no PR attached at all is
                           #   caught; dry by default, GC=1 deletes the offenders in a real clone
make ci-frozen-reaper      # cancel + re-run a run stuck `in_progress` past its threshold on an OPEN PR only
                           # (a run still advancing, younger than the 15m grace, or with no open PR is left
                           # alone; the evidence comment names the owner BEFORE any cancel): THRESHOLD=90m,
                           # DRY=1 previews; issue #1679
make ci-verdict            # hold a FINISHED run to the scope decision it published (scripts/ci_verdict.py,
                           # issue #1111): RUN_ID=<id> judges the run through `gh`, or JOBS=<file>
                           # [DECISION=<file>] replays one locally; CHECK_RUN_OUT=<path> writes the
                           # POST /check-runs body. Exit 0 = green, 1 = no verdict (a selected job that is
                           # skipped/cancelled/absent, or a run that published no decision at all),
                           # 2 = the verdict could not be reached. It NEVER scores a skip as a pass by
                           # itself: a skip is green only when the published `ci-scope-decision` artifact
                           # says that job was not selected, and a head a LATER run of the same workflow
                           # superseded is neutral, never success. It also reads the head's OTHER
                           # check-runs and NAMES any blocking one it did not judge (issue #2116) — a red
                           # `engine-build-pr-trigger` beside a green `CI` is `failure` with the check
                           # name and its run id in the body, never a plain success. It NEVER judges a
                           # mid-upload run: `require_settled` refuses (RuntimeError, exit code 2, no
                           # check-run posted) any jobs listing with a row that is not `status:
                           # completed` with a non-empty `conclusion` — a run is judged only from its
                           # settled rows, so a verdict can never be fabricated from a partially-uploaded
                           # snapshot (issues #2017, #2051)
make verdict-roster        # print every workflow that can post a check-run at a PR head, the set
                           # `ci-verdict` judges, the difference, and the roster findings (issue #2116);
                           # a SUBSET check (`judged <= posters`), never equality, so the workflow set
                           # can grow; `make check-workflows` fails on a poster with no dated decision

Retired (issue #2702): the ci-requeue lane — `.github/workflows/ci-requeue.yml`,
`scripts/ci_requeue.py` and `make ci-requeue-cancelled` — no longer exists. Re-running a CI run is a
human GitHub-UI action per the owner's CI-discipline policy (issue #2701); no repo mechanism may
start a pipeline outside GitHub events and the allow-listed lanes.

The verdict exists because "nothing ran" and "nothing needed to run" produced the same check-runs row
(issue #1111). `ci.yml`'s `guard` job publishes the classifier's decision as the `ci-scope-decision`
artifact on every run; `.github/workflows/ci-verdict.yml` reads it back once the run completes — for
ANY conclusion, because a cancelled run cancels its own jobs and no terminal job inside it could
survive — and posts a `ci-verdict` check-run on the head: `failure` for a run with no verdict,
`neutral` for a head a later run owns. Measured on run 41134761297 (`cancelled`): `guard success`,
`ci-images cancelled`, `scanner-images cancelled`, `linux skipped`, and no `linux / unit` row at all —
the summary every board line quotes read `success=3, failed=0`, while the same class of change at
`d92ee6a3` had failed that gate for real. The verdict writes `verdict=none — 0 failures is not a
verdict` for that head. Its own red is routed by `run-failure-reactor.yml`'s roster.

**A guard PR-body red must not hide the code fan-out (issue #2285).** `guard`'s body-text gates
(`check-pr-acceptance-form` / `check-pr-acceptance` / the sibling hygiene steps) fail the RUN — that
is unchanged — but GitHub's `needs:` default would auto-skip every dependent the instant the guard
exits non-zero, silently converting the ONLY code measurement a PR head gets
(`linux / unit` + `linux / openspec`) from "red" into "unmeasured" (measured runs 42515444174@PR#2274,
42510844644@PR#2279 ed08b376). `ci.yml`'s `linux` call therefore carries
`if: ${{ always() && needs['ci-images'].result != 'failure' }}`: a guard BODY-red no longer skips it —
the code fan-out runs and is measured at that head — while a genuine `ci-images` FAILURE still stops
it (a real image-build red does not start the fan-out for nothing), and its `top_tier_rows` input
falls back to `["none"]` when the failed guard propagates no output. `ci_scope.py` then counts a
selected row absent or non-success while its gate (the `linux` caller, else `guard`) is non-success
as `blocked` and names the gate, so the summary resolves to `RED: N FAILED (guard); M blocked by a
gate` instead of an anonymous `NO VERDICT ... 0 failures is not a verdict` beside the `guard FAILED`
line.

**A red the verdict did not judge is NAMED, never hidden (issue #2116).** `ci-verdict` judged exactly
one workflow (`CI`), matched VERBATIM against a workflow's `name:` (no wildcard, #349), while
`auto_merge.py` refuses the merge on ANY blocking check-run at the head (#1386). Three `pull_request`
workflows (`engine-build-pr-trigger`, `holds`, `ci-scope`) post check-runs the verdict never read, so
a head could read `ci-verdict: success` and `autoMergeRequest` armed while being unmergeable in fact —
measured on PR #1982 head `aeac049f`: `engine-build-pr-trigger` `failure` (run 42440650801, log
`[will] FAIL engine=surogate: wait bound (60 min) expired`) beside a green `ci-verdict`. Now:

- `scripts/ci_verdict.py` reads the head's check-runs, resolves each blocking one to its workflow through
  the Actions run in its `details_url` (the run's **`path`** is the identity — GitHub truncates a run's
  `name`), and when the judged run is green and a check-run it did not judge blocks the merge, the
  posted verdict is `failure` naming that check, its workflow and its run id. The blocking set is
  exactly `auto_merge.RED_CONCLUSIONS` (asserted equal by test, and `UNJUDGED_RED_CONCLUSIONS` is pinned
  to the same set — issue #2237), so the verdict can never call a head clean that the merger will
  refuse. A `cancelled`/`neutral` check-run from a workflow the verdict did not judge IS a blocker and
  is named (`auto_merge` refuses on both, #1250 Finding B); the only transient exemption is a workflow's
  OWN rows, excluded by file — the verdict's own `ci-verdict.yml` and auto-merge's `merge=cancelled`
  sweep at a `main` push (#2221).
- `scripts/verdict_roster.py` (rendered by `make verdict-roster`) lists every workflow that can post a
  check-run at a PR head, the judged set, and the difference, and holds the two as a **subset**
  (`judged <= posters`) so the workflow set can grow. `data/verdict-roster.json` carries one dated
  decision per poster (`judged: true`, or `judged: false` with reason/date/issue); a new `pull_request`
  workflow with no decision, a decision claiming `judged` that `ci-verdict.yml` does not list, an
  undated exemption or a decision naming a workflow that no longer posts all fail
  `make check-workflows`.


make run-failure-reactor  # route a failed CI run to a remedy (REPO=; RUN_ID=; DRY=1 previews): a PR this bot can push
                       # (this repo or the owner's fork) -> dispatch the fix-bot with github.token (GH_TOKEN, #2091); else file
                       # ONE lane-labelled deduped issue (issue #286, #2076, fork routing #555)
make openspec-validate NAME=<change>   # validate ONE OpenSpec change (fail-closed)
make openspec-validate-all             # validate the structure of EVERY active change — what ci-openspec runs (issue #156)
make openspec-new NAME=<change>        # create a change dir (the OpenSpec CLI, containerized)
make openspec-status                   # list the changes and their task state
make openspec-shell                    # interactive shell with the openspec CLI in a container
make engine-detect ENGINE=<id>         # is ENGINE installed? runs that skill's detect
make engine-smoke ENGINE=<id>          # HOST entry: install the engine via its skill, serve a tiny model, assert llm-local answers
make test-engine-host                   # parameterized host serve (issue #1322): ENGINE= ARCH= MODEL= — serve ONE engine's published image against a MODEL, assert llm-local + report measured t/s (host drives it one at a time; engine-build's last step runs it as a parallel matrix over the runner's supported cells)
make generate-build-engine-params      # alias of generate-engine-params
make run-engine-<engine>-<arch> MODEL=…  # run one engine x arch image (e.g. run-engine-vllm-cuda PORT=11434)
make fix-bot-sweep | fix-loop | fix-loop-image | fix-bot-report  # the PR fix-bot (issues #222, #238): sweep, loop, loop-in-the-agent-image, report
make agent-image | agent-image-pull | agent-image-ref | publish-agent-image | agent-image-profiles-check  # the Hermes agent image: pull, CI pull, ref, publish, and the post-publish proof that the published image carries every manifest profile (issue #2934)
make check-docs        # fail when a user-facing make target is not documented here, or a work record names no issue (issue #257)
make docs-report       # show every user-facing target: documented, missing, or a recorded exception
make check-pr-hygiene  # fail when a producer's commit message or PR body is empty, a placeholder, a subject with no body, or when AGENTS.md lost the mandate (issue #313)
make check-report-hygiene  # fail when a reporting leg blames ownership (another lane, someone else, this lane) without a @<sha> evidence anchor — evidence-or-silence (issue #1292)
make report-hygiene-report # show every reporting leg the ownership-guard reads, and its verdict
make check-report-header  # fail when a reporting leg emits a status header missing one of the six fields (issue #1615)
make report-header-report # show every reporting leg the header-guard reads, and its verdict
make pr-hygiene-report # show every producer the PR/commit-message guard reads, and its verdict
make check-pr-closing  # CI: fail when a claimed issue lacks an adjacent closes/fixes/resolves #N in the joined commit messages and, when the body is supplied, in the PR body, or when an agent/* body names an issue with no adjacent keyword (issues #1329, #1417)
make pr-closing-report # show the closing references a PR body carries, the squash closes, and whether the agent/* scope applies (issues #1329, #1417)
make check-pr-authors  # fail when a PR commit is authored by anyone but Andy Holst or Asimov Agent, when a Co-authored-by trailer names anyone else, or when a producer commits off the allowlist (issue #345)
make pr-authors-report # show every commit in the range with its author verdict, and the identity each producer assigns
make check-pr-closing  # fail when a claimed issue (`Issue: #N` or a subject ending `(#N)`) has no adjacent close in the joined commit messages, the squash body, and in the PR body (issues #1329, #1417)
make pr-closing-report # show the squash closes and the body closes for the same range (issues #1329, #1417)
make check-workflows   # fail when a YAML file's GitHub expression does not parse, a YAML file lacks a trailing newline, a workflow has no top-level name, a `workflow_run` trigger names no workflows (issue #330), or a `workflow_run` roster names a workflow that does not exist / leaves one unwatched (issue #349); also fails when the documented exemption count in `docs/SECURITY.md` differs from the `tests/fixtures/workflow-run-exemptions.json` roster or its count sentence is missing (issue #3168)
make check-module-names   # fail when a LIVE file spells the retired CLI module name instead of
                          # `scripts/llgenie_serve.py`; the one excluded file is the guard's own test, through the
                          # module-level `SELF_EXCLUDED` constant (issues #251, #573, #812)
make check-claim-reader   # fail when a LIVE file re-opens the run-liveness read (`gh run view … --json
                          # status,conclusion`, no repo) outside `scripts/bot_claims.py`; the one place a
                          # bot may ask "is the run that posted this claim still alive" (issue #799)
make issue-cleaner-scan   # which OPEN issue a merged PR already implemented: GitHub closes an issue at merge
                          # only when the body carries a closing keyword bound to it, so a PR that merged and
                          # left its issue open is a stale-open (issue #325). Prints each finding with its
                          # evidence and closes nothing; REPO= picks the repo
make issue-cleaner-apply  # the same decision, then: an evidence comment on the issue and a close as
                          # completed. An issue the PR's own `Not covered` section names is a tracked
                          # remainder and is left open. Only a PR merged into main counts. A title-only
                          # match shared by several merged PRs (a tracking vehicle), an idle-audit
                          # title, and a single title-only PR whose body carries no adjacent closing
                          # keyword (a possible slice, issue #1413) are reported and left open
                          # (issues #1413, #1414). REPO= picks the repo.
                          # `.github/workflows/stale-branch-cleanup.yml` runs this target daily at
                          # 03:39 UTC and on workflow_dispatch. Branch deletion in that workflow stays
                          # behind APPLY; this close does not.
make workflows-report  # show every YAML file the workflow gate reads, how many expressions it validated, and its verdict
make worktree-report   # measure the bench before a bot starts, and mutate NOTHING (issue #794): one row per
                       # `git worktree list --porcelain` entry with its path, branch (`detached` when it holds
                       # none), merged-into-main (a real `git merge-base --is-ancestor <head> <base>`), open-pr
                       # (a real `gh pr list`) and dirty (a real `git status --porcelain` in that directory),
                       # then a summary counting total, stale (merged, no open PR), off-main-no-pr and dirty.
                       # Exit 0 even when nothing is stale; exit 2 naming the step when a measurement fails,
                       # because an unreadable state is not a clean state. SLUG= and BASE= override the repo and
                       # the base. A host bot runs this INSTEAD of the prune: the prune deletes directories and
                       # cannot see uncommitted work, so a mid-flight tree whose tip is already an ancestor of
                       # `main` looks exactly like a finished one (it destroyed the #791 run's worktree).
make worktree-base     # resolve the base a worktree MUST be cut from — `refs/remotes/origin/main`, fetched
                       # first, NEVER the primary checkout's HEAD (issue #845): a kanban `worktree` task used to
                       # inherit the canonical checkout's CURRENT branch, so a lane parked on a PR branch spawned
                       # the next worktree from someone else's unmerged diff (measured twice 2026-10-28 — a
                       # worktree byte-identical to another PR's head, and work committed in the primary checkout
                       # itself). `make worktree-base` prints the sha; `make worktree-base ADD=1 PATH=<dir>
                       # BRANCH=<name>` passes that resolved base as the explicit start point of `git worktree
                       # add -b`, so the new branch is cut from `origin/main` regardless of what the primary is
                       # parked on. The ref is refreshed (`git fetch --no-tags origin main`) before the read, so a
                       # stale or absent ref cannot stand in for the live base.
make check-pr-base     # CI: render one of three verdicts on a PR's merge-base with the base ref (the #2016/#845
                       # contract, the shapes `scripts/check_pr_base.py` `_verdict()` returns):
                       #   OK (exit 0)   — cut from the base (merge-base == base), or the ancestor/push-to-main
                       #                  exemption (`base..rev` empty, #1867/#1906..#1909): nothing foreign leaks.
                       #   STALE (exit 0) — behind main but clean: merge-base IS a `main` ancestor older than the
                       #                  live tip, and every commit it carries is the branch's own (issue #2016,
                       #                  resolved by #2023). A merely-behind PR is GREEN, not red — a rebase clears
                       #                  it, it is not a #845 leak.
                       #   FAILED (exit 1) — a genuine foreign-branch leak: a branch cut from another PR leaks
                       #                  that PR's diff under its own closes (issue #845, the #794 case: a
                       #                  worktree inheriting the primary checkout's parked branch came out as a
                       #                  copy of #813), or a refused measure (a fetch failure / unresolvable base /
                       #                  no common ancestor, issue #1734/1527). The gate NAMES the foreign commit,
                       #                  so the leak is visible. A clean branch exactly one commit ahead of the
                       #                  base passes (the OK negative control).
                       # `git merge-base <PR_BASE> <rev>` equal to `PR_BASE` is a clean cut; an OLDER `main`
                       # ancestor with all-own carries is STALE (still exit 0); a carry reachable from another
                       # ref is FAILED (exit 1). PR_BASE= the ref a PR must be cut from (default
                       # refs/remotes/origin/main), PR_HEAD= the head rev (default HEAD). Reads only; the CI
                       # guard job refreshes origin/main before the read (issue #1527, #1734).
make worktree-prune    # remove the worktrees and local branches whose PR already merged, so the checkout stops
                       # accumulating debris (issue #431). Eligibility is the PR, never a name pattern or an
                       # ancestry guess: this repo squash-merges, so a merged branch's tip is NEVER an ancestor
                       # of main and `git branch --merged` calls landed work unmerged forever. A branch is
                       # pruned only when it is a MERGED PR's head AND that PR's merge commit is on the base
                       # (origin/main; BASE= overrides). Kept, with its reason printed: an OPEN/CLOSED PR, no
                       # PR at all, a merge commit off the base, a dirty worktree, and the main checkout;
                       # a registered worktree whose directory has vanished is a SKIP with its reason
                       # printed and nothing deleted, counted in a `skipped N vanished` summary. A
                       # worktree git reports as DETACHED carries no branch name, so it is matched by HEAD: one
                       # detached worktree parked on the pruned branch's own tip IS that branch's checkout and is
                       # removed before the branch, while a detached worktree on any other commit is left alone
                       # (issue #570 — the plan used to promise "prune 1 branches, 0 worktrees" for a branch that
                       # had one, and `git branch -D` then failed the whole sweep forever). When git still refuses
                       # the delete because a worktree holds the branch, the refusal is split two ways (issue #593):
                       # a worktree that is detached, branch-less and clean is debris and is removed before a
                       # single retry, while one with a branch checked out or uncommitted/unmerged work makes the
                       # branch a KEEP with that reason printed — never an `Error 2` that reds the whole sweep.
                       # DRY=1 prints the plan and mutates nothing; SLUG= picks the owner/name
                       # gh reads (default asimov-agent/llgenie — REPO is the checkout path, which gh rejects).
                       # A BOT RUN IS REFUSED (issue #794): `scripts/worktree_prune_guard.py` runs first and,
                       # when the run is unattended and CONFIRM=1 is absent, exits 3 naming the marker that
                       # said so, `make worktree-report`, and the re-run spelling. "Unattended" covers every
                       # lane a bot takes: `CI` (a GitHub step sets it), `BOT` (the Makefile's
                       # AGENT_BOT_MARKER, forwarded as `-e BOT=1` on every agent-image run — docker does not
                       # inherit the host env) and the dispatcher's `HERMES_KANBAN_TASK`,
                       # `HERMES_KANBAN_WORKSPACE`, `HERMES_KANBAN_BRANCH`, `HERMES_KANBAN_WORKSPACES_ROOT`
                       # (a lane spawned on the host). The owner's own run (no marker set) is unchanged, and
                       # CONFIRM=1 lets a bot proceed once a human has read the report.
make test-clean        # prune stopped orphaned test containers (always)
```

The `make loop` harness runs these stages in order (each in its own `--rm`
container), then **always** prunes orphaned containers:

```
image → download → lint → unit → install → health → top-tier → top-tier-serve → test → openspec → clean
```

- The **`health` stage** on Linux is a real end-to-end check: it downloads the
  lightweight `Qwen2.5-0.5B` model and asserts `/health` + a chat "hi" reply
  from the **llama.cpp engine image**, started from the test container through the host docker socket (the test image holds no inference server).
  On macOS the same `make test-health` does not start an image: `--arch cpu` is refused and the native Metal serve stays `make ci-engines BACKEND=metal`.
- **Python 3.11 on both OSes:** on Linux the test stages run in `llgenie/test` (`python:3.11-slim`); on macOS the SAME make targets run natively with the 3.11 gguf venv (`~/llama-gguf-tools/.venv`), never in a container. `make test-env` prepares it (Linux: pulls the test image; macOS: `make -C tools venv-dev-install`, then `brew install uv` when `uv` is not already on PATH). LiteRT, MLX and TensorFold install as `uv` tools; a missing `uv` fails `make install` loudly.
- **`RUNTIME`** is `docker`, on Linux and on macOS (Colima with `--runtime docker`).
  `make install` reports a docker that does not answer as such, not as an unpublished image.
  `RUNTIME=<path to a docker CLI>` overrides it.
- **A slow test is shown, not hidden:** `pytest.ini` sets `faulthandler_timeout = 300`, so a
  test running over 5 minutes prints every thread's stack into the log and keeps running.
- **CI is Linux-only (issue #870).** `ci.yml` has **no `macos` group**: the seven macOS rows
  (`lint`, `install`, `openspec`, `agents-read`, `cpu-health`, `unit`, `top-tier`) are gone from the
  pull-request matrix, not conditionally skipped, so no macOS runner is ever requested. The trigger
  is conservative on purpose — an absent row cannot starve.
  **Why, measured:** the hosted macOS pool on this account is not reliably issued. Probe run
  `40741670180` queued all three hosted macOS labels for 14 minutes each with `runner=NONE`, while
  the repository holds 10 successful macOS jobs in the same `GitHub Actions` runner group and 54
  macOS jobs were cancelled with **no runner ever assigned**. The recourse is not a label: it is not
  depending on a macOS row in the PR path. Measured cost of depending on it: #767, a one-file
  documentation PR, sat with 26 green jobs and **zero failures**, waiting two hours on one macOS row.
  **The trade, stated so it is not discovered later:** a macOS-path change now needs **hand review**.
  `pipeline.yml` is unchanged and still runs on a macOS runner when a caller passes that label, so
  the coverage can be restored by adding a caller back; until then nothing in CI exercises macOS, and
  the native-engine targets (`make ci-engines BACKEND=metal`) are verified on an Apple-Silicon host
  by hand.
- **`linux / top-tier` is not a pull-request gate (issue #859).** It downloads and serves a real
  model on every PR; what it proves is a property of `main` and of the weekly engine/registry data,
  not of a diff, and it was one of the long poles of every matrix (measured: #767's run
  `40694228407`, a one-file documentation PR, sat with 26 green jobs and zero failures waiting on
  one heavy row alone). It **does** run on every non-PR event — the `push` to `main`, so one run per
  merge still catches a model/engine regression — and on a pull request that carries the
  **`ci:slow`** label (add the label, then a new run of that PR — close/reopen, or a push —
  schedules it). It is the heaviest row when requested. Everything else is unchanged:
  `linux / unit` remains the PR gate for the whole suite (`ci-unit` included), and
  `linux / cpu-health` still serves the 0.5B model through the engine image on a PR. The macOS rows
  this issue also named (`macos / unit`, `macos / top-tier`) are gone by **deletion** (#870), not by
  a condition. The decision is `scripts/ci_slow_rows.py` behind `make ci-slow-rows`, published by
  `ci.yml`'s `guard` job and consumed as the ONE matrix axis of `pipeline.yml`'s `top-tier` job, so
  there is no job-level `if:` and no silent skip: a run that does not schedule the row has the
  `["none"]` placeholder, which runs no make target and whose first step prints
  `[slow-rows] … = NOT SCHEDULED` with the reason. `tests/test_ci_slow_rows.py` pins the decision and
  the wiring.
- **Required for merging into `main`** (branch protection): the Linux jobs that remain. A failure
  fails the run. That is `linux / *` and the four `linux-published / install-published-*` installs.
  They have no published-image stage of their own and no native-engine job: `linux / cpu-health` and
  `linux / top-tier` run a real model in a container, which is what a GPU-less runner can prove.
- **One CI run per change, not per push:** `ci.yml` triggers on `pull_request` against
  `main` and on `push` to `main` (a merge, which additionally builds and publishes the
  engine images) — never on a bare feature-branch push. So a branch is vetted by its PR's
  run, and the merge commit's run is the publish path. A fork PR is vetted by the upstream
  run and its checks report on the PR (issue #155).
- **A fork PR's publish is a loud skip, not a red job (issue #155):** `make push-engine` is a step of
  every `engine-image-*` job, and GitHub scopes a fork PR's token to the base repository's packages
  **read-only**, so the registry answers `denied: installation not allowed to Write organization
  package` on a branch whose build and test passed. `scripts/engine_image.py::push` turns exactly that
  refusal, and only inside a `pull_request` run, into a skip: a `::warning::` annotation plus
  `[engine-image] SKIP publish <ref>: pull_request token cannot write … (issue #155)`. The image is
  still built and post-build tested, and the run that lands the change on `main` publishes it. A push
  run's denial — or any other push failure — still fails loudly. The policy is in the script, not in a
  scenario-scoped workflow `if:`; locked by `tests/test_ci_publish_scope.py`.
- **Only collaborators, the `github-actions[bot]`, and the owner may trigger the
  workflows:** `ci.yml`, `registry-sync.yml`, `engine-bump.yml` and `engine-bump-rebase.yml` gate every run behind an actor guard that
  fails unless the triggering actor is the repo owner, the `github-actions[bot]`, or a
  collaborator (checked via the GitHub API collaborators endpoint). This is defense-in-depth
  on top of the fact that a push to a fork already runs the workflow in the fork (its own
  GHCR), never upstream — so a non-collaborator can never drive the upstream's GHCR publish
  jobs (`ci-images`, `engine-base`, `engine-matrix` in ci.yml; `sync` in registry-sync.yml; `plan`/`bump` in engine-bump.yml).
  Since issue #2526 this rule is MACHINE-CHECKED on all 36 files: `make check-workflows` requires each
  workflow's explicit top-level `permissions:` (never `write-all`), refuses `pull_request_target`
  outright, and demands on every outsider-reachable trigger (the automatic PR-creation chain and its
  `workflow_run` followers) either the trigger guard outside `run:` script text or a transitive guard
  through a roster of already-guarded workflows — manual starts (`workflow_dispatch`), pushes and
  crons are write-capable-only at the platform level. `make workflows-report` prints each file's start
  classes and guard state; `tests/test_workflow_actor_gates.py` locks the rules with zero exemptions.
- **CI images are pulled, never rebuilt per job (issue #117):** the first job, `ci-images`,
  tags `llgenie/test` and `llgenie/openspec` with a hash of the files they are built from
  (`scripts/ci_images.py`) and runs `make publish-ci-images`: a hash already on GHCR is one
  manifest lookup, a new one is built once for linux/amd64 + linux/arm64 (registry layer
  cache) and pushed to `ghcr.io/<owner>/llgenie/{test,openspec}:<hash>`. Every other job
  (Linux, macOS, `engine-image`, `test-published-*`, `install-published-*`) runs
  `make test-image-pull`, which fails instead of building when the tag is missing. The two
  openspec gates are the deliberate exception: `pipeline.yml`'s `linux / openspec` and
  `scope.yml`'s docs gate call `make openspec-image` (pull-or-build), because a fork PR's
  read-only token can never publish a NEW openspec hash and a hard pull would red the gate
  for a write GitHub will never grant (issue #1673).
- **The same CI pipeline on Linux and macOS:** `.github/workflows/ci.yml` calls ONE file,
  `pipeline.yml`, twice: `linux` (ubuntu-latest) and `macos` (macos-15-intel). Linux sets
  up Docker; macOS runs the same `make ci-<job>` targets in the Python 3.11 gguf venv
  and never starts Colima. No macOS job calls the Docker action. Engine images are the
  Linux published stage. OpenSpec on macOS installs the pinned CLI.
  The early `install` job runs `make ci-install` on both OSes. That target only prepares
  the environment, then runs `make install`, `$HOME/bin/llgenie --dry` and `make uninstall`
  as separate make targets. macOS runs them in the Python 3.11 venv and never starts a
  container. The `macos` job is `macos-15-intel` (`x86_64`): `make install` there installs
  no Metal engine and pulls no image, because LiteRT, MLX and TensorFold publish arm64
  wheels only — and because nothing was written, the `test-built-engine` and `uninstall`
  steps that follow are a no-op that exits 0 (nothing to version-test, nothing to remove).
  Apple Silicon still installs every native Metal engine. Linux runs
  `make install`, the dry run and `make uninstall` inside the test container, so the dry
  run sees the launcher `make install` just wrote.
  Native-Metal engines are not tested in CI (no Metal on the runners); run
  `make ci-engines BACKEND=metal` on an Apple-Silicon host. Every job is one `make ci-<job>` target (lint, unit,
  install, agents-read, openspec, cpu-health, top-tier), the same job on both
  OSes, same asserts, no combined jobs (issue #120). Docker is set up only on Linux
  (`.github/actions/docker`); macOS never runs it. `tests/test_ci_images.py` locks that both OSes call the one file.
- **Native Metal engines, on an Apple-Silicon host (issue #120):** `make ci-engines BACKEND=metal`
  (no CI job: GitHub's macOS runners have no Metal GPU):
  every servable engine with a Metal backend (`model_engine_pick.metal_engines()`: litert,
  llama.cpp, llama.cpp-prism, mlx, ollama, tensorfold) is installed natively by its skill —
  llama.cpp and the Prism fork are BUILT from source with `-DGGML_METAL=ON` — prints its
  version and serves a tiny model on Metal answering "hi".
- **One pipeline, per-OS engine set (issue #120):** the macOS pipeline is literally the
  same pipeline as Linux — the same `make ci-<job>` targets, in the same order, with the
  same asserts. The only divergence is the **engine matrix**: Linux builds/tests the
  container engine images it supports; macOS installs/tests the native-Metal engines it
  supports (issue #114 — Metal cannot run in a container). At the end each OS runs
  `make install` **for each engine it supports, in that engine's own environment** and
  proves it works (Linux in CI: the container engine answers "hi"; macOS on an
  Apple-Silicon host: the native engine serves on Metal and answers "hi"). No engine is built or tested on the wrong platform,
  and no supported engine is skipped.
- **Every make command runs its corresponding Python script (issue #120):** each top-level
  `make` target is a thin shell entrypoint that runs a Python script in `scripts/` (install,
  engine skills, launch/tune/health, CI). The same script runs on both OSes — inside the
  docker test image on Linux, inside the 3.11 venv (and natively for Metal) on macOS. There
  is no hidden `_install` internal command API.
- **bash 5 is the recipe shell on both OSes (issue #120):** the Makefile resolves `SHELL`
  to brew's bash on macOS (bash 5) and `/bin/bash` on Linux (also bash 5). `make bash-check`
  — a prerequisite of `install`, every `ci-*` target, `loop` and `chained` — installs bash
  via `brew install bash` on macOS when it is missing and fails closed if the recipe shell
  is not bash 5, so no stage ever runs under macOS's system bash 3.2. The Makefile exports
  that shell as `LLGENIE_BASH`, and `engine_runner` / `engine_smoke` run their `bash -c`
  under it — a bare `bash` on the macOS CI runner is `/bin/bash` 3.2, invoked as a login
  shell, which drops the 3.11 venv from PATH. The readiness fixture is
  `scripts/loopback_server.py`, not `python3 -m http.server`: on the macOS 15 runner
  that module calls `socket.getfqdn()` between bind and listen, and the lookup stalls
  ~35s, so a 30s probe reports the server dead while it is still alive. The check
  lives in `scripts/check_bash.py` (single source of truth).
- **No CI job or step is skipped:** each OS has its own pipeline file, and nothing carries a
  `runner.os` / matrix / event condition. OS- and matrix-specific work is decided in make:
  `make ci-free-disk` frees disk on a Linux runner and only reports on macOS, and
  `make test-engine-stage TEST=serve|detect` is the one post-build test step of every engine
  image (serve: `make test-engine-image` first, so the binary must answer its flags, then
  `make test-engine`; detect: `make test-engine-image` only). Every cell therefore has its
  binary executed and probed, whether it serves a model on the runner or not. The engine images are
  built once (Linux containers); the `engine-build.yml` producer (`make ci-engines BACKEND=<b>` ->
  `make test-install-published` per backend) installs the published images on a PUBLISHING run (macOS
  never runs an engine container, so it has no published-image stage).
  The install/serve legs run only when that run actually **pushed an image** (issues #844 / #1027):
  the engine-build producer runs `make test-install-published` per row only when `inputs.push == 'true'`
  and the row is not the `none` placeholder. A pull_request never publishes, so on a PR these rows are
  skipped **by the row, not by the job**: every check name still reports, and the row's first step says
  `install-published-none: SKIPPED - no image pushed in this run`. That is why a green
  `install-published-*` means "this run's image installs" rather than "the registry still works".
- **One engine stage, the only per-OS row (issue #120):** `make ci-engines BACKEND=<b>`
  (`scripts/ci_engines.py`). `BACKEND=cpu|cuda|rocm|vulkan` runs `make test-install-published`
  (container engines, CI `linux-published`); `BACKEND=metal` (Apple-Silicon host only, no CI job) runs
  `make test-native-engines` — `make install`'s path for EACH native-Metal engine (litert, mlx,
  ollama, tensorfold): skill install at the pin, start-script version, a tiny model served on
  Metal answering "hi" — plus `test-native-engine`, `test-interactive-tensorfold-ci` and
  `test-native-engine-light`. Every stage runs; any failure fails it.
- **Python 3.11 everywhere (issue #120):** the test image and the lockfile image are
  `python:3.11-slim`; the gguf venv is created with Python 3.11 (`scripts/check_python.py`,
  which `brew install`s python@3.11 on macOS when missing, and on Linux auto-provisions
  it via `uv python install 3.11` when `uv` is on PATH — or finds a uv-managed 3.11 even
  when it is not on PATH; a non-3.11 venv is recreated).
  `make test-install-ci` ends with `make test-uninstalled` (no installed file, no engine
  container left). make install picks this host's images by itself: on a Mac the cpu
  images (linux/amd64, run through Rosetta), and llgenie offers only trending models whose
  engine has an image for this host.
- **CI** (`.github/workflows/ci.yml`) triggers on a `pull_request` against `main` and on a
  `push` to `main`; it is the hub, and calls the reusable `pipeline.yml` once per OS
  (`linux`, `macos-15-intel`), which runs each stage as its own **parallel** job: `lint`,
  `unit`, `install`, `openspec`, `cpu-health`, ... Every job is a `make ci-<job>` command, so
  CI == your local loop.

### PR fix-bot & the agent (Hermes) image (issues #222, #238)

The Hermes agent image is what repairs a red PR in CI, so it gets its own publish path
instead of riding the test/openspec images:

```
make agent-image        # pull ghcr.io/<registry>/llgenie/agent:latest, else build it here
make agent-image-pull   # CI: pull that :latest tag as llgenie/agent:latest; fails when missing, never builds
make agent-image-ref    # print the GHCR :latest ref every agent pull uses
make publish-agent-image  # build + push the agent image (linux/amd64) when its hash is not there yet, and point :latest at that hash either way
make agent-image-profiles-check  # boot the just-published image as a standard agent leg (env guard,
                                 # scrubbed stream, forwarded keys, bot marker) and refuse it when a lane declared in
                                 # agents/manifest.json has no $HERMES_HOME/profiles/<lane>/config.yaml
                                 # inside it; the check runs INSIDE the image; prints OK/MISSING per lane (issue #2934)
```

`publish-agent-image.yml` is `workflow_dispatch`-only, re-checks that the actor is the
owner/a collaborator with write before any secret is read, and pushes with `secrets.GITHUB_TOKEN`
plus `packages: write` — the same credential, account and shape `.github/workflows/ci.yml`'s
`ci-images` job publishes `llgenie/test` and `llgenie/openspec` with (issue #413: the owner PAT it
used before carries no `write:packages`, so its own `agent-image-push-check` refused it with
`403 DENIED … does not match expected scopes`). It is `linux/amd64` only: building Hermes under arm64
emulation times out. The content hash stays the immutable tag. A re-run does not rebuild when that hash is already on GHCR, and it still points `:latest` at the hash. Pulls use `:latest`.

The fix-bot (`fix-bot.yml` is `workflow_dispatch`-only) repairs the branch, re-checks
and stops — it **never merges**; a human reviews the result. The bot is **MANUAL-ONLY**
(owner directive 2026-11-08, #2293): no `schedule`, no `workflow_run` — a person (or the
run-failure-reactor, itself a human dispatch) hands it a PR or branch, and a re-added
auto-trigger fails `make check-workflows` (#2293):

```
make fix-bot-sweep      # which red PR deserves the bot, then dispatch it (DRY=1 previews; needs gh)
make fix-bot-resolve    # a failed run -> its PR for the sweep; an EMPTY `number=` means nothing to repair
                        # (a PR that already merged), never a red run — the merge gate's auto-merge-resolve
                        # keeps failing loudly on the same answer (issue #629)
make fix-loop           # run the loop locally against the failing check (scripts/fix_loop.sh; needs an agent on PATH)
make fix-loop-image     # the same loop inside the agent image (AGENT_IMAGE= overrides the ref, LOG=path tees)
make fix-bot-report     # render the loop's failure report (REPORT=<path>) — the comment the workflow posts
```

### The reconcile guard: a PR-numbered red re-reads its own state first (issue #1749)

```
make lane-reconcile-guard PR=<n> [REPO=<owner/repo>]  # one verdict line from the live pulls/<n> read
```

`scripts/pr_reconcile_guard.py` is the state re-read a reconcile trigger carries: it prints exactly
one line — `#<n> merged, read-only …` / `#<n> closed, read-only …` / `#<n> open, actionable (head …,
mergeState=…, mergeable=…)` — and exits non-zero **with no verdict** when the read fails, so an
unevidenced reconcile stays blocked. Act on `open, actionable` only: a `merged, read-only` verdict
retires the claim naming the merge commit (the phantom reconciles of merged #1742 and closed #1644
are its AC evidence), and no lane rebases, amends, or re-cuts against either verdict.

The loop runs the failing check, hands the failure to Hermes and re-checks, up to
`FIX_ROUNDS` (default 3). The loop itself never commits or pushes; the workflow pushes
the repaired tree as ONE commit with the owner PAT (so CI re-runs) only when the loop
ends green.

### The lane's derived artifacts: one render order, one conflict rule (issue #6589)

Five files are rendered, never edited: `CHANGES.md`, `agent-wiki/index.md`, `agent-wiki/log.md`,
`data/wiki-graph.json` and `data/wiki-graph-baseline.json`. Measured 2026-12-09 on main `7d9942b17`:
PR #6587 rebased with **zero** conflicts yet shipped red, because its wiki note left the committed
graph and index stale — `make check-wiki-graph` exited 2 ("records 1286 nodes / 1489 edges, the tree
has 1287 nodes / 1489 edges") and `make check-wiki-index` exited 2 ("index-stale … index-unlisted").
The order is load-bearing and was discovered by measurement: `wiki-index-build` is what adds the
graph's last edge, so writing the graph BEFORE the index render leaves it stale again (the graph
wrote 1491 edges, the index added one, 1492, and the gate stayed red until the graph was re-written).

```
make lane-derived-render                             # this tree, in the ONE canonical order
make lane-derived-rebase BRANCH=<b> [BASE=<ref>]     # rebase a lane, resolving derived-only conflicts
make lane-derived-setup BRANCH=<b> ROOT=<dir> [BASE=<ref>] [REPO=<remote>]
```

`scripts/lane_derived.py` owns that knowledge in three verbs. `render` runs change index → wiki index
→ wiki graph → bot-target table, one verdict line per stage, **stopping at the first failure** so a
half-rendered tree is never committed. `rebase` resolves a conflict only when **every** conflicted
file is in the derived set (base side, then re-render); any other conflict is **named and exited
non-zero** — it is never resolved by invention. `setup` fetches the upstream main, cuts or attaches
the worktree at that tip and renders there, so a lane never begins stale; an unfetchable upstream is
loud rather than a lane cut off a stale tip.

### Documentation is part of the change (issue #257)

A change is not done until the docs the user reads describe it. Two rules, both
enforced in `ci-unit` by `make check-docs` (`scripts/check_docs.py`):

1. **Every user-facing make target is documented here, in the same change.** A target
   that `make help` prints (its recipe carries a `##`) must be named in this README —
   whole-token, so `docs-report` does not document `docs`, and a pattern target
   (`run-engine-%`) is documented by its stem. A target that deliberately stays out of
   the README is recorded in `tests/fixtures/docs-exceptions.json` with a reason, a
   date and the issue; `make check-docs` fails when that record goes STALE (the README
   documents it after all) so the file cannot rot.
2. **Every `agent-wiki/` work record references the issue or PR it implements** (`#<n>`).
   A work record that names no issue is unfalsifiable, and `make check-docs` fails it.

The same applies to a workflow, feature, stage or behaviour change: mirror it in the
README's matching section and update the `agent-wiki/` entry in the same commit, before
the PR is ready. `make check-docs` catches a target the README never learned about;
the reviewer reads the rest. `make docs-report` shows the whole picture (documented,
missing, recorded exceptions, and each work record's references).

3. **An `agents/<profile>/` behavioural change ships its note and fragment in the same
   PR — a first-class deliverable, not a CI rediscovery.** Any commit that edits
   `agents/<profile>/SOUL.md`, a lane skill under `agents/<profile>/skills/`, or
   `agents/manifest.json` owes its own `agent-wiki/<stem>.md` work record and a
   `docs/changes.d/<stem>.md` row in the **same** branch (`make check-docs` fails such a
   change without them, issue #1123). `check-docs` stays the strict backstop, but it is
   not the process: the profile-lane change-note discipline is owned by the
   **documentation-maintainer** lane, whose sweep keeps the practice current — a
   SOUL/skills PR that lands its note alongside the edit (measured: the recurrence class
   re-fell on `agents/<profile>/` in #1719, #1707 and #1697 before each lane internalised
   it) is the norm, and a missed one is filed as a tracked recurrence, never left to the
   next `check-docs` red. A profile SOUL/skills change is not ready-for-review until the
   note and its fragment are in the branch.

### Every PR and commit message states the issue, the fix and the benefit (issue #313)

A commit and a PR are read on their own — by a reviewer, by `git log`, by a `git bisect`. They must
therefore carry, in their own text, **what the issue was**, **how the change solves it** and **what
the benefit is**, plus a **technical** extension (the files, targets, tests and gates the change
touches, and any measured number that proves it). A subject-only commit or an empty PR body fails a
reviewer exactly as an empty one does, so neither is allowed.

- The **subject** is a typed Conventional Commit (`type(scope): summary`); it indexes the change, it
  does not explain it.
- The **body** carries the three labelled parts — `Issue:` (with `#N`), `Fix:`, `Benefit:` — then
  `Technical:`. A PR body ends with `closes #<issue id>`.
- Never `-m "update"` / `-m "fix"` / `-m ""`, and never a PR opened with no `--body`, `--body ""` or
  `--body "-"`.

`make check-pr-hygiene` (`scripts/check_pr_hygiene.py`, in the `ci-unit` job) is the gate: it reads
every producer the repository owns — the `.github/workflows/*.yml` steps, the `Makefile`, and
`scripts/**` (both shell invocations and the argv list the `_gh` helper builds) — and fails on a
commit that has no message, a placeholder message, a subject that is not a typed Conventional Commit
or no body; on a PR opened with no body or a placeholder body; and on an `AGENTS.md` that no longer
carries the mandate section. `make pr-hygiene-report` prints every producer it reads and the verdict,
so the guard's scope is visible rather than assumed.

The in-repo producers follow the same rule: `engine-bump.yml`, `issue-bot.yml` and `registry-sync.yml`
build their commit message (and PR body) as a subject plus the `Issue:`/`Fix:`/`Benefit:`/`Technical:`
body, so a bot's commit reads like a human's.

### Every issue body carries the goal, then the technical solution (issue #745)

An issue is the root of the pipeline — issue → branch → OpenSpec change → code → PR → `closes #n` —
so its body is read by someone who was not in the run that filed it. Every issue this repository
files carries six sections, in this order: `## Problem`, `## Why it matters`, `## How we fix it`,
`## Benefit`, `## Acceptance criteria` (each a `- [ ]` item), then `## Technical` last. `## Not
covered` is optional and sits between the acceptance criteria and `Technical`.

One renderer spells them: `scripts/issue_body.py::render`. Every producer that files an issue renders
through it — `security_issues`, `code_review`, `run_failure_reactor`, `engine_skill_gap`,
`registry_change_issue`, `architecture_bot`, `queued_run_alarm` — and each keeps its own dedupe marker
as the body's first line, so a re-run updates the issue instead of filing a duplicate. The
`issue-triage` and `issue-refiner` legs restate a human-written issue in the same six sections.

`make check-issue-bodies` (`scripts/check_issue_body.py`, in the `ci-unit` job and classified in
`scripts/issue_bot_gates.py`) is the gate: it fails on a producer that hand-builds a body, on a rendered body
missing a section / out of order / with `## Technical` anywhere but last, on `## Acceptance criteria`
with no `- [ ]` item, on an `AGENTS.md` that lost the section, and on an issue skill that no longer
states the shape. `make issue-bodies-report` prints every producer, whether it renders through the
seam, and the verdict.

### A PR's commits are authored by Andy Holst or Asimov Agent — no one else (issue #345)

A commit's author is the attribution every reader trusts — `git log`, `git blame` and `git bisect`
all answer "who wrote this" from it. Only two identities may author a PR's commits:

```
Andy Holst <andy.holst@protonmail.com>
Asimov Agent <support@docondee.com>
```

The **email is the identity**, and each allowlisted address carries an explicit alias list of the
display names it may be written under: `andy.holst@protonmail.com` ← `Andy Holst`, `Andy`,
`andyholst`; `support@docondee.com` ← `Asimov Agent`, `Mr. Asimov`. A display name is accepted only
under the address that names it, so the alias list is a NAME list and never an email list —
`Andy Holst <andy.holtd@protonmail.com>` and `Andy <someone@else.example>` both fail, while
`github-actions[bot]`, `llgenie fix-bot` and `Hermes Agent` were never aliases. A `Co-authored-by:`
trailer naming anyone else fails too.

`make check-pr-authors` (`scripts/check_pr_authors.py`, in the `ci-unit` job) is the gate. It reads
the commits a PR **adds** (`git rev-list --no-merges <base>..<head>`, default `origin/main..HEAD`):

- a **merge commit** is skipped — its author is the merge machinery, not the PR's — which is why the
  merge commit GitHub writes on `main` (authored `GitHub <noreply@github.com>`) never trips it;
- a commit already **reachable from the base branch** is someone else's landed work, so history on
  `main` is out of scope;
- every `Co-authored-by:` trailer in every commit is read, under its own finding key;
- the repository's own **producers** are read too — a workflow that stamps a literal off-allowlist
  identity fails, which is why `fix-bot.yml`, `issue-bot.yml`, `rebase-bot.yml`, `engine-bump.yml`,
  `engine-bump-rebase.yml` and `registry-sync.yml` commit as `Asimov Agent` (their push/PR still use
  `BUMP_TOKEN`, so the PR is opened by a real account and CI starts — issue #136);
- `AGENTS.md` must still carry the rule, so deleting it is a red gate rather than a silent edit.

`make pr-authors-report` prints every commit in the range with its verdict and the identity each
producer assigns. `PR_BASE` / `PR_HEAD` bound the range (`ci-unit` runs it with no range on a push to
`main`, where the static half still applies). A branch that is already off the allowlist is fixed with
`git config user.name "Andy Holst"` / `git config user.email andy.holst@protonmail.com`, then
`git rebase --reset-author` and a `--force-with-lease` push to its own PR branch.

### Which token makes which write (issue #412)

A bot step writes with the credential that can actually make the write:

| the step does | the token | why |
|---|---|---|
| comments on / labels an **issue** (refiner claim + verdict, issue-bot verdict, reactor, alarm) | `${{ github.token }}` | the job already declares `issues: write`; the owner PAT carries no Issues write, which is why `issue-refiner` was red on **every** run (`Resource not accessible by personal access token (addComment)`) |
| **dispatches** another workflow (fix-bot sweep, reactor) | `${{ github.token }}` | the job declares `actions: write`; the PAT is refused `403 … /dispatches` |
| **pushes** a branch / opens a PR | `secrets.BUMP_TOKEN` | a `github.token` push does not re-trigger CI (issue #136) |

`tests/test_bot_write_tokens.py` locks the split: since #3165 it derives its writer roster from
the tree — a step that runs an issue-writing `gh` command directly, or calls a make target whose
recipe (or script) issues one, is judged for `issues: write` at job or workflow level. It asserts the
step's `GH_TOKEN`, that no undeclared secret is introduced, and that every discovered writer has the
scope; a push is checked against the PAT wherever the job carries it (step env, job env, or the
`actions/checkout` token that `git push` actually uses). The old fixed six-step roster missed
rebase-bot's sweep recorder (`rebase-sweep-record`, #3163, run `46211597019`) entirely.

### Every workflow file is validated before it can merge (issue #330)

GitHub **refuses a whole workflow file** whose `${{ ... }}` expression it cannot parse, and the refusal
is silent: the run arrives `status=completed`, `conclusion=failure`, with **zero jobs**, a `name` equal
to the file path, and no log at all. `engine-bump-rebase.yml` shipped exactly that for four pushes on
`main`, because of one comment inside the `rebase` job's `run: |` block:

```yaml
        run: |
          # folded into one `${{ ... }}` so the mode this run took is readable in the log.
```

A `#` line inside a `run:` block scalar is **script text, not a YAML comment**, so GitHub evaluated the
expression in it, could not parse `...`, and refused the file. `yaml.safe_load` accepts it — PyYAML has
no notion of `${{ }}` — which is why nothing caught it.

`make check-workflows` (`scripts/check_workflows.py`, in the `ci-unit` job) is the gate, and it reads
**every YAML file in the repository**, not only the workflows:

1. every `${{ ... }}` in a file must parse (a real recursive-descent parser over GitHub's expression
   grammar, so the expressions this repo already uses are not false positives);
2. every YAML file must end with a newline (the repository's linefeed lint spec);
3. every `.github/workflows/*.yml` must declare a top-level `name:` — a missing name is what makes a run
   present itself as a file path, indistinguishable from a startup failure in `gh run list`;
4. an `on.workflow_run` trigger must carry a `workflows:` list. GitHub **requires** it and refuses the
   whole file without it (`Invalid workflow file: on.workflow_run does not reference any workflows`),
   just as silent: a 0-job run whose `name` is the file path and with no log. Measured on
   `run-failure-reactor.yml`, whose first two push runs were refused that way while this gate passed;
5. the roster must be TRUE (issue #349). GitHub matches `workflow_run.workflows` against a workflow's
   top-level `name:` **verbatim** and takes no wildcard, so the list is a hand-kept roster that rots
   silently: a workflow added later is never watched, and one whose `name:` is edited stops matching.
   So a listed name that is no workflow's `name:` is a violation, a workflow no roster names is a
   violation unless `tests/fixtures/workflow-run-exemptions.json` records **why** (a `reason` is
   required, and an entry naming no workflow is reported STALE), and a workflow may not name itself —
   that would re-fire on its own completion. Measured on `rebase-bot.yml`: renamed by #463
   (`…ONE PR per run…` -> `…every eligible PR per run…`), after which every rebase-bot failure routed
   nowhere while the roster still looked complete.

`make workflows-report` prints the file count, how many expressions were validated and the verdict, so
the gate's scope is visible rather than assumed. `tests/test_workflows_valid.py` (in `make test-unit`, so
it runs under `ci.yml`) pins each rule and adds the check only a YAML library can make — a strict parse
with **no duplicate keys**, which GitHub also refuses and PyYAML hides (last key wins).

### No-fallback rule

The repo has **one** code path per resource, running through the same container
on CI and locally. In particular the model download always uses the official
`hf`(huggingface_hub) CLI (bundled in the test image) — never a `requests`/
`urllib` fallback.

### Local GPU (Metal) verification is mandatory

CI exercises only the **CPU** path (bare runners, no GPU). Before reporting a
change that touches the launcher/health/serving as done, you must also run the
health check against the **host GPU (Metal)** via `~/bin/llgenie` with the
`Qwen/8GB` model and record the reply.

---

## Who may start a bot or publish (the trigger guard)

Every workflow a human can dispatch with `Run workflow` — the four bots, the engine bump + rebase, the
registry sync, the code review, the queued-run alarm and the agent-image publish — starts with the **same
`guard`** job: it refuses anyone who is not the repo owner, the repository's **own bot**, or a collaborator
with **write** access, and it checks **both** `github.actor` and `github.triggering_actor` (the actor who
started it, so a re-run by someone else is re-checked too). `github-actions[bot]` is an App login and never
a collaborator — the permission read answers `none` — so it is admitted **only** when the run's
`HEAD_REPO` (`github.event.pull_request.head.repo.full_name`) is this repository (a same-repo head can only
be produced by a token with write access), **or** when the run is a `workflow_dispatch` of this repository
(`github.event_name == workflow_dispatch`, issue #1571). The dispatch carve-out is how the weekly
all-pipelines sweep (which dispatches every active workflow as `github-actions[bot]` with the repo's
`actions: write` token) can verify its targets despite a `workflow_dispatch` carrying no head repo; the **ref is
not part of the boundary** because a `workflow_dispatch` can only target this repository's own refs (a
feature-branch or stranger-fork head cannot be dispatched into our workflows), and the bot can only be the
actor of one when this repository's own `actions: write` token starts it — the same-repo-head guarantee
reached via the event instead of the (empty) `HEAD_REPO`. The bot as the
actor of a **foreign** head (a bot comment on a stranger's fork PR) is still refused, as is a bot actor on a
non-dispatch event with no head repo (issue #510 — the architecture bot's own PR #495 was refused by this, run
`39650944430`). The refusal is the step's non-zero exit, and every job that touches a
secret, a branch or GHCR needs the guard, directly or transitively. GitHub itself already refuses
`workflow_dispatch` from a user without write access; the guard is the second line, and it is what covers
the paths that are not a dispatch (`issues: [labeled]`, a fork-side run). `ci.yml` carries the guard for the
publish jobs that run on `pull_request`/`push`. `tests/test_workflow_guards.py` holds all of it to one
shape: an any-collaborator `curl` check, an actor-only check, a guard nothing depends on, or a declared
guard output nobody reads (issue #295) all fail `make test-unit` — and it **runs** the real guard script
under bash against a real fake `gh`, so the bot allowance (same-repo head yes, foreign or missing head no,
dispatch yes) is executed rather than read off the YAML (issue #510). The guard is the same step — name, `env`
and script — byte-for-byte in every workflow that carries it, so a fix to the rule cannot miss a copy of it. The
accepted **permission set** is read from the guard's own `case` arm, not matched as substrings, so an arm
that also accepts `read`/`triage` (or a bare `*`) fails the suite and names the workflow (issue #306).

## Fleet memory: one Hindsight daemon per host, shared plugin profile (issue #2057)

Fleet memory is **not** per-profile isolated plumbing — it is one embedded daemon on the host that every
`llgenie-*` lane talks to, keyed off a *config* profile name (`hermes`), **not** `HERMES_HOME`. Two sessions
on one host therefore share one env file and one daemon. This section is the tree's record of that topology so
a new profile, a second host, or a post-restart recovery starts from a written shape instead of four
hand-edited files.

### The shape (measured 2026-11-08 on this host)

- **Mode:** `local_embedded` — Hindsight runs as a local process on the host, not a remote service. All 13
  `llgenie-*` profiles carry `"mode": "local_embedded"`.
- **One daemon per host**, on `127.0.0.1:9177`, launched as
  `uvx hindsight-api@1.2.0 --idle-timeout 0 --port 9177` (the launcher `uvx` execs the real
  `python …/bin/hindsight-api` child; the child is the PID that owns the socket). The daemon is detached:
  reparented to PID 1 and its own session leader, so restarting the Hermes gateway does **not** signal it.
- **Shared plugin profile name:** the plugin keys the daemon off the config `profile` field (`hermes`), which
  is why every lane shares `~/.hindsight/profiles/hermes.env` and one daemon, regardless of which
  `~/.hermes/profiles/llgenie-*` home a lane runs under.
- **Endpoint + model:** `llm_provider: "openai_compatible"`, `llm_model: "deepseek/deepseek-v4-flash-0731"`,
  `llm_base_url: "https://inference-api.nousresearch.com/v1"`. (Embeddings `BAAI/bge-small-en-v1.5` and the
  reranker `hindsight-ai/hs-rerank-1` run locally, so only extraction/reflection leaves the host.)
- **Key source:** the per-profile `.env` carries `HINDSIGHT_LLM_API_KEY=` (each of the 13 profile homes has
  exactly one such line); the daemon's shared `~/.hindsight/profiles/hermes.env` carries
  `HINDSIGHT_API_LLM_API_KEY`, `HINDSIGHT_API_LLM_BASE_URL`, `HINDSIGHT_API_LLM_MODEL`,
  `HINDSIGHT_API_LLM_PROVIDER`, `HINDSIGHT_API_PORT`, `HINDSIGHT_API_LOG_LEVEL`,
  `HINDSIGHT_EMBED_DAEMON_IDLE_TIMEOUT`. No key value is ever written to a log.
- **Permissions:** the per-profile `hindsight/config.json` and the per-profile `.env` are `0600`; the shared
  `~/.hindsight/profiles/hermes.env` is `0600`. All 13 profile configs measured `600`.
- **Bank layout:** `bank_id_template: "{profile}"` gives each lane its own primary bank (each `llgenie-*`
  lane writes to its own bank), plus `additional_banks: "llgenie-shared"` — every lane also writes to and
  recalls from the shared `llgenie-shared` bank. The legacy `hermes` bank is no longer read by any lane.

### Why the rule exists: the wiring is silently reversible

Measured in `~/.hindsight/profiles/hermes.log` on 2026-11-08 (+01:00), a second session rewrote the shared
config and flipped the daemon's endpoint mid-run — the same daemon whose job list is one host-wide resource:

```
02:11:27 Connection verified: openai/deepseek/deepseek-v4-flash-0731
02:14:29 Connection verified: openai/qwen3.8-27b-iq3_s
```

Between those two lines the per-profile `hindsight/config.json` was rewritten (mtime `02:13:51`) and the
shared `hermes.env` rewritten (mtime `02:14:53`), and the daemon restarted on a local llama.cpp endpoint.
A second session **must not reconfigure this**: the plugin's config-profile keying means its edit lands on
every lane's daemon, not just its own.

### What a healthy check looks like (and what is NOT evidence)

`/health` is **not** evidence that the endpoint is wired the way the docs say — it only proves the HTTP
server answers and its database is connected (`{"status":"healthy","database":"connected",…}`); it says
nothing about which model or base URL the daemon actually uses. The check that *is* evidence:

1. **PID** — `pgrep -af hindsight-api` names the launcher (`uvx`) and the real `hindsight-api` child; the
   child (the one listening on `127.0.0.1:9177`) is the PID to inspect.
2. **`/proc/<pid>/environ`** — `tr '\0' '\n' < /proc/<child-pid>/environ | grep '^HINDSIGHT_API_LLM_'`
   prints the model, base URL and provider the running process actually holds. This is the ground truth.
3. **Log line** — the newest `Connection verified: <provider>/<model>` line in
   `~/.hindsight/profiles/hermes.log` matches the process env above.

A green `/health` with a stale `HINDSIGHT_API_LLM_BASE_URL` in `/proc/<pid>/environ` is a wired-wrong daemon,
not a healthy one.

The pointer from the lane profiles reference (`agents/*/skills/*/references/agent-profiles.md`) is tracked
separately as **#2064**; this docs change is `docs/`-only by its own scope rule. The link the lanes reach
first is the cross-link from this file's own profiles section above — `docs/BOTS.md` is the reference four
lane skills preload (`llgenie-pipeline-maintenance`, `llgenie-docs-maintainer`, `github-issue-triage`,
`llgenie-bot-orchestration`).

## The wiki is a compiled corpus, and the Makefile maintains it (issue #6193)

`agent-wiki/SCHEMA.md` is the contract every page in `agent-wiki/` must satisfy: a record is a dated
note, an entity page lives under `entities/` and links at least two other pages, and a superseded
record is moved to `_archive/` with `status: superseded` — never deleted. `scripts/wiki_schema.py`
is the only reader of that contract, and the maintenance surface is four targets:

- `make wiki-schema-report` prints the census (pages by type, findings per rule, grandfathered debt)
  and exits 0;
- `make check-wiki-schema` fails RED on any finding not recorded in `data/wiki-schema-baseline.json`,
  so the 1,224 pages that predate the contract do not have to be rewritten at once and the debt can
  only shrink;
- `make wiki-schema-baseline` re-records the grandfathered set from the current census;
- `make wiki-maintain` runs the stages in order — schema, index coherence, link density, duplicate
  stems, archive, staleness — printing one verdict line each and failing closed when a gated stage
  is red.

The documentation-maintainer leg owns the lane: it runs `make wiki-maintain` and fixes what the
report names, rather than hand-editing the corpus.

## The instruction corpus has a ceiling, and the ceiling ratchets (issue #6205)

`AGENTS.md` is 110,346 bytes, the thirteen profile personas run 54–210 lines, and the biggest skill
file is 99,956 characters. `scripts/agents_budget.py` measures all three families against
20,000 bytes / 40 lines / 100,000 characters:

- `make agents-budget-report` prints the census and exits 0 whatever it finds;
- `make check-agents-budget` fails RED when a file crosses its ceiling for the first time, or grows
  past its row in `data/agents-budget-baseline.json`. Files that were already over budget when the
  gate landed are grandfathered there, so the corpus can only get smaller — the same ratchet shape as
  `make check-wiki-schema` (issue #6193).
- `make agents-budget-baseline` re-records the grandfathered debt after a lane shrinks a file, which
  is how the ratchet's floor moves down with the corpus (issue #6205).

The lanes that actually move the numbers are the `AGENTS.md` split (issue #6204) and the persona
rewrites (issues #6206–#6208); this gate is what proves they landed.

## How the bots stay out of each other's way

Four bots (`issue-bot`, `issue-refiner`, `fix-bot`, `rebase-bot`) write to the same issues and PR
branches, so each one announces what it is doing **on the subject itself** and reads the thread
before it picks anything:

    <!-- bot-claim: refiner 2026-10-14T22:10:03Z refine ttl=180m run=123456 -->
    <!-- bot-done:  refiner 2026-10-14T22:41:55Z refined run=123456 -->

- A bot claims the issue/PR first — one comment, **before** its first mutation, so a sibling can see
  it in time.
- **A recent comment that has not been concluded by a `done` comment means someone is on the
  subject**, so the run *skips it and takes the next one in the list* — it never stands down for the
  whole run. That is why the schedules are not the race protection.
- **The marker carries the terms the reader applies** (issue #292): `ttl=<minutes>m` is the writer's
  own window (the same number the human sentence names it with), and `run=<id>` is the run holding
  it — an opaque `[A-Za-z0-9_.-]+` token, so a decimal workflow run and a reviewer's kanban
  `run=t_8d737592` verdict claim (#3358) are both readable. A reader honours the announced
  `ttl` — its own default is only the fallback for a marker written before that field existed —
  so a 30-minute rebase no longer blocks a 4-hour repair.
- **A run that is over releases its claim immediately** (issue #291): the reader asks GitHub about
  `run=<id>` and, when that run is finished or cancelled, takes the subject and prints why. An
  unreadable run state is *unknown*, which never releases a claim.
- **A `done` marker can name the run it closes** (`run=t_8d737592`), which publishes that run's END
  state on the subject itself (issue #5030). That is the only way a **task-id** claim can be aged by
  a reader that has no kanban board — every CI lane — so `scripts/bot_claims.py::closed_runs` reads
  it and `_decide` releases on it before asking anything else. Nothing published and no board is
  still *unknown*, which still never releases; a claim written **after** the release is not released
  by it, because the run reopened the subject.
- A `done` marker releases it, and **it says which kind of done**: `refined`, `closed`, `merged`,
  `cancelled` and `repaired` release the subject, while **`pr-open` keeps occupying it** — implemented
  but not yet approved must not be implemented a second time.
- `make test-unit` runs the rule (`tests/test_bot_claims.py`, `tests/test_issue_refiner.py`,
  `tests/test_issue_implementer.py`, `tests/test_fix_bot_sweep.py`, `tests/test_rebase_bot_sweep.py`);
  `scripts/bot_claims.py` is shared **byte-identically** by all four bots, so whoever merges first
  makes the other three no-ops.

## A push to a PR expires the dispatches its own dead head queued (issue #5053)

`engine-build-pr-trigger.yml` is grouped per PR **and per head sha** (issue #1831) with
`cancel-in-progress: false`, on the same "never cancel a live run" rule as the sweep (#1102). That is
exactly why a push leaves residue: each push starts a NEW trigger run, and the producer dispatches the
PREVIOUS head queued have no owner. Measured 2026-12-03: 98 `engine-build` runs sat queued with
`jobs: null` across six head shas, four of them heads a later push on the same PR had already replaced
(`453f9edbc4`/`e8676e4f27` before `7a9f9399f8`, `c45b707ff7`/`8de22dc66d` before `1586f70017`), the
oldest 15 hours deep. The zero-job watchdog (#1410/#1704) deliberately never touches a run queued
behind a live holder, so those dispatches stayed queued until GitHub retired them.

Before joining the queue, the trigger now reads the engine-build workflow's own run list (paged, the
#5044/#5045 lesson), selects the rows that are still waiting - GitHub spells a run parked in a
concurrency group `pending`, and every one of the 91 measured backlog rows used that word, so the read
accepts `queued` OR `pending` - AND `workflow_dispatch`, belonging to its own branch, carrying a head
sha that is not the live head, and cancels each. Membership is branch + sha,
never queue position; the roster is printed as `[will] expired <n> dispatch(es) queued for superseded
head(s) of <branch>`, and `--dry` names them without cancelling. A cancel GitHub refuses because the
run already concluded is classified `already-concluded` — that is the end state, not a failure (#2600).
The workflow passes `HEAD=${{ github.event.pull_request.head.sha }}` to
`make engine-build-pr-trigger` (target `engine-build-pr-trigger`, `mk/engines.mk`) so the live head is
known. `tests/test_engine_build_trigger.py` covers the classifier, the cancellation set, the refusal
classification, dry-run naming, and that expiry precedes the fan-out.

## A trigger run awaits the wave its own head already queued instead of dispatching it again (issue #5060)

The same head can start the trigger twice: the group is keyed `engine-build-pr-trigger-<PR>-<head sha>`
(#1831) with `cancel-in-progress: false` (#1102), so a second run at the SAME head is queued rather than
refused — and it then dispatched the identical wave again. Measured 2026-12-03 on `origin/main`
(`b489fb76f`): 278 `engine-build` dispatch runs that day, 60 of them never concluded, 43 sitting on one
head (`965b4586e2`, PR #5048) and 17 on another (`bdf77f21cc`, PR #5013) — two trigger runs per open
head, each fanning out the full repin set.

Before the fan-out, the trigger now takes the roster it already read for expiry and keeps the rows of
its OWN head (`open_wave_runs`), then pairs each repinned cell with one of those queued dispatches
(`reuse_open_wave`), oldest first — the order the single global push FIFO (#917) will drain in. Cells
with a producer already queued are awaited, only the deficit is dispatched, and the plan prints
`[will] wave-reuse: <n> of <m> cells already have a producer queued at head <sha> of <branch>`.
Pairing is by head and count, never by run inputs: the runs API answers `inputs: null` for a dispatch
(measured run 47138769616, 2026-12-03), so a queued dispatch's cell is not readable, and every open
dispatch at a head came from a trigger run for that head's repin set. Both helpers are pure (issue
#1794) — they read no GitHub, so the rule is testable on a roster fixture. `tests/test_engine_build_trigger.py`
covers full reuse (no dispatch at all), the deficit case, and that a dead head's rows are never
treated as this head's wave.

The same deferral also lets a run start at a head the branch no longer has. `branch_head_sha` reads the
branch ref and compares it with the head the trigger's own event carried; when the ref has moved on, the
run prints `head <old12> of <branch> is superseded by <new12>` and dispatches nothing — a wave for a
head no merge can use is pure queue volume (measured 2026-12-03: 76 dispatches still open at
`18e9659179`, 35 at `522f424ebf`). An unreadable ref (404, rate limit, a detached ref) is NOT a
decision: the wave proceeds, because a missing build costs more than a duplicate one. The tests assert
both directions — superseded head dispatches nothing, unanswered ref dispatches the full wave.

## The dry-run retry bound (`--dry` in the PR-blocking `top-tier` job)

The `--dry` acceptance cases (`make test-top-tier-cli-ci`, run by `make ci-top-tier`
from the `top-tier` job in `.github/workflows/pipeline.yml`) talk to the **live** Hub,
so a slow read used to decide a PR's `macos / top-tier` and `linux / top-tier` result
(run 39381961586: the same tree failed `TimeoutError: The read operation timed out`,
then passed on an unchanged re-run). Those cases now shell out through
`tests/top_tier_dry_run.py::run_dry_run`, which retries the whole dry run **once**
(`TOP_TIER_DRY_RUN_ATTEMPTS = 2`, the run plus one retry) when it failed on the Hub's
transport — the CLI's `[ERROR] HF API still failing after N attempts` line,
`TimeoutError`, `URLError`, connection resets/errors, `SSLError`, resolution failures,
or a transient 429/502/503/504. Inside the process, `_hf_get` already retries a
read-phase timeout on `HF_GET_MAX_ATTEMPTS` (issue #549), so the job's conclusion rests
on a stated number of attempts instead of on one read at one minute.

A failure that is **not** the Hub's transport (a bad argument, a bug in the discovery
code) is returned on the first attempt — a regression is never retried into a green. A
Hub that stays unreachable spends the bound and still exits non-zero with the CLI's
named cause: the case fails loudly, it is never skipped and never softened. The seam is
locked by `tests/test_top_tier_dry_run_retry.py` (real child processes, no mocked
subprocess) inside `make test-unit` (issue #399).

**A slow child is a transport failure too (issue #676).** The `subprocess.run(timeout=…)`
used to sit outside that seam, so a dry run that outlived its deadline raised
`TimeoutExpired` straight out of `run_dry_run`: no retry, and the caller saw a traceback
instead of a cause — measured twice in PR #661's `macos / top-tier` job (`timed out after
780 seconds`, on changes that never touch the dry run; the same case takes 237 s on a
developer host). A timeout is now converted to exit 124 with `timed out after <n> seconds`
in stderr, retried within the same bound, and named at the bound instead of escaping. The
`top-tier` job's ceiling went 60 → 90 minutes so one full retry fits above the measured
38-minute macOS stage.

---

### Preflight

`make bot-preflight` fetches `origin/main`, fast-forwards a clean behind checkout and writes `preflight.txt` — the `origin/main` commit, `AGENTS.md`'s bytes, lines and heading digest, and the `AGENTS: <sha> <bytes>b <lines>l` line a bot PR body must carry (issue #792). A dirty or diverged checkout is refused with its paths; the target never rebases. `CHECK=1` re-derives the record and fails when the file on disk disagrees with the tree. Since #1782 it also surfaces the #1724 profile-propagation obligation: when the working diff touches `agents/<profile>/`, `BODY=<prospective body file>` refuses a body that is missing/mis-citing the touched profile's `SYNC: <p> make sync-agent-profile PROFILE=<p>` line, and without a body yet it warns loudly — the #1724 verdict, from the gate's own `check_pr_hygiene.pr_sync_line_findings`, so a profile-touching PR no longer opens green-preflight then red-CI (contract `scripts/check_pr_hygiene.py:499`). Since #1790 it also surfaces the #792/#845 `AGENTS:`/`BASE:` pair obligation on every bot PR: `BODY=<file>` refuses a body missing/mis-citing the `AGENTS: <sha> <bytes>b <lines>l` + `BASE: <sha> (== origin/main at open)` pair and without a body it warns loudly — the verdict from the gate's own `check_pr_hygiene.pr_agents_line_findings` (contract `scripts/check_pr_hygiene.py:518`), so #1788's zero-hygiene-lines opening can no longer pass preflight. Since #3465 it also surfaces the OpenSpec-presence verdict (issues #3465 and #1807): with `BODY=<prospective body file>` a product-code range that neither adds `openspec/changes/<name>/` nor names an ACTIVE change in a parseable `OPENSPEC: <name>` line is REFUSED before push (exit 1), naming the CI gate `make check-pr-openspec-change` and both remedies (add the change dir, or name an ACTIVE change); with no body it prints a loud WARN (exit 0); docs-only and human-only ranges stay silent. The verdict reuses `check_pr_hygiene.pr_openspec_change_findings` — CI's own #1807 entry point — rather than a second copy, so preflight and CI read one rule; the CI-side rows for `make check-pr-openspec-change` at `:415` and `:1160` are unchanged.

`make bot-stamp-body BODY=<file> [OUT=] [BASE=] [REFS=]` is the WRITE side of that contract and the ONE stamp authority (issue #2050): it inserts or replaces the `AGENTS:`/`BASE:` pair (flush-left, adjacent, idempotent — a stale or mangled pair is replaced, never duplicated) and measures the rulebook from the first ref of `BASE`/`REFS` that resolves, `origin/main` then the producer's own `main`. It never fetches and never syncs: a producer mid-run stands where it stands, and a checkout that cannot name such a ref exits non-zero naming #2050 instead of opening a body the gate will red. Every bot producer calls it at OPEN — `issue_implementer.open_pr` (the issue-bot), `engine-bump.yml`, `registry-sync.yml`, `security_bot`, `security_bumps`, and `architecture_bot.publish`, which stamps `render_pr`'s output at composition so no call site can forget the pair (issue #2110) — and `fix-bot` calls it again to re-stamp a repaired PR whose branch was synced onto the latest `main`. The finding that produced it: the pair used to be a step a leg had to *remember* (`make bot-preflight`), so on 2026-11-07 five open bot PRs (#1696, #1982, #2039, #2043, #2049) were red on `check-pr-agents-line` alone while every substantive job never ran, and one fix-bot pass edited the body yet commented "Pushed as one commit" on #2051 whose head never moved — so `fix-bot`'s outcome comment now reads the push step's own sha and says the head did not move when it did not.

`make bot-body-write PR=<n> NEW=<body file> [REPO=<o/r>]` is the guarded body-WRITE seam every bot leg routes a body REPLACEMENT through (issue #2131): it reads the LIVE body through `gh` first and refuses the write when the proposed copy would drop live content — any heading the proposal lacks, or any ticked `- [x]` line carrying `(proven: …)` it lacks. A refused write logs the skip, posts a PR comment naming each dropped item, and exits 0: the skip is the correct outcome, not a failure. An identical proposal writes nothing (the #2050 re-stamp's `cmp` dance, made a property of the seam), and only a proposal that preserves every such section reaches `gh pr edit`. The finding that produced it: `check-pr-acceptance` reads the live body by design (#1589), so the body is load-bearing state; measured twice on PR #2113 (heads `ae4bb883`, `84b68fd7`) a fix-bot repair push replaced the body with its own pre-fix copy, deleting the lane's `## Not covered` section and three proven ticks, and each deletion re-reddeled `ci-scope` (`[check-pr-acceptance] 2 violation(s)`, runs `42448318954`, `42449007827`) on a head the lane had already fixed — invisible in the commit diff, and the red it created re-dispatched the bot. `fix-bot.yml`'s re-stamp step now ends in `make bot-body-write`; no hand-rolled body replacement is left in the repair path (`tests/test_pr_body_write.py`). Issue #2852 extended the wiring to the whole replacement surface measured on `main`: `engine-bump.yml`, `registry-sync.yml` and `semgrep-rules-refresh.yml` keep a title-only `gh pr edit` on a still-open chore PR and hand the stamped body to `make bot-body-write` (a weekly re-bump that would drop a reviewer's section or proven tick is skipped and commented, which is the guard working, not failing), while `issue-bot.yml`/`issue-refiner.yml` are proven append-only (`gh issue comment`) and `rebase-bot.yml`/`engine-bump-rebase.yml`/`auto-merge.yml` carry no body write at all — `tests/test_bot_body_write_fleet.py` scans every workflow file so a new hand-rolled body replacement in any lane reddens `ci-unit`.

`make check-host-space` is the host-side headroom preflight the planner runs before dispatching any lane onto a `/tmp` worktree or container build: it reads both axes of the shared host tmpfs (`df -h` space and `df -i` inodes) and exits 1 when the tmpfs is below the documented threshold (<20% space free OR <50k inodes free), so a lane cannot start a doomed build on a full `/tmp` (issue #1583). Since #1624 it also probes inode *utilisation* — distinct from byte/space usage and from the `df -i` free-count refuse — via `os.statvfs` `f_files`/`f_favail` (`used = f_files - f_favail`) on a mount `/proc/mounts` confirms is a tmpfs: at `>= --inodes-use-max`% (default `DEFAULT_INODES_USE_MAX_PCT = 85`) it prints a `[host-space] WARNING` naming the mount, the measured % and the threshold, then stops at an OWNER DECISION POINT — it never deletes, prunes or remediates. A missing or non-tmpfs `/tmp` INFO-skips the probe; a statvfs failure on a tmpfs-identified mount raises `HostSpaceError` like an unreadable `df`. When the WARNING fires, attribute inode consumers on the shared tmpfs (`find /tmp -xdev -printf '%h/%f\n'` or `df -i /tmp`), decide on cleanup and escalate to the owner — the check's remediation is the owner's action, never an automated one. It is a host check alongside (and conceptually above) `ci-free-disk`, which frees CI-runner disk for engine images and is unchanged.

`make reclaim-tmp-worktrees` (issue #2141) is the DELETE side of that preflight — the safe collector a host run invokes once headroom is confirmed, reclaiming `/tmp` worktree and probe-tree debris that is provably safe to delete. A tree is removed only when it is clean AND its HEAD is an ancestor of `origin/main` AND it has been idle at least `MIN_IDLE_MIN`; a dirty tree and a tree whose HEAD may be the only copy of novel work are reported, never deleted. `DRY=1` is the default and deletes (and pins) nothing — `DRY=0` acts. `FORCE=1` drops the on-main and idle tests but NEVER the uncommitted-files refusal, and before a forced removal of a novel head it pins that head as `refs/reclaimed/<worktree-name>` inside the collector's repo and verifies it with `git for-each-ref refs/reclaimed`, so the forced removal can never destroy the only copy. A second pass handles deregistered debris (a `/tmp` directory absent from `git worktree list`) and deletes it only when it is cache-only root-owned build leftovers whose head is pinned; the four measured operator directories `/tmp/Notification Cache`, `/tmp/hf`, `/tmp/gatepkg` and `/tmp/1898-unzip` shapes are never touched. Root-owned leftovers a lane cannot delete are reported with the exact `sudo rm -rf <path>` remedy instead of being retried. `SCAN_ROOT=`, `REPO=`, `MIN_IDLE_MIN=` and `BASE=` override the defaults; the tick's host-space step runs `make check-host-space` to refuse a doomed build and `make reclaim-tmp-worktrees` (dry by default) to reclaim what is provably safe — see `tests/test_reclaim_tmp_worktrees.py` for the refusal and pin proofs.

### Fleet architecture review (issue #3106)

| Target | What it does |
|---|---|
| `make check-fleet-roster` | SUBSET gate: fails naming any `agents/manifest.json` profile absent from `## Host lane fleet` in `docs/ARCHITECTURE.md` (extra lanes allowed; CI has no live profiles, #928) |
| `make fleet-architecture-brief` | Deterministic brief from the tree doc + manifest + every lane `SOUL.md`; no model call |
| `make fleet-architecture-suggest` | ONE Hermes leg inside the agent image; writes ONLY the suggestions file, never code |
| `make fleet-architecture-publish` | Files ONE marker-deduped refined issue, nothing when empty or already open; never merges |

The Monday 03:43Z lane (`.github/workflows/fleet-architecture-review.yml`) chains these in that order.

### Import roots

`make check-import-roots` refuses a test file that carries its own `sys.path` entry (only `tests/conftest.py` may) or imports a `scripts/` module bare, and it **ratchets** against `tests/fixtures/import-roots-baseline.json`: the count may fall as the migration batches land and may never rise, so the guard can ship before the migration finishes (issue #796). When a count rises, the refusal prints the aggregate line **and** the `file:line` of every site that rule counted, so the author of the new root reads it in the gate's own output instead of running `report` (issue #1066). The baseline records a count, not a set, so the output names all of them and says so — it never guesses which one is new.

## The wiki is a compiled corpus: its index and log are generated (issue #6194)

`agent-wiki/` is the fleet's memory, and a corpus of 1,225 notes needs an entry point. Two backbone
files are rendered, never hand-written — `agent-wiki/index.md`, the topical index (one section per
topic, one line per page with its date and issue references), and `agent-wiki/log.md`, the
maintenance log, one dated line per action the maintainer took.

| Target | What it does |
|---|---|
| `make wiki-index-build` | Renders `agent-wiki/index.md` from the notes on disk and records the render in `agent-wiki/log.md` |
| `make wiki-index-report` | Prints the topic census and every coverage defect; a report prints and exits 0 whatever the debt |
| `make wiki-log-append EVENT=<text>` | The only sanctioned way a line reaches the log |
| `make check-wiki-index` | Fails RED when the index is missing, stale against the pages, links a page that is gone, or the log has no dated entry |

The renderer is `scripts/wiki_index.py` (stdlib only, no subprocess), and `make check-wiki-index`
runs inside `ci-unit` right after `make check-docs`, so a note added without a re-render reddens the
battery. `llgenie-documentation-maintainer` owns the lane; `llgenie-status-keeper` reads the log in
its status round.

## Asking the corpus a question, from the checkout you are in (issue #6572)

Rebuild and audit are not recall. `scripts/wiki_lookup.py` ranks the notes with BM25 and then walks
one hop of `data/wiki-graph.json`, so a note linked from a match is in the answer and says which note
it came from. The root is resolved from the working directory — `make wiki-lookup` run inside
`../llgenie-wt/<lane>` reads that lane's corpus, which is where every lane lives (AGENTS.md, one
agent one worktree).

| Target | What it does |
|---|---|
| `make wiki-lookup QUERY="lane preflight"` | Rank the notes that answer the query; `LIMIT=` caps the list, `WORKTREE=<path>` points at another checkout, `ENGINE=obsidian` routes through the vendored Obsidian connector (issue #6345) |
| `make wiki-orient` | Where to start: the hubs, the most recent notes, the orphans |
| `make wiki-neighbors NOTE=<note-stem>` | One note's graph neighbourhood |
| `make check-wiki-lookup` | Fail RED when `agent-wiki/` is missing, when the committed graph no longer matches the notes on disk, when the graph carries dangling links, or when a probe query answers nothing |

`make check-wiki-lookup` runs in `ci-unit` after `make check-wiki-index`, and
`scripts/lane_preflight.py` can replay it with `make lane-preflight --gates check-wiki-lookup`.
The retrieval half of the Karpathy pattern (issue https://github.com/asimov-agent/llgenie/issues/6364)
is this entry point; the ranking upgrade (issue https://github.com/asimov-agent/llgenie/issues/6368)
and the PR-body wiki line (issue https://github.com/asimov-agent/llgenie/issues/6378) are separate lanes.


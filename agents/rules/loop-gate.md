# Loop gate (run before claiming done — B20-equivalent)

Never report a change done without running the loop:

```bash
make loop            # runs: download-test-model -> lint -> test-unit -> test-install
                     #      -> test-health -> test -> openspec-validate
# or the explicit runner:
python3 scripts/loop_harness.py
```

- `scripts/loop_harness.py` runs the stages in a fixed order and **fails
  closed** (any failed stage → non-zero exit even if later stages run and pass).
- **`lint` stage (`make lint`) is mandatory:** every tracked text file must end
  with a trailing newline. `make lint-fix` appends the missing newlines
  reproducibly. (.editorconfig enforces this in-editor.)
- **`health` stage (`make test-health`) is mandatory and end-to-end real:** it
  launches the installed `~/bin/llgenie` with a lightweight model
  (`~/models/Qwen/8GB/qwen2.5-0.5b-instruct-q4_0.gguf`, auto-fetched by
  `make download-test-model`), waits for `/health`, POSTs `"hi"` to
  `/v1/chat/completions`, and asserts a real text reply. This proves the host
  install serves a model from ~/bin.
- The hermetic gates (`make test-unit`) need no external dependency and MUST be
  green before any "done" claim.

### NO fallback implementations — one code path through the container, everywhere

There are NO fallback/dual implementations in the repo. Each stage has exactly
ONE code path that runs through the **same test container image** on CI and on
the local host, so behaviour is byte-identical in both. Concretely:

- **Model download** = the official `hf`(huggingface_hub) CLI with the
  resume/retry-throttle logic in `scripts/hf_download.py`. `hf` is bundled into the test image
  (`huggingface_hub[cli]`) and found via `shutil.which("hf")` — never a
  `requests`/`urllib` downloader, never a host-path or secondary-CLI branch.
  `download_test_model.py` resolves `hf` from PATH only and aborts if absent
  instead of falling back.
- **Runtime (`RUNTIME`)** is `nerdctl` by default but resolves to `docker` only
  because that's a *tool-availability* check for the same container engine on
  non-Colima hosts (CI uses docker). This is not a second implementation of a
  *stage*; the command shape is identical via either.

Anything that adds a second, differently-implemented path for the SAME resource
(downloader, HEALTH check, model resolution) is a regression and will be
rejected, even when it "would just work" as a fallback.

### Inference servers run ONLY in their container images (mandatory, durable)

Every inference server (llama.cpp, the Prism and LaurentZuijdwijk forks, vLLM,
Ollama, SGLang, ...) is built, run and tested **only through its engine image**.
No engine is compiled or pip-installed on the host.

- **A real OpenAI server always gets an image. Never opt it out.** Every engine the
  trending-local-llms registry lists that serves an HTTP API (`servable: true`) gets
  `container:` entries for each of its backends, a generated Dockerfile, a CI
  `engine-image` job and a version test. `container: false` is only for an engine that
  is not a server at all (a drafter, a benchmark harness, a browser library). An
  interactive upstream installer is not a reason to skip the image: compile the engine
  into the image the way the upstream project builds it, and leave the model download to
  the first start. An engine with no image is invisible to `llgenie` — it never appears
  in the trend list and is never offered — so dropping one silently hides the README's
  top pick.
  are read by ONE target only: `make generate-engine-params`. It writes the frozen
  per-arch params, one Dockerfile per engine × arch
  (`containers/engines/dockerfiles/<id>/Dockerfile.<arch>`) and the shared bases.
  Commit the result. `make build-engine ENGINE=<id> ARCH=<arch>` builds strictly from
  those files with plain make: no LLM, no skill reading. Use the engine's official
  image (or the shared llgenie base) as the base whenever one exists.
- **Disabled images:** an engine x arch image that cannot build or finish in CI goes into
  `DISABLED` in `scripts/engine_image.py` with its tracking issue (now #103). It is then
  left out of the CI matrix, `make install`, `llgenie --pick` and the tests; never leave a
  red or endless job in the pipeline instead.
- **CI pipeline per engine × arch, in parallel:** build -> test -> publish.
  1. `make build-engine` (registry layer cache; unchanged params are not rebuilt).
  2. Post-build test stage, driven by python test files through make:
     cpu images serve a tiny model and must answer on the OpenAI API
     (`make test-engine` -> `tests/test_engine_runs.py`, run inside
     `llgenie/test:latest`: `GET /v1/models` lists `llm-local`, a chat completion
     answers). Images that cannot serve on a GPU-less runner must at least print
     their engine version (`make test-engine-image` -> `tests/test_engine_version.py`,
     `docker run <image> version`).
  3. `make push-engine` publishes to the repo's GHCR (`ghcr.io/<owner>/llgenie/<name>`)
     on EVERY push run (feature branches too, default for now, #101) and ONLY after
     build + tests passed. It is a step of every `engine-image-*` job, so a same-repo
     `pull_request` run publishes what it built and tested (measured: run 38121659510
     pushed `llama-cpp:23b0202a-021e11d2-cuda`). A FORK head cannot: GitHub scopes its
     `pull_request` token to the base repo's packages read-only and refuses the write
     (`denied: installation not allowed to Write organization package`, measured on PR
     #651). That refusal is a permission no fork PR can be given, so `push` turns THAT
     message, inside a `pull_request` run only, into a loud skip — a `::warning::`
     annotation plus a `SKIP publish <ref>: pull_request token cannot write … (issue
     #155)` line — and the image is still built and post-build tested; the run that
     lands the change on `main` publishes it. The policy lives in the script, never in a
     scenario-scoped workflow `if:` (`tests/test_ci_images.py::test_no_ci_step_or_job_is_skipped`
     forbids those). A push run's denial, or any other failure (network, bad tag, an
     image that fails its own version test), still fails loudly — never a silent pass.
  4. The separate `engine-published-test` matrix (jobs `test-published-<engine>-<arch>`) (every push run, after all builds) pulls
     every image back from GHCR with no build and no cache, checks the digest, checks
     the binary version, STARTS the container and chats "hi" on
     `/v1/chat/completions` (cpu images, and the GPU images of engines with a CPU
     fallback run without GPU devices; GPU-only engines get the version test; no
     self-hosted runner), then installs it from the registry + `make test-built-engine`
     (issue #102).
- **`make install`** builds nothing natively. It PULLS this host's backend's published,
  CI-tested images (`LLGENIE_REGISTRY`, default `ghcr.io/asimov-agent`; never builds unless
  `BUILD=1`), the llama.cpp core by default (`ENGINES=all` for every engine; llgenie pulls
  any other engine on first use). CI tests it last, per backend, against the published
  images (`install-published`). It writes a start script per engine into `~/bin`
  (`llgenie-engine-<id>`, plus the container shims `~/bin/llama-server` (stock
  llama.cpp image) and `~/bin/prism-server` (Prism image), picked by card tree by
  `llgenie`), then runs `make test-built-engine`: every start script must print its
  engine version via its image. Only Metal (Apple-Silicon, cannot run in a container)
  is exempt.
- **The CI `install` job waits for the images it pulls (issue #169).** `make ci-install`
  runs `make ci-wait-engine-images ARCH=cpu` BEFORE `make ci-install-run`: the gate resolves
  exactly the tags `install` pulls (`install_engine_launchers.install_plan` is the one place
  that list is built) and polls the registry manifest until each is published, naming and
  failing on a tag that never appears. It never builds an image, never pulls a different tag,
  and never skips an engine. The gate is a make prerequisite, not a workflow step, so the job
  keeps running exactly one `make ci-<job>` target, and the OS branch lives in the gate
  target itself (`ci-install` stays OS-neutral — macOS pulls no engine image, #120). Without
  it, the first run of a new pin fails `[install] FAIL llama.cpp/cpu: not published` while
  its own `engine-image-*` job is still pushing that tag.
- **Native Metal engines (issue #114) — the one exception to "only in images".** On an
  Apple-Silicon Mac (`host_arch()` = `metal`) the engines whose skill has a `metal`
  install (TensorFold first) run natively, because Metal cannot reach a container. They
  are never installed by `make install`; **the llgenie pick makes them ready**:
  interactive `llgenie` is hardware → README trend list that fits → model → its engines
  → engine, and picking a Metal engine runs its skill's install script whatever is on
  the host: missing → install, installed at another version than the skill's pinned
  `version:` → update to the pin, at the pin → reuse
  (`engine_skills.native_status` / `install_engine_launchers.ensure_native`). The
  engine list shows which (`(installs X on pick)` / `(installed A -> updates to X on
  pick)` / `(installed X)`), `--dry` never installs, a failed install fails loudly and
  leaves no start script. Never add a second install path for them.
- **Native engine tests are hardware-scoped.** `make test-native-engine`,
  `test-native-engine-serve`, `test-native-engine-light`, `test-interactive-tensorfold[-ci]` run their real cases
  (real `uv`, isolated `UV_TOOL_DIR`, real install, Metal serve) only on an
  Apple-Silicon Mac, locally (no CI job: the macOS runners have no Metal GPU). On any
  other host (every Linux job) they print that native engines are Metal-only and exit
  0; that host's engines are tested in their images. Never call them from a Linux job
  and never make them run Metal cases elsewhere. The picking logic itself is covered
  on every host by hermetic tests in `make test-unit` (`tests/test_tensorfold_seamless.py`,
  incl. the interactive pty pick of Qwen3.8-27B → TensorFold).
- **Tests never run an engine on the host.** All engine tests go through the engine
  images; the only host artifacts are the files `make install` writes. Python test
  tools come from the test image (`containers/test/Dockerfile`, deps from
  `tools/requirements*.txt`), so the test environment is the same everywhere.
- **GPU images use the host driver.** cuda images never contain a driver; every
  `docker run` (make run-engine, the start scripts, the llama-server shim) passes
  `--device nvidia.com/gpu=all`, the CDI device from nvidia-container-toolkit
  (`sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`), which mounts the
  host's `libcuda.so.1`/`nvidia-smi` into the container. ROCm passes `/dev/kfd` +
  `/dev/dri`, Vulkan `/dev/dri`. `make install` on a cuda host fails loudly without
  the toolkit.
- **The test image holds no inference server.** `make test-install-ci`,
  `make test-health` and `make test-top-tier-serve-ci` run pytest in the test image
  with the host docker socket mounted (`$(ENGINE_TEST_RUN)`); the servers they talk
  to are the engine images. Never add a llama-server build (or any engine) to
  `containers/test/Dockerfile`.

### Engine bump dependencies (issue #186, mandatory, durable)

`make engine-bump ENGINE=<id>` runs before the weekly commit. It pins the skill,
derives, applies, then runs `make generate-engine-params ENGINE=<id>`. That
generator rewrites `containers/engines/dockerfiles/<id>/Dockerfile.<arch>` from
the skill. It does not read the new upstream commit. A package the new pin added
reaches that engine's image only when the skill already installs it, or when
this step writes it onto the skill first.

**Why.** An engine image gets Debian packages from two places. The shared base
(`containers/engines/base/Dockerfile.<backend>`, `BUILD_TOOLS` plus that
backend's defaults) is the toolchain every compiled engine shares. The second
`apt-get install` layer is that engine alone, and its names come from the skill
key `container.<backend>.apt`. The key is written inline in the front matter:

```yaml
apt: [libatomic1, libgomp1, python3-venv]
```

There is no `apt-list` file. `generate-engine-params` copies those names into
that engine's Dockerfile and leaves the shared base alone. A library added to
the base would be installed for every engine. A new name that never lands on
`apt:` is absent from the image, because the generator has nothing else to copy.

**When.** On a bump that has both the old sha and the new sha. A derive with no
old sha does not run this comparison: the whole file would look newly added, and
that is a first import, not a delta. The read is `git show <sha>:<path>` on the
real clone, for the skill's watched `requirements*.txt` (a name containing `dev`
or `test` is skipped), `pyproject.toml`, and `Dockerfile`. When the watch list
has none of those, the repo-root copies of the same three names are used. The
comparison finishes inside `derive`, before `pin`, before `_apply_findings`, and
before `generate-engine-params` and the workflow's `git commit`.

**What — Python.** Names present at the new sha and absent at the old sha are
`python_added`. When the skill install already runs `pip install -r` or
`uv pip install -r` on a requirements file, or the install mentions both
`pyproject.toml` and `pip install`, `python_covered` is true. The bump reports
the names and does not add an install line: the existing line reads the file at
the new pin when the image builds. When the install does not do that, `hard_fail`
names the packages. The bump does not invent a pip line.

**What — apt.** Names newly present on an `apt-get install` line in the pin's
Dockerfile, and not already on any `container.*.apt` list, are the apt delta.
When the skill already has an `apt:` line, they are `auto.apt_add` and
`_apply_findings` appends them to every front-matter line of the form
`apt: [name, name]`. Both backends receive the name, because the Dockerfile did
not say which backend it belongs to. `generate-engine-params` then writes those
names into that engine's Dockerfile only. When the skill has no `apt:` line,
`hard_fail` names the packages and no `container:` block is created.

**What the unit test must prove before a bump (issue #192, mandatory).** One
fixture is the old tag's files and the new tag's files. `bump()` runs on it
through pin, apply, and `make generate-engine-params`. That make target runs
`write_params`. The test reads the Dockerfile and the params JSON that command
wrote in the checkout. A Makefile target of `@true` does not test the bump. A
`render_dockerfile` call after `bump()` returns does not test the bump. The
run does not commit and does not push. These tests live in
`tests/test_engine_bump.py` and run under `make test-unit`, which
`make ci-unit` runs on Linux and macOS.

A release pin is two tags. The test builds both trees in a real git repo, tags
them, and calls `derive` with the old sha and the destination tag. Names
present at the old tag are not new. Names in both trees are not added. Names
only the new tag added are the install delta. The Dockerfile `make` wrote
contains that apt name on its `apt-get install` line. The shared base
Dockerfile does not. The install steps still contain the existing
`pip install -r` line and do not name the new Python package. A hard-fail
leaves that name out of the Dockerfile and out of the install steps. A test
that stops at the skill `apt:` line does not show what the image build will
install.

**What — removed packages.** Names present at the old sha and absent at the new
sha are `python_removed` and `apt_removed`. The bump does not delete them from
the skill and does not invent a pip line. It does print them. The `DEPS` line
is:

```text
[engine-bump] DEPS python_added=… apt_added=… python_removed=… apt_removed=…
```

It is printed when any of the four lists is non-empty. A pin that only removes
packages still prints the line. The TensorFold v1.0.7 pin removed
`huggingface-hub`, `jinja2`, `mlx`, `mlx-lm`, `numpy`, `safetensors`, and
`tokenizers`. The unit test uses those seven names.

**What — the PR.** A dependency `hard_fail` does not abort the bump. The pin
still moves, the PR still opens, the body carries the hard-fail and the `DEPS`
line, and CI goes red until a person fixes the skill. A removed cmake option
or launch flag still raises `HardFail`: derive applies nothing, and the pin
still moves.

**What — a binary that already exists.** `dpkg-shlibdeps -O <binary>` names the
Debian packages that binary links, runtime libraries only. The weekly bump does
not compile and does not unpack, so it does not run this command. Use it once a
binary is on disk. It does not see headers, and `apt-file` is not how this step
finds a package. `cmake` and `tar` do not print apt names.

**What — detect.** The archive install sets `detect` to
`{prefix}/{version}/bin/{id} --version`. A missing file makes bash print
`No such file or directory` with the version inside the path. That line is not
an installed version. A program that prints its own version and exits non-zero
(Ollama with the daemon down) is still installed.

Do not guess a package name. Do not put one engine's package into the shared
base. Do not rewrite the TensorFold unit tests that still expect `git+` as part
of this step. Issue #170 (the install job pulling an image tag before
`engine-image-*` publishes it) is a different change.

### NO SKIPPED TESTS — every test must run and pass (mandatory, durable)

A skipped test is a **loud FAILURE**, never a silent skip. There are NO
`pytest.skip()`, `@pytest.mark.skipif`, or conditional-skip in the test suite —
a test that cannot run because a prerequisite is missing (a llama-server binary,
`~/models`, `make install` artifacts, network, etc.) FAILS the run loudly with a
clear message telling you what to provision. This exists so a broken/absent
prerequisite can **never silently pass CI** while the real behavior is unverified.

Mechanics of the guarantee:
- The conftest `pytest_report_teststatus`/`pytest_runtest_logreport` hooks turn any
  skipped test into a failure in the exit code.
- The test HARness provisions prerequisites so tests genuinely run:
  - `make test-install-ci` performs a REAL `make install` + seeds a model, then runs
    `tests/test_install.py` — all in ONE container, no skip.
  - `make test-health` / `make test-top-tier-serve` download their model/server first.
  - If you genuinely cannot provision a prerequisite (e.g. no GPU), you do NOT skip —
    you run the CPU/container equivalent and report it as an explicit limitation.
- If a prerequisite is structurally impossible to provide, the test must assert a
  meaningful behavior that CAN run (e.g. the error message / CLI contract), never
  `pytest.skip("needs X")`.

**`xfail` is a skip in this repository.** A test that takes an `@pytest.mark.xfail`
marker is still a skipped test — pytest reports its failed body as `skipped` with
`wasxfail` set, and the conftest's `pytest_report_teststatus`/`pytest_runtest_logreport`
hooks both ask the single `_skip_violation()` predicate, so an `xfail` is caught exactly
like any other skip and a recorded violation makes the run exit red. There is no "known
failure" bucket in the gate: a green run must mean every test ran and passed. The
replacement for a known defect is a test that **asserts the defect's current behaviour**,
so the fix reds the test and its deletion is forced mechanically instead of remembered.
See `docs/TESTING.md` (linked from `README.md`) for the long form of the contract.

### Business logic is never mocked (mandatory, durable)

A test that claims to lock business logic runs that logic. It MUST NOT replace
the system under test with a stub, fake, or monkeypatch. `plan`, `derive`,
`pin`, apply, loaders, guards, rewriters, and any other function of the
product are the behavior. A test that passes because a mock returned the
answer the assertion wanted does not lock that behavior and is a defect.

The only stand-in allowed is an **external** system, and only when the test
is **not** end to end:

- A git remote may be a local repository the real `git` talks to.
- An HTTP API may be a file or a local server the real client reads.
- The production code that builds the request still runs. The test asserts
  on that request and on the files the product writes.

An end-to-end test calls the real external system. `make test-health`,
`make test-engine`, `make test-engine-bump-live`,
and the native and published-image serve tests do not mock that call.
Pointing `SKILLS_DIR` or `REPO_ROOT` at fixture files is not a mock: the
real loader and the real git still run.

### Tests address engines by id, never by index (mandatory, durable)

A test that drives `model_engine_pick.offer()` / `rank_engines()` or the
interactive picker MUST address an engine by its **id** (or derive its position
from the same call), and MUST NOT hardcode an index. The engine **order is
vendored upstream data** (`data/models.json` from trending-local-llms):
`rank_engines` sorts same-backend engines by measured t/s, so a new or updated
upstream measurement reorders a model's engines with **no llgenie code change**.

Pinning a *named* engine to a *fixed* slot — `row["engines"][1] == "llama.cpp"`,
or a literal interactive choice `engine="2"` — is a defect. When upstream shifts
the order the `registry-sync` gate goes red, so the sync PR never opens and
llgenie's data silently ages. `row["engines"][0]` meaning "the top-ranked engine"
is fine; a named engine at a fixed index is not. Use
`by_id = {e["id"]: e for e in row["engines"]}` and read `by_id["<engine>"]`, and
derive an interactive engine's 1-based position from the same `offer()` the PTY
is driven with.

Measured (2026-10-13): upstream added a TensorFold measurement on a **DGX Spark**
(an NVIDIA/CUDA box, 67 t/s) that sorted above llama.cpp (33.7 t/s) for
`qwen3.8-flash-next-125b`; two tests in `tests/test_strata_download.py` went red
(`2 failed, 4220 passed`) and the sync PR never opened.

Prove a fix is real, not a loosened test: run it against a freshly synced
registry (`make sync-registry`, `make sync-quant-catalog`,
`make render-trend-list-matrix`) in `llgenie/test:latest` and show the test fails
on the old (index-based) code and passes on BOTH the old and the new registry.

### The vendored registry is additive only (mandatory, durable)

`data/models.json` is a **copy, normalised on the way in,** of trending-local-llms'
`data/models.json`, replaced wholesale by the weekly `make sync-registry` PR.

- **What "normalised on the way in" means (issue #687), and what it does NOT.** Upstream's
  store started writing model names into `formats[].name` (`"Qwen3.8-27B"`, `"LLM (MoE)"`),
  which no consumer can act on: llgenie could not map those rows to a download, so the
  pick/matrix tests saw `use_format: safetensors` and the planner raised `StopIteration`.
  `scripts/sync_registry.normalise()` therefore restricts `formats` to the vocabulary
  (`GGUF | MLX | safetensors | mlx-safetensors | litertlm`), and a row left with none states
  the format its own repo/id names (`-GGUF`, `mlx`, `litertlm`), else GGUF — the picker's
  documented `<name>-GGUF` fallback, applied once at vendor time. A duplicated row id is
  dropped. Every departure is printed by the sync.
- **Rows are NOT folded into "one row per model".** Upstream's `models[]` holds distinct
  entities (a base model, a merged finetune, an MLX conversion, a run on one box) and its own
  README lists each as its own row; a name heuristic cannot tell `Qwen3.8-27B Defiance
  Uncensored` (a finetune) from `Qwen3.8-27B (iPad Pro + eGPU R9700)` (a run), and folding
  dropped real models. The vendored README stays upstream's list, verbatim.
`make check-registry` re-validates the NEW file's shape, which cannot see what
the sync **lost**, so a sync that dropped a key, a model, a measurement, a t/s
or an engagement counter used to land silently and only show up later as a
thin trend list (`llgenie` then ranks engines from data that no longer exists).

- **A model, a key, an engine, a list entry or a stated footprint is never removed,
  and a stated footprint is never shrunk.** Additions are always fine.
  `scripts/registry_keys.py` compares the working copy against the previously
  committed one (`HEAD:data/models.json`) and fails on: a removed model, a key gone
  from a model row (list-of-objects compared as a key union, so an upstream
  collapse/reorder is not a loss), **an engine that had a measurement for the model
  and has none** (that is the unit `rank_engines` groups by, so losing it thins the
  trend list), a lost `backends` / `supported_engines` entry, a lost format, a
  removed engine-registry entry, a lowered `weight_gb` / `context_tokens` /
  `system_ram_min` (on the model or on a measurement), and a **tracked post** (the
  `/status/<id>` of a `source_post`) that is nowhere in the new store.
- **A measurement is identified by its post, store-wide — never by its
  `(engine, hardware)` label (issue #668).** Upstream refines a hardware string
  (`RTX 6000` → `RTX 6000 24GB`), re-attributes a post to a split model row and
  upgrades a profile link to the real status URL; none of that loses a
  measurement, and keying on the label made all of it read as one and froze the
  weekly sync for 13 days (#534). `engagement.seen_posts` is a DERIVED placeholder
  (rebuilt on every upstream sort), so its element keys are not data and an emptied
  one is not ten lost keys.
- **What the store RE-READS is reported, not failed.** A surviving post's lowered
  t/s (upstream correcting a figure) and a decreased engagement counter (a live X
  re-scrape — likes genuinely fall) are printed as `NOTE:` with both numbers, and
  do not fail the gate: they remove nothing from the ranked set. Do not "fix" a note
  by widening `data/models.json`; a note is a report.
- **`make check-registry-keys`** drives it and is part of `make check-registry`,
  which `make ci-unit` (`.github/workflows/pipeline.yml`) and the weekly
  `.github/workflows/registry-sync.yml` job both run — a guard no CI job executes
  is a defect, never a spare part (bundle it into an existing target or add its
  own target following the internal-`_name` + public-wrapper pattern; the upstream
  twin of this rule is trending-local-llms rule 6d). Test:
  `tests/test_registry_keys.py`, wired into `make test-unit`.
- The same rule is enforced where the store is WRITTEN — trending-local-llms
  `check_no_value_loss` (its issue #114). llgenie never patches upstream data to
  make a sync pass: a loss is reported upstream and fixed there.
- **A data-carrying bot job carries a NEW engine; ci-unit refuses it (issue #683).** The
  weekly sync must be able to land a store that first names an engine llgenie does not
  ship: `make skills-validate … ALLOW_NEW_ENGINES=1` names that engine and continues, the
  sync's next step opens one tracking issue per new engine (`make spawn-engine-skill-issues`),
  and `make check-engine-skill-gap` in `ci-unit` is what keeps the resulting PR red until
  each engine ships a skill or gets a dated decision in `data/unsupported-engines.json`.
  Without that split the job deadlocks: measured 2026-10-26, `skills-validate` exited 1 on
  16 engines upstream had just started listing, so no sync PR landed after 2026-10-13 and
  the issues that would have decided them were never opened. `ALLOW_NEW_ENGINES=1` is never
  passed from `ci-unit`, and it never tolerates a skill whose engine left the registry.

### Agent-implemented issues always end in a monitored, green PR (mandatory, durable)

When an agent implements an issue — its own or a filed analysis issue — the work
is not done at "code written":

1. **Implement on a feature branch** cut from the tip of `main` (worktree rule
   above), with the OpenSpec change + tests in the same branch.
2. **Open the PR** (upstream base, fork head, `closes #<issue>`, one
   Conventional Commit message per logical step). Never leave the work as an
   unpushed branch or a local-only change.
3. **Monitor the pipeline the PR triggered** (`gh pr checks`), read the failing
   job's real output, and **fix the PR until the checks are green** — the agent
   owns its own PR's CI, including flaky-looking stages it can reproduce.
4. **Merge is a squash merge with a proper Conventional Commit message** (the
   PR title/body carry the issue reference), so history stays one commit per
   change. The repo's `auto-merge` job owns the merge (rule 7 above, the shape
   `trending-local-llms` uses in `qa-validate.yml`): the agent drives the PR to
   green and lets that job land it. It never merges a red PR, a draft, or one with
   unresolved review threads, and it never merges a PR a human reviewer is still
   working on — `do-not-merge` is how a human says so.

### EVERY spec scenario must have Given / When / Then (mandatory, durable)

Every spec-driven change (`openspec/changes/<name>/specs/**/spec.md`) must express each
behaviour as a strict behavior-block in the **Given / When / Then** style — the OpenSpec
scenario is the contract the tests are written against, so it must read like an example:
- Each **Requirement** carries a top-level `WHEN … / THEN …` block defining the behaviour.
- Each `#### Scenario:` has **separate lines** for `Given`, `When`, `Then` (and `And` where
  steps accumulate) — NOT one big inline sentence. Example:
  ```markdown
  #### Scenario: gated repo is skipped
  Given a repo that requires approval is trending,
  When   we pre-flight its file,
  Then   it is skipped as `access-denied` and never triple-retried.
  ```
- Every `Scenario` that implies a test MUST have matching pytest/acceptance test(s) in the
  repo (no scenario without a test, no test without a scenario), and those tests must be
  wired into the Makefile/CI gate. A validator that confirms the spec is valid (`make
  openspec-validate`) is required before a "done" claim, and the strict G/W/T block format
  should be used so the scenario is unambiguous.
- **Every `#### Scenario:` MUST carry a `- **Test:**` reference line** naming the exact
  test file + test case that locks it (e.g. `- **Test:** \`tests/test_detect_server.py::test_choose_tree_24gb_inclusive_is_prism\``),
  or — for a live end-to-end scenario that hermetic unit tests cannot run — the CI job +
  make command that exercises it (e.g. `CI jobs \`server-build-*\` -> \`make test-serve-variant TREE=… BACKEND=…\``).
  A scenario with no `- **Test:**` line is a defect: a reviewer must be able to jump from
  the spec scenario straight to the test that proves it. (See
  `openspec/changes/feat-server-clone-build/specs/llama-server-build/spec.md` for the
  reference format applied to every scenario.)
- **The Python test itself must mirror the scenario:** each acceptance/behavior test's body
  MUST carry `# Given / # When / # Then` **comment markers** at the corresponding code steps so
  the behavior is readable in-place (a test whose body is a bare wall of asserts with no
  Given/When/Then markers is a defect). **Separate each marker+code group from the next with a
  blank line** (and use a blank line after the docstring), so the Given / When / Then sections
  read as distinct blocks. Docstring may carry the prose, but the markers go in the code block.
  Example:
  ```python
  def test_real_probe_ok_on_public_downloadable_repo():
      """A public repo is downloadable over an authenticated 200."""

      # Given a public GGUF repo/file on Hugging Face
      _real_hf()

      # When  we pre-flight it with the probe
      result = llgenie_serve._probe_file_downloadable(...)

      # Then  it returns 'ok' (real GGUF chunk over an authenticated 200)
      assert result == "ok"
  ```
  This keeps the spec scenario and the test in lock-step: a reviewer reads the `# Given/# When/
  # Then` markers in the test body and confirms each maps to the spec's `#### Scenario`.

### Documentation is part of the change: a dated note, indexed — never a README append (MANDATORY, durable)

Every change — a pipeline/job/workflow edit, a feature, a behaviour, a make target, a
stage — MUST be **recorded as its own dated note in `agent-wiki/` and indexed in
`CHANGES.md` in the SAME commit**, before the PR is ready for review. The README is the
**user guide**, not the change log (issue #678): it says what llgenie is, how to install
it, how to use it, and one page on how it works, and it points at the references. Change
history appended to it was why it grew to 2,600 lines of work record while a new user
could not find "Download a model". A "done" report that makes a code change without its
note and index line is incomplete, however green the pipeline is.

1. **`agent-wiki/` — the note, one per change.** Track the implementation as a dated
   `agent-wiki/YYYY-MM-DD-<kebab>.md` entry, unique to that change: what was verified
   against the spec, the decisions taken, the current status. **Reference the issue and
   the PR it implements** (`#<issue>`, `#<PR>`), plus any related issue/PR it
   complements or supersedes. Zettelkasten rules: one idea per note, a stable dated
   filename, links — never a copy of another note. Amend the existing entry for the
   change instead of writing a second one for the same work.
2. **`CHANGES.md` — the index.** Add one row per change (date, the change in one line,
   a link to its note, the issue/PR). Newest first. `CHANGES.md` is what a reader
   follows to find the history, and it is linked from `README.md`.
3. **The user guide still describes use.** A change that adds, renames or alters a
   **user-facing** feature, `make` command, target or behaviour MUST also be mirrored in
   `README.md`'s matching section in the same commit — how to run it, what it does, how
   it fits the workflow. Automation detail (bot legs, cron slots, CI wiring, secret
   plumbing) belongs in `docs/BOTS.md`; engine build/serve detail in `docs/ENGINES.md`;
   the code map in `docs/ARCHITECTURE.md`. **Never document a change by appending a
   section to `README.md`**, and a bot never writes `README.md` at all.
4. **The gate is real.** `make check-docs` (`scripts/check_docs.py`, run by `ci-unit`
   next to `check-wiring`) fails when a user-facing make target (a `##` help line, i.e.
   one `make help` prints) is named in neither `README.md` nor a `docs/` page the README
   links, when a recorded exception in `tests/fixtures/docs-exceptions.json` goes STALE,
   when an `agent-wiki/` entry references no issue or PR, when a note is missing from
   `CHANGES.md` or an index row points at a note that does not exist, and when
   `README.md` carries an issue-numbered change heading, a change-log heading or the
   generated dispatch-table marker. A target documented in no doc needs a dated entry in
   the exceptions file (reason + date + issue) — an omission has to be a decision, not an
   accident. `make docs-report` shows the whole picture (documented / missing / recorded
   exceptions / each record's references and index state). Run it in the same commit as
   the change; a red `ci-unit` here is the gate working, not noise.
- If the full loop can't complete, still run `make test-unit` + `make
  openspec-validate` and report their real results. Never hand-edit artifacts to
  fake green; fix the root cause and re-run.

### Local GPU verification is MANDATORY (the "exercise the GPU" rule)

The CI pipeline runs a **CPU-only** health check (bare GitHub runner, no GPU).
That alone does NOT fully verify the real hardware path. Before you report any
change that touches the model launcher / health / serving as "done", YOU must
also run the check **on the host with the actual GPU (Metal)** and record it:

- The host's Metal `llama-server` (built by `~/repository/git/llama.cpp`) backs
  the `~/bin/llgenie` launcher. Run the qwen lightweight model's health check
  through the GPU path, not just the container/CPU path:
  ```bash
  # 1. the full containerized loop (fast, CPU+container proof):
  make loop            # == make loop-harness (download->lint->unit->install->health->test->openspec)

  # 2. the GPU/Metal proof — launch the host launcher (which uses the REAL
  #    Metal llama-server at ~/bin) with the Qwen/8GB model and curl its
  #    /health + a chat "hi":
  "$HOME/bin/llgenie" 0.5b --port 18080 &      # uses the Metal (GPU) binary
  curl -s "http://127.0.0.1:18080/health"
  curl -s -X POST "http://127.0.0.1:18080/v1/chat/completions" -H 'Content-Type: application/json' \
       -d '{"messages":[{"role":"user","content":"hi"}],"max_tokens":16}'
  ```
  Even simpler: `tests/test_health.py` already launches the **host**
  `~/bin/llgenie` launcher, which uses the **Metal llama-server** (GPU) — so on
  a host with the venv installed, `make test-health` IS the GPU/Metal
  verification.
- **Mandatory, not optional:** do NOT declare "green/done" from the container
  loop alone. You must additionally run the host/Metal `test-health` (the one
  that uses `~/bin/llgenie` with the Metal binary) against the `Qwen/8GB`
  model and see the GPU reply. Record the GPU/Metal result in the loop summary.
- If the host GPU (Metal) backend is genuinely absent, state that explicitly and
  report the CPU/container result Honesty instead of pretending the GPU path ran.

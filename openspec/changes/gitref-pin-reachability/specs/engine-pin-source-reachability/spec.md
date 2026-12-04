## ADDED Requirements

### Requirement: Every committed git-ref engine pin must resolve upstream at gate time

The engine-pin gate SHALL probe the pinned source commit of every committed git-ref engine pin (`repo` + `pinned` in `containers/engines/params/*.json`) against its upstream repository, in addition to — never instead of — the GHCR manifest probe. A pinned source that upstream answers with 404/422 on both the commit and its tag ref MUST redden the gate and name the engine, repo, ref and sha. A pin naming an annotated-tag object sha — which the commits endpoint answers 422 — MUST resolve through its tag ref and not be called dangling. A probe that cannot reach upstream (rate limit, network failure) MUST be reported as inconclusive without asserting a dangling pin, and MUST not be reported as verified.

#### Scenario: A branch-typed pin whose commit was pruned upstream
- **Given** a params cell whose `pinned` sha 404s on its `repo` via the injected probe
- **When** the pin gate runs
- **Then** the gate prints `SOURCE DANGLING` naming the engine, repo, ref and sha, and exits non-zero.

#### Scenario: The committed fleet with all pins resolving
- **Given** every git-ref pin's commit resolves upstream (injected probe)
- **When** the pin gate runs on the unmodified tree
- **Then** each git-ref pin is reported `SOURCE OK` and the exit code is zero.

#### Scenario: A pin naming an annotated tag object resolves through its ref
- **Given** a params cell whose `pinned` sha is an annotated tag OBJECT sha (422 on the commits endpoint) whose `ref` still resolves via `git/refs/tags`
- **When** the pin gate runs
- **Then** the pin is reported `SOURCE OK`, not `SOURCE DANGLING`.

#### Scenario: Upstream is unreachable
- **Given** the probe answers something other than 200/404 (e.g. rate limited)
- **When** the pin gate runs
- **Then** the pin is reported inconclusive, no dangling claim is made, and the manifest verdict decides the exit code.

#### Scenario: Pinless params are never probed
- **Given** a params file with no `pinned` field (prebuilt wheel engines)
- **When** the pin gate runs
- **Then** no upstream probe is issued for it.

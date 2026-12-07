## ADDED Requirements

### Requirement: The bump owns the frontmatter keys it writes

The engine-bump lane **MUST** set `pinned`, `verified`, `ref` and `version` in an engine skill's
frontmatter, creating a key that is absent rather than aborting when it cannot find one. Only the keys
the bump owns may be created; a skill file is otherwise preserved byte for byte.

#### Scenario: A tag-ref skill has no version key

- **Given** an engine skill whose frontmatter carries `ref: v0.1.0`, `ref_kind: tag` and `pinned: 07ebd93d…`
  but no `version` key
- **When** `make engine-bump ENGINE=<id>` resolves the newest upstream tag `v0.1.1` at sha `abc123…`
- **Then** the bump exits 0
- **And** the frontmatter carries `version: v0.1.1`, `ref: v0.1.1` and `pinned: abc123…`
- **And** the body of the skill file is byte-identical to the input

#### Scenario: A key is inserted beside the key it describes

- **Given** a frontmatter block in the order `ref`, `ref_kind`, `pinned`, `verified`
- **When** the bump creates the `version` key
- **Then** `version` appears immediately after `ref` and before `ref_kind`
- **And** no other key's line is moved or rewritten

#### Scenario: Existing keys are edited in place

- **Given** a skill whose frontmatter already carries `version: v1.4.0`
- **When** the bump writes `version: v1.5.0`
- **Then** exactly that line changes
- **And** no duplicate `version` key is added

### Requirement: A created key is reported

The bump **MUST** print, on stdout, every frontmatter key it created, naming the skill and the key.

#### Scenario: The lane log shows the growth

- **Given** an engine skill missing `version`
- **When** `make engine-bump ENGINE=<id>` completes
- **Then** its output contains a `[engine-bump]` line naming the created key `version`
- **And** the line names the skill it was created in

# base-image-digest-pins

## Why

Issue #4984 measured that the shared base images never move: `llgenie/base-cpu`,
`base-cuda`, `base-rocm` and `base-vulkan` each have three published versions, all
created before 2026-11-01, and every engine image built on them carries that frozen apt
snapshot — 237 open issues name `linux-libc-dev`, 77 `ffmpeg`, 64 `pillow`, 28 the Go
`stdlib`.

The reason is structural, not accidental. The base tag is content-addressed
(`base_tag` = sha256 of the rendered base Dockerfile, `scripts/engine_skills.py`), and
`scripts/engine_image.py::build_base` returns early when that tag already exists in the
registry. The Dockerfile says `FROM ubuntu:24.04`, whose content changes only when the
rendered text changes — so `apt-get upgrade -y` never runs against a newer upstream
Ubuntu and the snapshot stays frozen while trivy keeps re-reporting the same advisories.

## What Changes

- **Pin the upstream base refs to registry digests.** A committed
  `containers/base-pins.json` maps every `DEFAULT_BASE` ref (`ubuntu:24.04`,
  `nvidia/cuda:13.0.2-devel-ubuntu24.04`, `nvidia/cuda:13.0.2-runtime-ubuntu24.04`,
  `rocm/dev-ubuntu-24.04:7.0-complete`) to the digest the registry answers for it, and the
  generated base Dockerfiles render `FROM <ref>@sha256:<digest>`. The pin makes the
  snapshot explicit: refreshing it is a one-line edit that moves the content hash, which
  moves the base tag, which forces `build_base` past its early return and rebuilds every
  engine cell on the new snapshot.
- **`make refresh-base-pins` resolves the digests.** A new `scripts/base_pins.py` reads
  each base ref from its registry (GHCR directly, Docker Hub through its anonymous pull
  token), and writes the pins. Docker Hub returns 401 for unauthenticated manifest reads
  (measured 2026-12-02: `rocm/dev-ubuntu-24.04:7.0-complete` 401 without a token, 200 with
  one), so the token is required, not optional.
- **`make check-base-pins` gates it in `ci-unit`.** The gate fails when a base ref has no
  pin or when a rendered base Dockerfile still carries a bare `FROM`, so a base cannot
  silently drift back to a floating tag.

## Not covered

- Rebuilding and republishing the engine images themselves: that is the CI engine lanes'
  job (the owner's directive keeps image builds in CI), and the digest pins only make the
  rebuild reachable from here.
- Re-pinning the Python/Go dependency pins inside engine images (`pillow`, `ffmpeg`,
  edge0's Go toolchain): the skill pins are a separate work item.

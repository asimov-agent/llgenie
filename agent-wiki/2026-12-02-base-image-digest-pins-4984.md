# Base images get digest-pinned upstream refs (issue #4984, PR #5013)

**What was measured.** The four shared base images (`llgenie/base-cpu`, `base-cuda`,
`base-rocm`, `base-vulkan`) each have three published versions, all created before
2026-11-01, and 237 open security issues name `linux-libc-dev`, 77 `ffmpeg`, 64 `pillow`
and 28 the Go `stdlib` because every engine cell inherits that frozen apt snapshot. The
freeze is structural: `base_tag` is `sha256(rendered base Dockerfile)[:10]`
(`scripts/engine_skills.py`), and `scripts/engine_image.py::build_base` returns early when
that tag already exists. `FROM ubuntu:24.04` only changes when the rendered text changes,
so `apt-get upgrade -y` never sees a newer Ubuntu.

**Key decisions.**
- The pin lives in a committed file, `containers/base-pins.json`, not in the Dockerfiles:
  `scripts/base_pins.py` resolves the digest and `engine_skills.pin_base()` renders
  `FROM <ref>@<digest>`. A refresh is then a one-line edit that moves the content hash,
  which moves the base tag and forces a rebuild of every cell built on it.
- Engine-level `FROM llgenie/base-<backend>:<tag>` lines are not touched — those tags are
  already content-addressed by this repo. Only the upstream refs are pinned.
- Docker Hub answers manifest reads only with a token (measured 2026-12-02:
  `rocm/dev-ubuntu-24.04:7.0-complete` 401 unauthenticated, 200 with the anonymous pull
  token), so `hub_token()` fetches it; GHCR needs none.
- `make check-base-pins` is hermetic (no container) and is registered in
  `scripts/ci_unit.py`'s `MAKE_SEQUENCE`, so a base ref cannot drift back to a floating tag.

**Status.** `pytest tests/test_base_pins.py` 9 passed; `make refresh-base-pins` pinned all
four refs (`ubuntu:24.04` `sha256:261d8cb462e9`, cuda devel `sha256:5dc1bca23d05`, cuda
runtime `sha256:6a0e31b59e70`, rocm `sha256:ffd8ac00ca6c`); `make generate-engine-params`
rewrote 29 Dockerfiles with the new base tags and now reports 0 changes, so the committed
files match the pins. PR #5013 ships the mechanism only: the dependency re-pin is #5011 and
the fleet rebuild/republish is #5012, both linked from #4984.

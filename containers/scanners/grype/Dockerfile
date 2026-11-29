# syntax=docker/dockerfile:1

# Grype + Syft — the vulnerability matcher and the SBOM cataloger it reads (issue #714, parent #713).
# Syft now has its own pinned image (issue #746); the copy baked here is kept for compatibility,
# and its pin is NOT independent: `scanner_image.py check` asserts every baked `<TOOL>_VERSION`
# against that tool's authoritative digests.json entry (issue #3292). Both pins name 1.57.2-r0.

# Why an image and not an install step in the workflow: a scanner installed at scan time is a
# mutable tool on a mutable base, with network access during the scan. This image fixes the base by
# DIGEST and every package by exact version, so the same scan is the same program everywhere.

# Kotlin-style rule this file lives by: no floating tag, no version range, no `latest`.
# `make test-scanner-image SCANNER=grype` must print the pinned version.

FROM cgr.dev/chainguard/wolfi-base@sha256:0feab531471d2edfcca55f18883441cb7df598e724fa2dedf9985273f532eed7

# The scan pipeline writes the CycloneDX SBOM with the dedicated syft image and reads it with
# this one. The bundled syft below is a compatibility binary, not a second authoritative pin:
# `ARG SYFT_VERSION` must match digests.json's `syft.version` or `scanner_image.py check` fails
# (issue #3292). Grype's own ARG is checked the same way against its own entry.
ARG SYFT_VERSION=1.57.2-r0
ARG GRYPE_VERSION=0.122.1-r0
RUN apk add --no-cache ca-certificates "syft=${SYFT_VERSION}" "grype=${GRYPE_VERSION}"

USER 65532:65532
WORKDIR /work
# The image is named for Grype (the consumer) and carries the syft binary for compatibility;
# the entrypoint is only a version probe (issue #746 moved SBOM writing to its own image).
ENTRYPOINT ["grype"]
CMD ["version"]

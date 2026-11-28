## Tasks

- [x] Add `.hermes/skills` as a hashed agent-image input and build-context subtree.
- [x] COPY the tree to `/repo/.hermes` in the Dockerfile.
- [x] Move per-profile registration after provisioning and read each config back.
- [x] Assert the exact unfiltered `hermes -p llgenie-planner skills list` shape for all bot `-s` skills.
- [x] Prove three regressions fail on the old tree and 51 pass on the fixed tree.
- [x] Build the image and prove runtime resolution in a container leg.
- [x] Add the note trio and OpenSpec change.

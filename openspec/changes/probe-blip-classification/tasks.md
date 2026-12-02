1|## Tasks
2|
3|- [x] Route `scripts/engine_build_trigger.py::_published()` through `engine_image.probe_digest` and make it tri-state (published / absent / inconclusive)
4|- [x] Make `check()` dispatch nothing for an inconclusive published-skip probe and print `INCONCLUSIVE` naming the unreachable registry
5|- [x] Route `scripts/engine_alias_move.py`'s default probe through `engine_image.probe_digest` and report an unanswered post-move probe (variant tag and canonical `:latest`) as `INCONCLUSIVE`
6|- [x] Route `scripts/install_engine_launchers.py::wait_published()` through `engine_image.probe_digest` and label an unclassifiable probe failure `UNREACHABLE` in `_missing_verdict`
7|- [x] Add hermetic tests for all three sites (blip retried, inconclusive dispatch, inconclusive move, inconclusive `:latest`, UNREACHABLE verdict)
8|- [x] Verify the gates at the live head: `make lint`, `make check-workflows`, `make openspec-validate NAME=probe-blip-classification`, `make check-docs`, `make lane-preflight`, `make test-unit`

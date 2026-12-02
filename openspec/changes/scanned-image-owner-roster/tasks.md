# Tasks

- [x] `containers/scanned-images.json` carries an owner entry for every `make engine-build-matrix` cell (proven: make check-scanned-roster rc=0 '27 entries cover 27 published engine x variant cells' at head 56b8181e822e8f5eb5d1644166705aaadc15e6bb)
- [x] `scripts/security_scan.py::image_owner` falls back to the owner roster for publish-scanned images (proven: pytest tests/test_security_scan.py -q rc=0 '95 passed' at head 56b8181e822e8f5eb5d1644166705aaadc15e6bb)
- [x] `make check-scanned-roster` reddens a matrix cell with no owner entry or a missing owner file, and is wired into a workflow CI runs (proven: make -s check-workflows rc=0 'every YAML file parses' and make -s check-wiring rc=0 '534 documents' at head 56b8181e822e8f5eb5d1644166705aaadc15e6bb)
- [x] tests cover the roster gap and the fallback, and run in the unit battery (proven: pytest tests/test_security_scan.py -q -k roster rc=0 '2 passed, 93 deselected' at head 56b8181e822e8f5eb5d1644166705aaadc15e6bb)
- [x] `.gitleaks.toml` allowlists the published engine-tag shape so naming a scanned image's tag does not red the secret scan, and a provider-prefixed key is still caught (proven: make secret-scan rc=0 'no leaks found' and pytest tests/test_secret_scan.py -q rc=0 '110 passed')

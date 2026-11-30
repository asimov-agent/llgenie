# Tasks: engine-install-line-coverage-3268 (issue #3268)

## 1. Prove the pre-fix blind spot

- [x] 1.1 At `24d4effaf8d25772a6799e511947d15724c2fa18`, the repo classifier counts
      21 install lines / 6 pinned / 15 unpinned; `python3 scripts/engine_pins.py check`
      prints `OK: 6 engine pin(s) inventoried`. The 15 lines are listed on issue #3268.

## 2. Declare what cannot be pinned

- [x] 2.1 Add a git-tracked `containers/engines/pin_exceptions.json` naming each of
      the 15 unpinned lines: params file, variant, exact line, reason, owning image.
      `setuptools`, `wheel`, `setuptools-scm` are explicitly out of SBOM scope there.

## 3. Assert the subset in the gate

- [x] 3.1 `scripts/engine_pins.py`: collect all installer lines, load declarations,
      assert `installer_lines ⊆ (inventoried_pins ∪ declared_exceptions)`, report
      unclassified lines by params file + variant, keep the SBOM assertion intact.

## 4. Negative control (real gate, not a mocked return)

- [x] 4.1 `tests/test_engine_pins.py`: pass on the committed tree; red on an added
      unlisted line; red on a removed exact pin; green on an added pin/declaration;
      declaration file tracked and covering the 15 lines.
- [x] 4.2 Run `make check-security-scan` on the fixing head and on a negative-control
      fixture tree (unlisted line planted), quote the run id / command output on #3268.

## 5. Gates and record

- [x] 5.1 `python3 -m pytest tests/test_engine_pins.py -q`, `make check-security-scan`,
      `make check-wiring`, `make lint`, `make check-docs`, `make lane-preflight` green
      at the fixing head.
- [x] 5.2 One ready-for-review PR closes #3268; acceptance ticks written back with
      the measured evidence; auto-merge armed and read back.

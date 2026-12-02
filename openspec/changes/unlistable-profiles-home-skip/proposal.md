# An unlistable profiles home is skipped and named

## Why

`tests/test_agent_profiles.py::test_an_unlistable_base_skips_and_names_the_directory_it_rejected`
fails on `origin/main` at `b8780ff17`. The test points `$HERMES_PROFILES_HOME` at a mode-111
directory. In the test image (root) `Path.iterdir()` can list that directory, so
`holds_a_profile()` accepts it as a live profiles home. The gate then runs the comparison and
prints a `SNAPSHOT` caveat instead of the loud `SKIPPED` line that #923 AC1+AC4 requires. A
standing red in `make test-unit` makes `ci-unit` red and trains lanes to discount the signal.

## What Changes

- `holds_a_profile()` in `scripts/check_agent_profiles.py` judges listability by the directory's
  own read bits before calling `iterdir()`. A base with no read bit is unlistable for every
  ordinary user, so root's mode-bit bypass cannot turn it into an answerable base.
- The skip path names the rejected directory and `$HERMES_PROFILES_HOME`, and the green line
  carries `tree checks only, LIVE RULEBOOKS NOT COMPARED`.
- Two hermetic regressions lock the probe and the skip path, with `# Given / # When / # Then`
  markers, in the file `make test-unit` already discovers.

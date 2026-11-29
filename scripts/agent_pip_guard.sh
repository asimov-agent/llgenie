#!/bin/sh
# GHSA-6v7p-g79w-8964 / issue #2832 / issue #3161: upgrade pip in every bundled
# Python, then re-record the PM digest of the entry we just changed.
#
# PM records a tree digest of each tool entry when it publishes it. Editing pip
# inside ${HERMES_HOME}/tools/python-* leaves that digest stale; the next
# `hermes plugins enable nerve` calls sync_venv, PM tries to republish python,
# and the .previous- rename crosses a Docker layer boundary ([Errno 18] Invalid
# cross-device link, run 46211673792 job 141186591667). This script MUST run in
# the SAME Docker RUN as install_hermes_ci.sh, which created the entry, so the
# republish (if any) stays inside one layer.
set -eu

PYTHON_UPGRADED=no

for py in "${HERMES_HOME:-$HOME/.hermes}"/tools/python-*/bin/python3 \
          "${HOME}"/.local/share/uv/python/cpython-*/bin/python3 \
          /usr/local/bin/python3; do
    [ -x "$py" ] || continue
    "$py" -m pip install --no-cache-dir --quiet --root-user-action=ignore \
        --break-system-packages --upgrade 'pip>=26.3'
    "$py" -c 'import sys, pip._vendor.msgpack as m; v = tuple(int(x) for x in m.__version__.split(".")[:3]); assert v >= (1, 2, 1), (sys.argv[1], m.__version__)' "$py"
    PYTHON_UPGRADED=yes
done

if [ "$PYTHON_UPGRADED" = yes ]; then
    "${PM_DIGEST_SCRIPT:-/usr/local/bin/refresh_hermes_pm_digest.py}" --package python
fi

echo "[agent-image] bundled pip toolchains carry msgpack >= 1.2.1 (GHSA-6v7p-g79w-8964); PM python digest re-recorded (#3161)"

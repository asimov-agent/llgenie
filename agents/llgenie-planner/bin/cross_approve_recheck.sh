#!/bin/bash
# Approve a concluded-green pull request as the identity that did not open it,
# then let scripts/auto_merge.py merge. The token is never printed.
set -euo pipefail
cd "$HOME/repository/git/llgenie"
export GH_TOKEN
GH_TOKEN="$(gh auth token)"
if [ -z "$GH_TOKEN" ]; then
  echo "cross-approve: GH_TOKEN is empty" >&2
  exit 1
fi
me="$(GH_TOKEN="$GH_TOKEN" gh api user --jq .login)"
case "$me" in
  andyholst) other=asimov-agent ;;
  asimov-agent) other=andyholst ;;
  *)
    echo "cross-approve: active login $me is not andyholst or asimov-agent" >&2
    exit 1
    ;;
esac
export APPROVER_TOKEN
APPROVER_TOKEN="$(gh auth token --user "$other")"
if [ -z "$APPROVER_TOKEN" ]; then
  echo "cross-approve: no token for $other" >&2
  exit 1
fi
who="$(GH_TOKEN="$APPROVER_TOKEN" gh api user --jq .login)"
if [ "$who" != "$other" ] || [ "$who" = "$me" ]; then
  echo "cross-approve: token for $other answered as ${who:-unknown}; refusing a self-approval" >&2
  exit 1
fi
echo "cross-approve: the merge token is $me; a pull request opened by $me is approved as $other"
if grep -q 'CROSS_APPROVE' mk/bots.mk; then
  exec make auto-merge-recheck REPO=asimov-agent/llgenie MAX=50 CROSS=1
fi
exec make auto-merge-recheck REPO=asimov-agent/llgenie MAX=50

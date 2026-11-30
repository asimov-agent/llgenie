#!/usr/bin/env bash
# Bring ONE pull request back onto `main` (issue #246): rebase, let the agent resolve a conflict,
# verify the result structurally, push with --force-with-lease to the PR's OWN head remote.
#
# It never merges and never leaves the rebase half-done silently: a conflict the agent cannot
# resolve stops the run with the reason on the PR.
#
# Env:
#   PR            the pull request number (for the comment and the report)
#   HEAD_BRANCH   the PR's branch
#   HEAD_REPO     owner of the PR's head repository (the fork, or this repo)
#   REPO          owner/name of the repository
#   ORIGIN        git remote for REPO                 (default: origin)
#   FORK_REMOTE   git remote for HEAD_REPO when it is not REPO (default: fork)
#   AGENT_CMD     how to ask the agent; the prompt is fed on STDIN (default: make rebase-bot-agent)
#   OWN_CMD       the ownership seam around that leg (default: make rebase-bot-agent-ownership):
#                 MODE=agent grants the image runtime uid write access to /repo, MODE=host
#                 restores it for the caller (issue #3258). Set to `true` by hermetic tests.
#   RESOLUTION_DIR  where the agent may publish resolved copies when it cannot write /repo
#                 (default: .rebase-resolution, repo-relative paths inside it)
#   GATES         the structural checks after the rebase (default: the repo's fast ones)
#   DRY=1         print the commands instead of running them (the tests drive this)
set -uo pipefail

PR="${PR:?PR is required}"
HEAD_BRANCH="${HEAD_BRANCH:?HEAD_BRANCH is required}"
HEAD_REPO="${HEAD_REPO:-}"
REPO="${REPO:?REPO is required}"
OWNER="${REPO%%/*}"
SELF_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# The base remote is RESOLVED, not assumed (issue #925): this bot rebases onto `${ORIGIN}/main`, and in a clone
# whose `origin` is the owner's FORK that replays every PR onto different history. `base_ref.py` names the remote
# whose URL is the repository the PRs target. `ORIGIN` still overrides.
resolve_origin() {
  local ref
  ref="$(python3 "${SELF_DIR}/base_ref.py" --quiet 2>/dev/null || true)"
  printf '%s' "${ref%%/*}"
}

ORIGIN="${ORIGIN:-$(resolve_origin)}"
if [ -z "${ORIGIN}" ]; then
  ORIGIN="origin"
  printf '[rebase-bot] WARNING: no base remote could be resolved; falling back to `origin` (issue #925)\n' >&2
fi
FORK_REMOTE="${FORK_REMOTE:-fork}"
# `make` must PARSE the Makefile before it can run any target — and the conflict may BE in
# `Makefile` ("Makefile:628: *** missing separator", run 39566967551 on PR #446). So the agent leg
# is reached through a snapshot taken BEFORE the checkout: same target, from a file that still
# parses while the tree is mid-rebase (issue #460).
MK_SNAPSHOT="$(mktemp)"
cp Makefile "$MK_SNAPSHOT"
AGENT_CMD="${AGENT_CMD:-make -f $MK_SNAPSHOT rebase-bot-agent}"
OWN_CMD="${OWN_CMD:-make -f $MK_SNAPSHOT rebase-bot-agent-ownership}"
RESOLUTION_DIR="${RESOLUTION_DIR:-.rebase-resolution}"
# `&&`, not `;`: a `;` list reports only the LAST command's status, so a failing `make lint`
# was swallowed while `make check-wiring` passed and the branch was pushed anyway (issue #455).
GATES="${GATES:-make -n ci-unit && make lint && make check-wiring}"
MARKER="${MARKER:-rebase-bot}"
TODAY="${TODAY:-$(date -u +%Y-%m-%d)}"
DRY="${DRY:-}"
PROMPT="$(mktemp)"
LOG="$(mktemp)"
HERMES_LOG_SCRUBBED="${HERMES_LOG_SCRUBBED:-hermes-run.scrubbed.log}"
# The ownership legs each run through scrubbed_run and therefore REWRITE the redacted transcript.
# Snapshot the conflict leg's own log before the restore leg can overwrite it (issue #3258).
CONFLICT_LOG="$(mktemp)"
OWN_LOG="hermes-ownership.log"
OWN_SCRUBBED="hermes-ownership.scrubbed.log"

# --- the remote that hosts the PR's head: pushing a fork PR's branch to origin leaves a stray
# --- branch on the wrong remote, so this follows headRepositoryOwner, not the name "origin".
if [ -n "$HEAD_REPO" ] && [ "$(printf '%s' "$HEAD_REPO" | tr 'A-Z' 'a-z')" != "$(printf '%s' "$OWNER" | tr 'A-Z' 'a-z')" ]; then
  REMOTE="$FORK_REMOTE"
else
  REMOTE="$ORIGIN"
fi

run() {
  if [ -n "$DRY" ]; then echo "[rebase-bot] DRY: $*"; else echo "[rebase-bot] $*"; "$@"; fi
}

# Leave NO stopped rebase behind on a failure path: the caller's next `make` must be able to parse
# Makefile, and a conflict there can be in the Makefile itself (issues #460/#462). `git rebase
# --abort` is a no-op when nothing is in progress.
abort_rebase() {
  if [ -d .git/rebase-merge ] || [ -d .git/rebase-apply ]; then
    echo "[rebase-bot] aborting the stopped rebase so the tree is clean" >&2
    git rebase --abort >/dev/null 2>&1 || true
  fi
}

comment() {
  # $2 is the `bot-done` KIND: `rebased` only when this run really pushed, `gave-up` on every
  # failure path. The sweep counts a PR as "already rebased today" from that marker alone
  # (issues #453/#457), so recording a failure as `rebased` blocks the retry for the rest of the day.
  local kind="${2:-gave-up}"
  if [ -n "$DRY" ]; then
    echo "[rebase-bot] DRY: gh pr comment $PR --body <the outcome; kind=$kind>"
  else
    # Every comment this bot posts ALSO releases its claim (scripts/bot_claims.py, issues #279/#285).
    # The reader ages a claim by its own TTL (4h for a repair), so a run that ended has to say so -
    # on every path, which is why the release lives in this one helper rather than at the exits.
    local done_marker
    done_marker=$(PYTHONPATH="$(dirname "$0")" KIND="$kind" python3 -c \
      'import datetime as dt, os, bot_claims; print(bot_claims.done_comment(bot_claims.REBASER, dt.datetime.now(dt.timezone.utc), os.environ["KIND"]))' 2>/dev/null)
    gh pr comment "$PR" --repo "$REPO" --body "$1
${done_marker}" >/dev/null || echo "[rebase-bot] could not comment" >&2
  fi
}

# A conflict that is STILL unmerged after the agent leg is reported with its cause, not as a
# generic "did not complete" (issue #3258). The redacted transcript is the same file the public
# leg writes; a first `Permission denied` line there distinguishes a read-only checkout from a
# model that genuinely could not resolve the conflict.
failure_detail() {
  local git_log="${1:-}"
  local unresolved eacces gitline=""
  unresolved="$(git diff --name-only --diff-filter=U 2>/dev/null | tr '\n' ' ')"
  eacces="$(grep -m1 -E 'Permission denied|EACCES' "${CONFLICT_LOG}" 2>/dev/null | cut -c1-240)"
  if [ ! -s "${CONFLICT_LOG}" ]; then
    eacces="$(grep -m1 -E 'Permission denied|EACCES' "${HERMES_LOG_SCRUBBED}" 2>/dev/null | cut -c1-240)"
  fi
  if [ -n "$git_log" ]; then
    gitline="$(grep -m1 -E 'needs merge|error:|fatal:' "$git_log" 2>/dev/null | cut -c1-240)"
  fi
  printf 'unmerged files: %s' "${unresolved:-none}"
  [ -n "$gitline" ] && printf '; git: %s' "$gitline"
  [ -n "$eacces" ] && printf '; agent: %s' "$eacces"
  return 0
}

# The agent stages directly when the checkout is writable. If it could only publish a verified
# copy, install it ONLY for a path that is still unmerged, with the repo's own checks first:
# no markers anywhere, and CHANGES.md byte-identical to `changes_index.py render` (issue #3258).
install_resolution() {
  local path artifact left
  while IFS= read -r path; do
    [ -n "$path" ] || continue
    artifact="${RESOLUTION_DIR}/${path}"
    [ -f "$artifact" ] || continue
    if grep -qE '^(<<<<<<<|=======|>>>>>>>)' "$artifact"; then
      echo "[rebase-bot] refusing $artifact: conflict markers remain" >&2
      return 1
    fi
    if [ "$path" = "CHANGES.md" ]; then
      if ! diff -u <(python3 "${SELF_DIR}/changes_index.py" render) "$artifact" >/dev/null 2>&1; then
        echo "[rebase-bot] refusing $artifact: CHANGES.md differs from the renderer" >&2
        return 1
      fi
    fi
    cp "$artifact" "$path" || return 1
    git add -- "$path" || return 1
  done < <(git diff --name-only --diff-filter=U)
  left="$(git diff --name-only --diff-filter=U)"
  if [ -n "$left" ]; then
    echo "[rebase-bot] resolution did not cover: $(printf '%s' "$left" | tr '\n' ' ')" >&2
    return 1
  fi
  return 0
}

echo "[rebase-bot] PR #$PR: $HEAD_REPO:$HEAD_BRANCH -> main (remote $REMOTE)"
run git fetch "$ORIGIN" main --quiet
# Fetching the PR's head is a WRITE into this checkout's object store, exactly where a runner can
# transiently fault ("insufficient permission for adding an object to repository database
# .git/objects", run 42354009408 on #1926). The fetch has no `set -e` behind it, so a bare failure
# used to slip past: the `git checkout -B` that follows then failed on a ref that never arrived and
# the actor cascade-failed onto a rebase of WHATEVER branch was last checked out (main) — a wrong-
# vehicle push that the squash-close re-check then caught only by accident. So a fetch fault is a
# LASTING stop, not a silent pass: retry once (a transient object-write clears), then refuse.
fetch_head() {
  local attempt out
  for attempt in 1 2 3; do
    out="$(git fetch "$REMOTE" "$HEAD_BRANCH" --quiet 2>&1)" && \
      git rev-parse --verify -q "refs/remotes/$REMOTE/$HEAD_BRANCH" >/dev/null 2>&1 && return 0
    echo "[rebase-bot] fetch of $REMOTE/$HEAD_BRANCH failed (attempt $attempt/3): $out" >&2
    sleep "${RETRY_SLEEP:-2}"
  done
  return 1
}
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: git fetch $REMOTE $HEAD_BRANCH --quiet (+ ref-verify)"
else
  if ! fetch_head; then
    # classify+skip with a NAMED error: the outer sweep counts this PR as failed and continues,
    # and the tree stays exactly where it started — never a bare fatal that aborts the sweep.
    comment "The rebase bot could not fetch \`$REMOTE/$HEAD_BRANCH\` into the runner's object store after 3 attempts (a git object-write/fetch failure). Nothing was pushed; the branch was left untouched and the sweep continued. <!-- $MARKER: $TODAY -->"
    echo "[rebase-bot] could not fetch $REMOTE/$HEAD_BRANCH after 3 attempts; giving up on this PR (issue #1952)" >&2
    exit 1
  fi
fi
run git checkout -B "$HEAD_BRANCH" "$REMOTE/$HEAD_BRANCH"
# The checkout is the point of no return: the rebase below operates on the CURRENT branch, so a
# checkout that did not land (the same silent-slip class as the fetch) must stop before any code
# moves on the wrong base. Verify the ref and the branch both exist, then leave HEAD on it.
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: git rev-parse --verify HEAD == $HEAD_BRANCH"
elif ! { git rev-parse --verify -q "refs/heads/$HEAD_BRANCH" >/dev/null 2>&1 \
  && [ "$(git rev-parse --abbrev-ref HEAD 2>/dev/null)" = "$HEAD_BRANCH" ]; }; then
  echo "[rebase-bot] checkout of $HEAD_BRANCH did not land; refusing to rebase a different branch" >&2
  abort_rebase
  exit 1
fi

# rerere replays its RECORDED resolution, which may be wrong or stale: resolve by hand instead.
if run git -c rerere.enabled=false rebase "$ORIGIN/main"; then
  OUTCOME="rebased cleanly onto \`main\`"
else
  echo "[rebase-bot] conflict: asking the agent to resolve it"
  git diff --name-only --diff-filter=U >"$LOG" 2>/dev/null || true
  # The rules are the preloaded `rebase-conflict` skill (issue #577); this prompt carries only the
  # facts of THIS conflict.
  {
    echo "Follow the preloaded skills rebase-conflict and bot-unattended. Resolve the conflict below."
    echo
    echo "Conflicted files:"; cat "$LOG"
    echo
    echo "The branch is rebasing onto ${ORIGIN}/main; HEAD is \`main\`, the replayed commit is the PR's own work."
    echo
    echo "Stage the resolution in /repo with git add when /repo is writable (the caller makes it writable for this leg). If it is not, write each resolved file to ${RESOLUTION_DIR}/<repo-relative-path> (create the directory), leave the tree unmerged, and list the paths you published. The caller verifies and installs only those artifacts: no markers, and for CHANGES.md byte equality with \`python3 scripts/changes_index.py render\`. Never run rebase --continue or push."
  } >"$PROMPT"
  if [ -n "$DRY" ]; then
    echo "[rebase-bot] DRY: <agent> <$(wc -l <"$PROMPT")-line conflict prompt"
    echo "[rebase-bot] DRY: $OWN_CMD MODE=agent / MODE=host around the leg; verified artifacts from $RESOLUTION_DIR"
  else
    # The leg runs as the image's non-root uid, which cannot write a runner-owned checkout.
    # Grant ownership for the leg and restore it on EVERY exit, including a failed leg: the
    # caller's `git add`/`rebase --continue` needs the invoking uid (issue #3258).
    agent_rc=0
    HERMES_LOG="$OWN_LOG" HERMES_LOG_SCRUBBED="$OWN_SCRUBBED" \
      bash -o pipefail -c "$OWN_CMD MODE=agent" || agent_rc=$?
    if [ "$agent_rc" -eq 0 ]; then
      bash -o pipefail -c "$AGENT_CMD" <"$PROMPT" || agent_rc=$?
    fi
    # Take the snapshot BEFORE the restore leg runs: that leg is also a scrubbed_run and would
    # otherwise replace hermes-run.scrubbed.log with its own chown output (issue #3258).
    if [ -f "$HERMES_LOG_SCRUBBED" ]; then
      cp -f "$HERMES_LOG_SCRUBBED" "$CONFLICT_LOG" || true
    fi
    restore_rc=0
    HERMES_LOG="$OWN_LOG" HERMES_LOG_SCRUBBED="$OWN_SCRUBBED" \
      bash -o pipefail -c "$OWN_CMD MODE=host" || restore_rc=$?
    if [ "$restore_rc" -ne 0 ]; then
      comment "The rebase bot could not restore the checkout to uid $(id -u) after the agent leg; the rebase was aborted and nothing was pushed. <!-- $MARKER: $TODAY -->"
      echo "[rebase-bot] ownership restore failed" >&2; abort_rebase; exit 1
    fi
    if [ "$agent_rc" -ne 0 ]; then
      comment "The rebase bot could not get the agent to resolve the conflict with \`main\` ($(failure_detail)); leaving it for a human. <!-- $MARKER: $TODAY -->"
      echo "[rebase-bot] agent failed" >&2; abort_rebase; exit 1
    fi
    if [ -d "$RESOLUTION_DIR" ]; then
      if ! install_resolution; then
        comment "The rebase bot refused an unverified conflict resolution ($(failure_detail)); nothing was pushed. <!-- $MARKER: $TODAY -->"
        echo "[rebase-bot] resolution verification failed" >&2
        rm -rf "$RESOLUTION_DIR"; abort_rebase; exit 1
      fi
      rm -rf "$RESOLUTION_DIR"
    fi
  fi
  CONTINUE_LOG="$(mktemp)"
  if [ -n "$DRY" ]; then
    echo "[rebase-bot] DRY: env GIT_EDITOR=true git -c rerere.enabled=false rebase --continue"
  elif ! env GIT_EDITOR=true git -c rerere.enabled=false rebase --continue >"$CONTINUE_LOG" 2>&1; then
    comment "The rebase bot's conflict resolution did not complete ($(failure_detail "$CONTINUE_LOG")); leaving it for a human. <!-- $MARKER: $TODAY -->"
    echo "[rebase-bot] rebase --continue failed" >&2; cat "$CONTINUE_LOG" >&2
    rm -f "$CONTINUE_LOG"; abort_rebase; exit 1
  fi
  rm -f "$CONTINUE_LOG"
  if grep -rIl '^<<<<<<< \|^>>>>>>> ' --exclude-dir=.git . >/dev/null 2>&1; then
    comment "The rebase bot stopped: conflict markers remain. Not pushed. <!-- $MARKER: $TODAY -->"
    echo "[rebase-bot] conflict markers remain" >&2; abort_rebase; exit 1
  fi
  OUTCOME="rebased onto \`main\` with \`$(wc -l <"$LOG")\` conflicted file(s) resolved by the agent"
fi

# The rebase moved code onto a new base: check the structure before publishing it. The full suite
# belongs to CI, which runs the moment the push lands; these are the checks a broken resolution
# fails (a recipe's TAB, a dead document, a stale rename).
echo "[rebase-bot] structural gates: $GATES"
GATE_RED=""
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: $GATES"
elif ! bash -o pipefail -c "$GATES"; then
  GATE_RED=1
  comment "The rebase bot rebased this branch onto \`main\` and the structural checks failed. The red is recorded. The rebase is still force-with-lease pushed to the pull-request head remote. <!-- $MARKER: $TODAY -->"
  echo "[rebase-bot] gates failed; recording the red and still publishing the rebase" >&2
fi

# A rebase that replays to an EMPTY diff is a FAILED rebase, not a success (issue #3404): the
# board-wide sweep once moved two PRs onto `main` with 0 commits / 0 files and reported both as
# rebased, and GitHub auto-closed the two vehicles. Measure the SAME base..ref counts before and
# after the replay and refuse the push when either post-rebase count is zero. The before ref is
# the just-fetched PR head (a remote-tracking ref, untouched by checkout/rebase), so no state has
# to be carried across the rebase. This gate stops the push — a red check is recorded by a gate
# that runs, but an empty PR has no check to record and no diff to land.
DIFF_GUARD_OUT=""
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: python3 $SELF_DIR/rebase_diff_guard.py check --base ${ORIGIN}/main --before refs/remotes/$REMOTE/$HEAD_BRANCH --after HEAD"
else
  if ! DIFF_GUARD_OUT="$(python3 "$SELF_DIR/rebase_diff_guard.py" check --base "$ORIGIN/main" --before "refs/remotes/$REMOTE/$HEAD_BRANCH" --after HEAD 2>&1)"; then
    echo "$DIFF_GUARD_OUT" >&2
    comment "$(printf 'The rebase bot rejected a collapsed diff (issue #3404):\n%s\nNothing was pushed; the branch is untouched. Resolve the PR on its existing vehicle — restore the dropped commits or close it with the main sha that already carries the change.\n<!-- %s: %s -->' "$DIFF_GUARD_OUT" "$MARKER" "$TODAY")" gave-up
    echo "[rebase-bot] empty-diff guard failed; refusing the force-push (issue #3404)" >&2
    exit 1
  fi
  echo "$DIFF_GUARD_OUT"
fi

# A rebase RE-AUTHORS the HEAD commit message (it replays each commit). `git rebase` can silently
# drop a claimed `closes #N` from the re-written message even when the diff is intact — and
# check-pr-closing reads the SQUASH TEXT (this repo merges with COMMIT_MESSAGES), so a drop turns
# the freshly-rebased PR RED at its new head with no file-level indication (the 4-PR close-drop,
# issue #1716: #1697/#1707/#1702 all reddened post-rebase while "patch-intact"). The structural
# gates above only compare CONTENT, they cannot see a message-level close dropping. So before the
# push, prove the rebased HEAD still carries the same adjacent close set as the LIVE body (fetched
# now, never assumed): a drop is a reportable red naming the #N, never a silent pass.
CLOSE_BODY="$(mktemp)"
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: gh api repos/$REPO/pulls/$PR --jq .body > CLOSE_BODY"
else
  gh api "repos/$REPO/pulls/$PR" --jq '.body // ""' >"$CLOSE_BODY" 2>/dev/null || {
    echo "[rebase-bot] could not read the live body for the close re-check" >&2; rm -f "$CLOSE_BODY"; exit 1
  }
fi
echo "[rebase-bot] squash-close re-check: base ${ORIGIN}/main rev HEAD body $HEAD_BRANCH (issue #1716)"
CLOSE_RED=""
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: python3 scripts/check_pr_closing.py check --base \"${ORIGIN}/main\" --head \"$HEAD_BRANCH\" --body-file CLOSE_BODY --rev HEAD --cwd ."
elif ! CLOSE_OUT="$(python3 "${SELF_DIR}/check_pr_closing.py" check --base "${ORIGIN}/main" --head "$HEAD_BRANCH" --body-file "$CLOSE_BODY" --rev HEAD --cwd . 2>&1)"; then
  echo "$CLOSE_OUT" >&2
  # The check's own evidence names the exact #N that would be dropped; carry it to the PR so the
  # lane (and a reader) sees the close that vanished, not a mute gate failure (issue #1716).
  # The drop is a recorded red. It does not withhold the force-with-lease push (issue #3388).
  CLOSE_EV=$(printf '%s\n' "$CLOSE_OUT" | awk '/ci:/{print}' | tr '\n' ' ' | cut -c1-600)
  CLOSE_RED=1
  comment "The rebase would drop a squash-close: the re-authored HEAD's adjacent-close set no longer matches the live body, so this PR would redden on \`check-pr-closing\` at its new head. ${CLOSE_EV:+${CLOSE_EV} }The red is recorded. The rebase is still force-with-lease pushed to the pull-request head remote. <!-- $MARKER: $TODAY -->"
  echo "[rebase-bot] squash-close re-check failed; recording the red and still publishing the rebase" >&2
fi
rm -f "$CLOSE_BODY"

# A PR can MERGE between the sweep's `--state open` decision and this push (issue #1733). The
# force-with-lease guards a moved branch TIP, not a closed/merged PR: a push onto a MERGED PR's
# branch is an incident-class action on a dead vehicle — no rebase-able branch exists, the push
# is discarded, and the merge state reads as a null-state trap. Re-read the LIVE API at the only
# moment that matters (right before the push) and hard-stop with a `gave-up` marker, branch
# untouched, if the PR is no longer open or is merged. The same close/merge re-read that the
# sweep did at decision time is NOT enough: the gap between decide and push is exactly the window
# a human merge fills.
if [ -n "$DRY" ]; then
  echo "[rebase-bot] DRY: gh pr view $PR --repo $REPO --json state,mergedAt --jq '(.state|ascii_downcase) + \"/\" + ((.mergedAt != null)|tostring)'"
else
  # The dead-vehicle re-read is authoritative at push time, but a TRANSIENT read fault (rc=1 / an
  # empty answer from a gh relay drop) is not evidence the PR merged — reddening the whole sweep on
  # one API hiccup teaches operators to ignore the red (the #1602/#1603 discipline). Bounded-retry
  # the read so a single glitch does not abort the run; a persistent unreadable state still fails
  # closed exactly as before.
  #
  # The field list is `--json state,mergedAt`, NEVER `state,merged` (issue #1965): `merged` is not a
  # field `gh pr view` exposes, so asking for it fails rc=1 with `Unknown JSON field: "merged"` on
  # EVERY call — a permanent argument error, indistinguishable from a transient relay drop when
  # stderr is discarded, so the retry ring burns 3 attempts and refuses an OPEN, unmerged PR. `state`
  # is the merged/closed/open vocabulary and `mergedAt != null` is the merged boolean; `state` comes
  # back UPPERCASE (`OPEN`), so lowercase it, or the `!= "open"` test below reds an open PR too.
  PR_LIVE=""
  PR_GH_RC=1
  LIVE_ERR="$(mktemp)"
  for _attempt in 1 2 3; do
    PR_LIVE="$(gh pr view "$PR" --repo "$REPO" --json state,mergedAt --jq '(.state|ascii_downcase) + "/" + ((.mergedAt != null)|tostring)' 2>"$LIVE_ERR")"; PR_GH_RC=$?
    if [ "$PR_GH_RC" = "0" ] && [ -n "$PR_LIVE" ]; then break; fi
    # Surface stderr so a mis-arg / auth / relay fault is NAMED in the run log, never masked (issue #1965).
    echo "[rebase-bot] live re-read of PR #$PR failed (attempt $_attempt/3 rc=$PR_GH_RC); retrying ($(tr -d '\n' <"$LIVE_ERR"))" >&2
    sleep "${RETRY_SLEEP:-2}"
  done
  PR_STATE="${PR_LIVE%/*}"; PR_MERGED="${PR_LIVE#*/}"
  if [ "$PR_GH_RC" != "0" ] || [ -z "$PR_LIVE" ]; then
    # A PR whose state cannot be read is NOT a go signal: refuse like every other fail-closed
    # re-read in this script (the sweep, the body, the gates). A push that cannot prove the
    # vehicle is open is a push on faith.
    comment "The rebase started but the PR's state could not be re-read on the live API before the force-push (gh pr view rc=$PR_GH_RC after 3 attempts; last error: $(tr -d '\n' <"$LIVE_ERR" 2>/dev/null)). Nothing was pushed; the vehicle may have merged while this run worked — refuse the dead-vehicle push. <!-- $MARKER: $TODAY -->"
    echo "[rebase-bot] could not re-read PR #$PR state at push time (rc=$PR_GH_RC after 3 attempts); refusing the force-push (issue #1733)" >&2; rm -f "$LIVE_ERR"; exit 1
  fi
  rm -f "$LIVE_ERR"
  if [ "$PR_STATE" != "open" ] || [ "$PR_MERGED" = "true" ]; then
    comment "The rebase started but PR #$PR is no longer open at push time (state=$PR_STATE merged=$PR_MERGED) — it may have merged while this run worked, and a force-push onto a merged PR's branch is a dead-vehicle push. Nothing was pushed; the branch is untouched. <!-- $MARKER: $TODAY -->"
    echo "[rebase-bot] PR #$PR is not open at push time (state=$PR_STATE merged=$PR_MERGED); refusing the force-push onto a dead vehicle (issue #1733)" >&2; exit 1
  fi
  echo "[rebase-bot] dead-vehicle re-check OK: PR #$PR open and unmerged at push time"
fi

run git push --force-with-lease "$REMOTE" "HEAD:$HEAD_BRANCH"
if [ -n "${GATE_RED:-}${CLOSE_RED:-}" ]; then
comment "$OUTCOME. A recorded red did not withhold the force-with-lease push to the pull-request head remote. Nothing was merged. <!-- $MARKER: $TODAY -->" rebased
else
comment "$OUTCOME. The structural checks (\`make -n ci-unit\`, \`make lint\`, \`make check-wiring\`) and the squash-close re-check (check-pr-closing against ${ORIGIN}/main and the live body) pass on the result; CI runs the full suite on this push. Nothing was merged. <!-- $MARKER: $TODAY -->" rebased
fi
echo "[rebase-bot] pushed $HEAD_BRANCH to $REMOTE"

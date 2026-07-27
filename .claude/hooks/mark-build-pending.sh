#!/usr/bin/env bash
# PostToolUse / matcher Edit|Write — build marker.
#
# If the touched file is code (.cs / .csproj), appends its path to .build-pending,
# one line per edit, so the Stop gate knows which projects the turn touched. Any
# other file → exit 0. This hook NEVER blocks (always exits 0) and costs ~nothing.
#
# .build-pending is a path log, not an empty flag: its *presence* still signals
# "the turn touched code", and the gate removes the whole file once green.
# Duplicates are fine here — the gate deduplicates when resolving projects.
#
# It also records .turn-task, the id of the task that was in progress during the turn.
# The record has to be written here, mid-turn, and not at the Stop: when the agent
# starts and finishes the same task within one turn, by the time the gate runs there is
# no task in progress left to observe, and the closure check and the per-task commit
# would be skipped entirely. Running on every edit — including the very edit that moves
# the task to in-progress — catches the id while it is still visible.
set -uo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
turn_task_file="$here/.turn-task"

# shellcheck source=lib-tasks.sh
. "$here/lib-tasks.sh" 2>/dev/null || true

input="$(cat)"
file_path="$(printf '%s' "$input" | jq -r '.tool_input.file_path // ""')"

case "$file_path" in
  *.cs|*.csproj) printf '%s\n' "$file_path" >> "$here/.build-pending" ;;
esac

# Record the turn's task, only once and only when there is one to record. Every failure
# is swallowed: this hook must never block the turn, whatever the state of the queue.
if [ ! -f "$turn_task_file" ]; then
  {
    queue="$(tasks_file)" || queue=""
    if [ -n "$queue" ]; then
      current="$(in_progress_task "$queue" 2>/dev/null)" || current=""
      [ -n "$current" ] && printf '%s' "$current" > "$turn_task_file"
    fi
  } 2>/dev/null || true
fi

exit 0

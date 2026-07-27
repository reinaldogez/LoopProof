#!/usr/bin/env bash
# PreToolUse / matcher Bash — non-leak guard.
#
# Blocks a `git commit` whenever the repository would leak IA/SDD artifacts:
# no versioned file may name .claude/, .specify/ or CLAUDE.md, cite those paths
# in its content, or carry SDD process markers in the staged diff.
#
# Reads the Bash command from stdin JSON (.tool_input.command). If it is not a
# `git commit`, exits 0 immediately. Otherwise runs three checks and blocks with
# exit 2 (which PreToolUse honors) on the first that finds something, printing to
# stderr which check failed and what it found.
#
# Empty-repo robustness (mandatory): an empty `git ls-files` and empty staged
# diff must not break the script. `xargs -r` skips the pipeline on empty input;
# `grep` returning 1 (no match) is treated as "clean", not as an error.
set -uo pipefail

input="$(cat)"
command="$(printf '%s' "$input" | jq -r '.tool_input.command // ""')"

# Not a commit → nothing to guard.
case "$command" in
  *"git commit"*) ;;
  *) exit 0 ;;
esac

leak=0

# Check 1: tracked file *names* must not reference the artifact paths.
hits1="$(git ls-files | grep -E 'CLAUDE\.md|\.specify|\.claude' || true)"
if [ -n "$hits1" ]; then
  echo "no-leak: CHECK 1 FAILED — tracked filenames reference IA/SDD paths:" >&2
  printf '%s\n' "$hits1" >&2
  leak=1
fi

# Check 2: tracked file *contents* must not cite the artifact paths.
# `git ls-files -z | xargs -r -0 grep` is a no-op on an empty repo.
hits2="$(git ls-files -z | xargs -r -0 grep -lE '\.claude|\.specify|CLAUDE\.md' 2>/dev/null || true)"
if [ -n "$hits2" ]; then
  echo "no-leak: CHECK 2 FAILED — tracked contents cite IA/SDD paths in these files:" >&2
  printf '%s\n' "$hits2" >&2
  leak=1
fi

# Check 3: the staged diff must not carry SDD process markers.
hits3="$(git diff --cached | grep -E 'plan §|service-spec §|naming §|spec §|research §|\(D[0-9]\)|\bT[0-9]{2}\b' || true)"
if [ -n "$hits3" ]; then
  echo "no-leak: CHECK 3 FAILED — staged diff carries SDD process markers:" >&2
  printf '%s\n' "$hits3" >&2
  leak=1
fi

if [ "$leak" -ne 0 ]; then
  echo "no-leak: commit blocked. Remove the offending references and retry." >&2
  exit 2
fi

exit 0

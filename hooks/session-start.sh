#!/usr/bin/env bash
# SessionStart hook: tells Claude where the repository stands, in three lines:
# branch (with upstream drift), last commit, pending files. Plain stdout on exit 0 is added
# to Claude's context. Outside a git repository it prints nothing.

in=$(cat)
# The session's working directory, from the hook input (JSON-escaped backslashes on Windows).
dir=$(printf '%s' "$in" | sed -nE 's/.*"cwd"[[:space:]]*:[[:space:]]*"(([^"\\]|\\.)*)".*/\1/p' | sed 's/\\\\/\//g')
[ -n "$dir" ] || dir=${CLAUDE_PROJECT_DIR:-.}
g() { git -C "$dir" "$@" 2>/dev/null; }

g rev-parse --is-inside-work-tree >/dev/null || exit 0

branch=$(g symbolic-ref --short -q HEAD) || branch="detached at $(g rev-parse --short HEAD)"
drift=
if up=$(g rev-parse --abbrev-ref --symbolic-full-name '@{upstream}'); then
    set -- $(g rev-list --left-right --count "HEAD...$up")
    ahead=${1:-0}; behind=${2:-0}
    if [ "$ahead" = 0 ] && [ "$behind" = 0 ]; then drift=", in sync with $up"
    else drift=", $ahead ahead and $behind behind $up"; fi
else
    drift=", no upstream"
fi
echo "Branch: $branch$drift"

if last=$(g log -1 --format='%h %s (%cr)'); then echo "Last commit: $last"
else echo "Last commit: none yet"; fi

# Pending files: porcelain status, at most five shown.
st=$(g -c core.quotepath=off status --porcelain=v1 --untracked-files=normal)
if [ -z "$st" ]; then
    echo "Pending: none"
else
    n=$(printf '%s\n' "$st" | wc -l | tr -d ' ')
    list=$(printf '%s\n' "$st" | head -5 | awk '{ xy = substr($0, 1, 2); gsub(/ /, "", xy); print xy " " substr($0, 4) }' | paste -sd ',' - | sed 's/,/, /g')
    [ "$n" -gt 5 ] && list="$list, ..."
    [ "$n" = 1 ] && word=file || word=files
    echo "Pending: $n $word ($list)"
fi
exit 0

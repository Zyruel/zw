#!/usr/bin/env bash
# SessionStart hook: tells Claude where the repository stands, in three lines:
# branch (with upstream drift), last commit, pending files. Then, only when something is wrong,
# one "Warning: ..." line for each of:
#   - core.hooksPath points to a folder that does not exist, or that has no pre-push (git would run
#     no hook, so the personal data check would not run);
#   - origin is an SSH remote and the SSH agent does not answer or holds no keys (a push would
#     fail or ask for a passphrase; D-014).
# Plain stdout on exit 0 is added to Claude's context. Outside a git repository it prints nothing.
# Whether bash itself is missing cannot be checked here: a script that needs bash cannot say it
# (A-017).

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

# --- Warnings (A-018, A-032) ------------------------------------------------------------------
# core.hooksPath: absolute, or relative to the root of the working tree (where git runs hooks).
hp=$(g config --type=path core.hooksPath)
if [ -n "$hp" ]; then
    case $hp in
    /*|[A-Za-z]:[/\\]*) hdir=$hp ;;
    *) hdir=$(g rev-parse --show-toplevel)/$hp ;;
    esac
    if [ ! -d "$hdir" ]; then
        echo "Warning: core.hooksPath is $hp, which does not exist: git runs no hook in this repository, so the pre-push check of personal data does not run."
    elif [ ! -f "$hdir/pre-push" ]; then
        echo "Warning: core.hooksPath is $hp, which has no pre-push: a push is not checked for personal data."
    fi
fi

# SSH remote: ask the agent the way git will, with the ssh-add next to core.sshCommand (the ssh of
# Windows talks to the agent of Windows), else the one in the PATH. ssh-add -l exits 0 with keys,
# 1 with none, 2 when it cannot reach an agent (OpenSSH). A cap of 3 s of the 10 of the hook.
url=$(g remote get-url --push origin)
if [[ $url == ssh://* || $url =~ ^[A-Za-z0-9._-]+@[A-Za-z0-9._-]+: ]]; then
    sshcmd=$(g config --type=path core.sshCommand)
    sshadd=
    if [ -n "$sshcmd" ]; then
        first=${sshcmd%% *}; first=${first//\\//}
        for cand in "${first%/*}/ssh-add.exe" "${first%/*}/ssh-add"; do
            [ -f "$cand" ] && { sshadd=$cand; break; }
        done
    fi
    [ -n "$sshadd" ] || sshadd=$(command -v ssh-add)
    if [ -n "$sshadd" ]; then
        if command -v timeout >/dev/null 2>&1; then timeout 3 "$sshadd" -l >/dev/null 2>&1; rc=$?
        else "$sshadd" -l >/dev/null 2>&1; rc=$?; fi
        case $rc in
        0) ;;
        1) echo "Warning: origin is an SSH remote and the SSH agent has no keys (ssh-add -l): a push will ask for a passphrase or fail." ;;
        2) echo "Warning: origin is an SSH remote and the SSH agent is not running or not reachable (ssh-add -l): a push will fail." ;;
        124) echo "Warning: origin is an SSH remote and the SSH agent did not answer in 3 s (ssh-add -l): a push may hang or fail." ;;
        *) echo "Warning: origin is an SSH remote and ssh-add -l failed (exit $rc): a push may fail." ;;
        esac
    fi
fi
exit 0

#!/usr/bin/env bash
# PreToolUse hook (Bash, PowerShell, Edit, Write, MultiEdit): the base guard of zw. It stops what
# must never happen in any project:
#   - git hooks skipped with --no-verify (or commit -n);
#   - force pushes (--force, -f, +refspec); --force-with-lease only on protected branches;
#   - pushes to a protected branch;
#   - recursive rm / Remove-Item on a variable (an empty variable deletes the wrong tree);
#   - any change to ZW_PROTECTED_BRANCHES in a settings file: only the user writes that line.
# And it gives Claude one notice per session, without blocking, when a code file of the project
# is about to change by Edit or Write and no prompt of the queue is in progress (D-028).
#
# Protected branches: the env variable ZW_PROTECTED_BRANCHES, a list separated by spaces or
# commas. Unset means "main"; set to an empty string means no protected branch. A project sets it
# in the "env" of its .claude/settings.json.
#
# A project adds its own rules with its own PreToolUse hook: Claude Code runs every matching hook
# and a block from any of them wins.
#
# Exit 2 blocks the call and the reason reaches Claude on stderr. Needs bash and GNU sed (Git Bash
# on Windows).

VAR=ZW_PROTECTED_BRANCHES

IFS= read -r -d '' in

block() {
    printf 'Blocked by the zw guard: %s\n' "$1" >&2
    [ -n "$cmd" ] && printf '(If the blocked text was only a string, in a grep or a message, rephrase it.)\n' >&2
    exit 2
}

# Everything below runs inside bash, without sed or subshells: on Windows every process costs
# tens of milliseconds, and this hook runs before every command and every edit.
shopt -u patsub_replacement 2>/dev/null

# jstr KEY: J = the first JSON string value of KEY, unescaped (\\ \" \n \t \r \/).
jstr() {
    local re="\"$1\"[[:space:]]*:[[:space:]]*\"(([^\"\\\\]|\\\\.)*)\""
    J=
    [[ $in =~ $re ]] || return 1
    J=${BASH_REMATCH[1]}
    J=${J//\\\\/$'\x01'}; J=${J//\\\"/\"}; J=${J//\\n/$'\n'}; J=${J//\\t/$'\t'}
    J=${J//\\r/}; J=${J//\\\//\/}; J=${J//$'\x01'/\\}
}

jstr tool_name; tool=$J
jstr cwd; dir=${J//\\//}
[ -n "$dir" ] || dir=$PWD

is_settings() { case ${1##*/} in settings.json|settings.local.json|managed-settings.json) return 0 ;; esac; return 1; }
# Settings files a command run from $dir can reach, that set the variable.
var_in_reach() {
    local f
    for f in "$dir/.claude/settings.json" "$dir/.claude/settings.local.json" \
             "${CLAUDE_PROJECT_DIR:-$dir}/.claude/settings.json" "${CLAUDE_PROJECT_DIR:-$dir}/.claude/settings.local.json" \
             "$HOME/.claude/settings.json"; do
        [ -f "$f" ] && grep -qF "$VAR" "$f" && return 0
    done
    return 1
}
m_var="changes $VAR in a settings file. Only the user writes that line: ask them to do it."

# --- Edit, Write, MultiEdit on a settings file ---------------------------------------------
# code_notice: a code file of the project is about to change while no prompt of its queue is in
# progress. Code changes only from a prompt (D-028 of zw), unless the user asked for that change
# now: so this is a notice to Claude, not a block, and it comes once per session.
code_notice() {
    local root=${CLAUDE_PROJECT_DIR:-$dir} f=$file l s mark
    root=${root//\\//}
    # /c/x (Git Bash) and C:/x (what Claude writes) are the same place.
    [[ $root =~ ^/([a-zA-Z])/ ]] && root=${BASH_REMATCH[1]}:${root:2}
    [[ $f =~ ^/([a-zA-Z])/ ]] && f=${BASH_REMATCH[1]}:${f:2}
    case ${file##*/} in
    *.py|*.sh|*.bash|*.zsh|*.ps1|*.psm1|*.psd1|*.bat|*.cmd|*.js|*.mjs|*.cjs|*.ts|*.tsx|*.jsx|\
    *.kt|*.kts|*.java|*.c|*.h|*.cc|*.cpp|*.cxx|*.hpp|*.hlsl|*.cs|*.gd|*.gdshader|*.lua|*.go|\
    *.rs|*.rb|*.php|*.swift|*.sql|*.html|*.htm|*.css|*.scss|*.vue|*.svelte) ;;
    *) return ;;
    esac
    shopt -s nocasematch
    [[ $f == "$root"/* ]] || { shopt -u nocasematch; return; }
    shopt -u nocasematch
    [ -d "$root/docs/prompt" ] || return
    for f in "$root"/docs/prompt/[0-9]*.md; do
        [ -f "$f" ] || continue
        { read -r l; read -r l; } < "$f"
        [[ $l == *"in corso"* || $l == *"in progress"* ]] && return
    done
    jstr session_id; s=$J
    mark=${CLAUDE_PLUGIN_DATA:-${TMPDIR:-/tmp}}/code-notice-${s:-none}
    [ -e "$mark" ] && return
    [ -d "${mark%/*}" ] || mkdir -p "${mark%/*}" 2>/dev/null
    : > "$mark" 2>/dev/null
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' \
        "zw notice: you are about to change a code file (${file//\"/\'}) and no prompt in docs/prompt/ is in progress. In this project code changes only from a prompt, run by another session (D-028 of zw): unless the user asked for this change now, stop, tell them, and offer to write the prompt with the brief skill. If they did ask, go on. This notice comes once per session."
}

case $tool in
Edit|Write|MultiEdit)
    jstr file_path; file=${J//\\//}
    code_notice
    is_settings "$file" || exit 0
    [[ $in == *"$VAR"* ]] && block "$m_var"
    [ -f "$file" ] && grep -qF "$VAR" "$file" || exit 0
    [ "$tool" = Edit ] || block "$m_var"
    # Edit: blocked when a place the replaced text occurs overlaps a line that names the
    # variable (even `""` -> `"main"` on that line). Offsets are taken without CRs.
    F=$(<"$file"); F=${F//$'\r'/}
    jstr old_string; O=${J//$'\r'/}
    [ -n "$O" ] || exit 0
    ranges=(); off=0
    while IFS= read -r l || [ -n "$l" ]; do
        [[ $l == *"$VAR"* ]] && ranges+=("$off $((off + ${#l}))")
        off=$((off + ${#l} + 1))
    done <<< "$F"
    rest=$F; base=0
    while [[ $rest == *"$O"* ]]; do
        pre=${rest%%"$O"*}; s=$((base + ${#pre})); e=$((s + ${#O}))
        for r in "${ranges[@]}"; do
            set -- $r
            [ $s -lt "$2" ] && [ $e -gt "$1" ] && block "$m_var"
        done
        base=$e; rest=${rest:$((${#pre} + ${#O}))}
    done
    exit 0 ;;
Bash|PowerShell) ;;
*) exit 0 ;;
esac

# --- Commands ---------------------------------------------------------------------------------
jstr command; cmd=$J
[ -n "$cmd" ] || exit 0
shopt -s nocasematch

if [ "${!VAR+set}" = set ]; then protected=${!VAR}; else protected=main; fi
protected=" ${protected//,/ } "

# One simple command per line: split on newlines, ; && || | & ( ) { }.
segments=$cmd
for s in '&&' '||' ';' '|' '&' '(' ')' '{' '}'; do segments=${segments//"$s"/$'\n'}; done

writes=0       # some segment writes files (for the settings checks below)
while IFS= read -r seg; do
    seg=${seg//[\"\']/}
    read -ra t <<< "$seg"
    # Skip VAR=value prefixes and wrappers.
    while [ ${#t[@]} -gt 0 ] && [[ ${t[0]} =~ ^([A-Za-z_][A-Za-z0-9_]*=.*|sudo|command|env|exec|time|nohup|!)$ ]]; do t=("${t[@]:1}"); done
    [ ${#t[@]} -gt 0 ] || continue
    c0=${t[0]##*/}; c0=${c0%.exe}

    case $c0 in
    git)
        # Global options, then the subcommand.
        i=1; gdir=$dir
        while [ $i -lt ${#t[@]} ]; do
            case ${t[i]} in
            -C) i=$((i+1)); p=${t[i]//\\//}
                case $p in /*|[A-Za-z]:/*) gdir=$p ;; *) gdir=$gdir/$p ;; esac ;;
            -c|--git-dir|--work-tree|--namespace) i=$((i+1)) ;;
            -*) ;;
            *) break ;;
            esac
            i=$((i+1))
        done
        sub=${t[i]}; args=("${t[@]:i+1}")
        for a in "${args[@]}"; do
            [ "$a" = --no-verify ] && block "uses --no-verify. Git hooks are not skipped: fix what they report."
        done
        if [ "$sub" = commit ]; then
            for a in "${args[@]}"; do
                # -n among short flags, before one that takes a value (-m, -F, -C, -c, -t)
                [[ $a =~ ^-[a-zA-Z]+$ && ${a%%[mFCct]*} == *n* ]] && block "uses commit -n (--no-verify). Git hooks are not skipped: fix what they report."
            done
        fi
        case $sub in checkout|restore|rm|mv) writes=1 ;; esac
        [ "$sub" = push ] || continue

        refs=(); remote=; all=0; tags=0; n=0; lease=0
        j=0
        while [ $j -lt ${#args[@]} ]; do
            a=${args[j]}
            case $a in
            --force|--force=*) block "forces a push. History on the remote is not rewritten: ask the user." ;;
            --force-with-lease*|--force-if-includes) lease=1 ;;
            --all|--mirror|--branches) all=1 ;;
            --tags) tags=1 ;;
            -o|--push-option|--repo|--receive-pack|--exec) j=$((j+1)) ;;
            --*) ;;
            -*) [[ ${a:1} == *f* ]] && block "forces a push. History on the remote is not rewritten: ask the user." ;;
            *)  if [ $n = 0 ]; then remote=$a; else refs+=("$a"); fi; n=$((n+1)) ;;
            esac
            j=$((j+1))
        done
        for r in "${refs[@]}"; do
            [[ $r == +* ]] && block "forces a push (+$r). History on the remote is not rewritten: ask the user."
        done
        [ -z "${protected// /}" ] && continue
        [ $all = 1 ] && block "pushes every branch, protected ones included ($VAR:${protected% })."
        current=$(git -C "$gdir" symbolic-ref --short -q HEAD 2>/dev/null)
        [ ${#refs[@]} = 0 ] && [ $tags = 0 ] && refs=(HEAD)
        for r in "${refs[@]}"; do
            dst=${r#+}; [[ $dst == *:* ]] && dst=${dst##*:}
            dst=${dst#refs/heads/}
            [ "$dst" = HEAD ] && dst=$current
            [ -n "$dst" ] && [[ $protected == *" $dst "* ]] && [ $lease = 1 ] && block "forces a push to the protected branch $dst (--force-with-lease, $VAR:${protected% }). History on a protected branch is not rewritten: ask the user."
            [ -n "$dst" ] && [[ $protected == *" $dst "* ]] && block "pushes to the protected branch $dst ($VAR:${protected% }). It is updated another way (a pull request, or by the user)."
        done
        ;;
    rm|remove-item|ri|del|erase|rd|rmdir)
        rec=0; var=0
        for a in "${t[@]:1}"; do
            # -r, -rf, -Rfv (bash short flags); --recursive; -r ... -Recurse (PowerShell prefixes)
            [[ $a =~ ^-[a-zA-Z]{1,3}$ && $a == *r* ]] && rec=1
            [[ $a =~ ^--recursive$|^-r(e(c(u(r(s(e)?)?)?)?)?)?$ ]] && rec=1
            [[ $a == *'$'* && ! $a =~ ^\$(true|false|null)$ ]] && var=1
        done
        [ $rec = 1 ] && [ $var = 1 ] && block "deletes recursively a path built from a variable: if it is empty or wrong, the wrong tree goes. Write the path in full."
        writes=1 ;;
    mv|cp|move|copy|ren|rename|tee|truncate|dd|install|move-item|copy-item|rename-item|set-content|add-content|clear-content|out-file|new-item|ni|sc|ac|python|python3|py|node|perl|ruby|pwsh|powershell)
        writes=1 ;;
    sed) for a in "${t[@]:1}"; do [[ $a == -i* || $a == --in-place* ]] && writes=1; done ;;
    esac
done <<< "$segments"

# The settings checks matter only for a command that names the variable or a settings file.
names_var=0; names_settings=0
[[ $cmd == *"$VAR"* ]] && names_var=1
[[ $cmd =~ settings(\.local)?\.json ]] && names_settings=1
[ $names_var = 1 ] || [ $names_settings = 1 ] || exit 0
# A redirection to a real file (not /dev/null, $null, NUL, &1) also writes.
rest=$cmd; re='>>?[[:space:]]*([^[:space:]&|;>]+)'
while [ $writes = 0 ] && [[ $rest =~ $re ]]; do
    case ${BASH_REMATCH[1]} in /dev/null|'$null'|nul) ;; *) writes=1 ;; esac
    rest=${rest#*"${BASH_REMATCH[0]}"}
done
[ $writes = 1 ] || exit 0
[ $names_var = 1 ] && block "$m_var"
var_in_reach && block "$m_var"
exit 0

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
# What counts as a change to a settings file in a command: its target is a settings file (a
# redirection, tee, sed -i, the destination of cp, a file that mv, rm or git touches, Set-Content
# and the like), or the command runs code written in line (python -c, a heredoc to an interpreter)
# that names the variable, or names a settings file as a path and contains a write. A command that
# only reads a settings file, or writes somewhere else, passes. Code in line cannot be told apart
# from a real write by what it writes to, so one that names a settings path and writes anything is
# stopped: read the file with Read, or put the script in a file and run that.
#
# Commands are split into simple commands without regard for what is inside quotes only when the
# quotes do not balance; otherwise a separator inside '...' or "..." does not split (a substitution
# $( ) or backtick inside "..." still does, it runs).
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
m_cmd="$m_var If the command only reads a settings file, read it with Read, or put the script in a file and run that: a command with code written in line that names a settings file cannot be told from one that rewrites it."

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

# split_naive TEXT: appends to SEGS one simple command per element, splitting on newlines and on
# ; && || | & ( ) { } with no regard for quotes. Used for heredoc bodies, and for the whole command
# when its quotes or heredocs do not balance: a block that is too wide, never one that is missed.
split_naive() {
    local s t=$1 line
    for s in '&&' '||' ';' '|' '&' '(' ')' '{' '}'; do t=${t//"$s"/$'\n'}; done
    while IFS= read -r line; do SEGS+=("$line"); done <<< "$t"
}

# split_commands: SEGS = the simple commands of $cmd. Nothing inside '...' splits; inside "..." only
# a $( ) or backtick substitution does (it runs); a backslash (a backtick in PowerShell) escapes the
# next character; backslash-newline joins lines. The body of a heredoc is split by split_naive, so
# an apostrophe in its prose does not swallow the commands after it.
split_commands() {
    SEGS=()
    local s=$cmd n=${#cmd} i=0 c nx m=N cur= esc='\' sp=0 w tail pre t body bad=0
    local -a stk=() pc=() here=()
    [ "$tool" = PowerShell ] && esc='`'
    while [ $i -lt $n ]; do
        c=${s:i:1}; nx=${s:i+1:1}
        case $m in
        S) cur+=$c; [ "$c" = "'" ] && m=N ;;
        D)
            if [ "$c" = "$esc" ]; then cur+=$c$nx; i=$((i+1))
            elif [ "$c" = '"' ]; then cur+=$c; m=N
            elif [ "$c" = '$' ] && [ "$nx" = '(' ]; then
                cur+=$c; SEGS+=("$cur"); cur=; i=$((i+1))
                stk[sp]=D; pc[sp]=0; sp=$((sp+1)); m=N
            elif [ "$c" = '`' ]; then
                SEGS+=("$cur"); cur=; stk[sp]=B; pc[sp]=0; sp=$((sp+1)); m=N
            else cur+=$c
            fi ;;
        N)
            case $c in
            "'") cur+=$c; m=S ;;
            '"') cur+=$c; m=D ;;
            "$esc")
                if [ "$nx" = $'\n' ]; then cur+=' '; else cur+=$c$nx; fi
                i=$((i+1)) ;;
            '`')
                SEGS+=("$cur"); cur=
                if [ $sp -gt 0 ] && [ "${stk[sp-1]}" = B ]; then sp=$((sp-1)); m=D; fi ;;
            '<')
                if [ "$nx" = '<' ] && [ "${s:i+2:1}" != '<' ] \
                   && [[ ${s:i} =~ ^\<\<-?[[:space:]]*[\'\"]?([A-Za-z_][A-Za-z0-9_.-]*)[\'\"]? ]]; then
                    here+=("${BASH_REMATCH[1]}"); cur+=${BASH_REMATCH[0]}; i=$((i+${#BASH_REMATCH[0]}-1))
                else
                    cur+=$c
                fi ;;
            $'\n')
                SEGS+=("$cur"); cur=
                for w in "${here[@]}"; do
                    tail=$'\n'${s:i+1}$'\n'; t=$'\n'$w$'\n'
                    if [[ $tail == *"$t"* ]]; then
                        pre=${tail%%"$t"*}; body=${pre:1}
                        split_naive "$body"
                        i=$((i + ${#pre} + ${#w} + 1))
                    else
                        bad=1
                    fi
                done
                here=() ;;
            ';'|'|'|'&'|'{'|'}') SEGS+=("$cur"); cur= ;;
            '(')
                [ $sp -gt 0 ] && pc[sp-1]=$((pc[sp-1]+1))
                SEGS+=("$cur"); cur= ;;
            ')')
                SEGS+=("$cur"); cur=
                if [ $sp -gt 0 ] && [ "${stk[sp-1]}" = D ]; then
                    if [ "${pc[sp-1]}" = 0 ]; then sp=$((sp-1)); m=D; else pc[sp-1]=$((pc[sp-1]-1)); fi
                fi ;;
            *) cur+=$c ;;
            esac ;;
        esac
        i=$((i+1))
    done
    SEGS+=("$cur")
    if [ $m != N ] || [ $sp != 0 ] || [ ${#here[@]} != 0 ] || [ $bad = 1 ]; then
        SEGS=(); split_naive "$cmd"
    fi
}
# Only a command with a quote, a backtick or a heredoc needs the careful split.
if [[ $cmd == *[\'\"\`\\]* || $cmd == *'<<'* ]]; then split_commands; else SEGS=(); split_naive "$cmd"; fi

names_var=0; names_settings=0
[[ $cmd == *"$VAR"* ]] && names_var=1
[[ $cmd =~ settings(\.local)?\.json ]] && names_settings=1

# tok_is_settings TOKEN: a path whose last part is a settings file (either slash). When the command
# names the variable, a target that is a shell variable or a substitution could be one too.
tok_is_settings() {
    local x=${1//\\//}
    x=${x%%[\);,]*}; x=${x#of=}
    is_settings "$x" && return 0
    [ $names_var = 1 ] && [[ $x == *'$'* || $x == *'`'* ]]
}
# any_settings: some argument of the command in t[] is such a path.
any_settings() { local a; for a in "${t[@]:1}"; do tok_is_settings "$a" && return 0; done; return 1; }
# dest_is_settings: the destination of cp (the last argument, or the one after -Destination / -t).
dest_is_settings() {
    local a d= take=0
    for a in "${t[@]:1}"; do
        if [ $take = 1 ]; then d=$a; take=0; continue; fi
        case $a in
        -destination|-t|--target-directory) take=1 ;;
        --target-directory=*) d=${a#*=} ;;
        -*) ;;
        *) d=$a ;;
        esac
    done
    [ -n "$d" ] && tok_is_settings "$d"
}

hit=0          # something in the command changes a settings file (see the header)
interp=0       # an interpreter runs, so there may be code written in line
for seg in "${SEGS[@]}"; do
    seg=${seg//$'\n'/ }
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
        case $sub in checkout|restore|rm|mv) any_settings && hit=1 ;; esac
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
        any_settings && hit=1 ;;
    mv|move|move-item|ren|rename|rename-item)
        any_settings && hit=1 ;;
    cp|copy|copy-item|install)
        dest_is_settings && hit=1 ;;
    tee|truncate|dd|set-content|add-content|clear-content|out-file|new-item|ni|sc|ac)
        any_settings && hit=1 ;;
    sed)
        for a in "${t[@]:1}"; do
            if [[ $a == --in-place* || $a =~ ^-[a-zA-Z]*i ]]; then any_settings && hit=1; break; fi
        done ;;
    perl|ruby)
        interp=1
        for a in "${t[@]:1}"; do
            [[ $a =~ ^-[a-zA-Z]*i ]] && { any_settings && hit=1; break; }
        done ;;
    python|python3|py|node|pwsh|powershell) interp=1 ;;
    esac
done

# The rest matters only for a command that names the variable or a settings file.
[ $names_var = 1 ] || [ $names_settings = 1 ] || exit 0

# A redirection whose target is a settings file (not /dev/null, $null, NUL, &1 and the like).
if [ $names_settings = 1 ] || [ $names_var = 1 ]; then
    rest=$cmd; re='(^|[^->=])>>?[[:space:]]*([^[:space:]&|;>]+)'
    while [ $hit = 0 ] && [[ $rest =~ $re ]]; do
        x=${BASH_REMATCH[2]//[\'\"]/}
        case $x in /dev/null|'$null'|nul) ;; *) tok_is_settings "$x" && hit=1 ;; esac
        rest=${rest#*"${BASH_REMATCH[0]}"}
    done
fi

# Code written in line (python -c, a heredoc to an interpreter): it may write anywhere, so one that
# names the variable is stopped, and one that names a settings file as a path and writes is too.
if [ $hit = 0 ] && [ $interp = 1 ]; then
    if [ $names_var = 1 ]; then
        hit=1
    elif [ $names_settings = 1 ]; then
        # A settings file named as a path: a string that is only a path, or a path with a directory
        # (the closing quote may be escaped, as in node -e "...\"x/settings.json\"...").
        IFS= read -r re_path <<'RE'
['"][^'" ]*settings(\.local)?\.json\\*['"]|['"][^'"]*[/\\][^'"/\\]*settings(\.local)?\.json\\*['"]
RE
        # A write: a file opened to write, write(), dump(), shutil, os.replace and the like, Node's fs
        # writers, PowerShell's writers, a shell redirection or command run from the code.
        IFS= read -r re_write <<'RE'
open\([^)]*,[[:space:]]*(mode[[:space:]]*=[[:space:]]*)?['"][rbtU]*[wax+]|mode[[:space:]]*=[[:space:]]*['"][^'"]*[wax+]|\.write[a-z_]*\(|write_text|write_bytes|\.dump\(|shutil\.|os\.(replace|rename|remove|unlink|truncate|system|popen)|subprocess|\.(unlink|rename)\(|writeFile|appendFile|writeSync|createWriteStream|renameSync|unlinkSync|copyFile|File\.(write|open)|(Set|Add|Clear)-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item|WriteAll|File\]::Write|[^->=]>>?[[:space:]]*[^[:space:]&|;>]
RE
        [[ $cmd =~ $re_path ]] && [[ $cmd =~ $re_write ]] && hit=1
    fi
fi

[ $hit = 1 ] || exit 0
[ $names_var = 1 ] && block "$m_cmd"
var_in_reach && block "$m_cmd"
exit 0

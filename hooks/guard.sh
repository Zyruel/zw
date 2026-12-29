#!/usr/bin/env bash
# PreToolUse hook (Bash, PowerShell, Edit, Write, MultiEdit): the base guard of zw. It stops what
# must never happen in any project:
#   - git hooks skipped with --no-verify (or commit -n);
#   - force pushes (--force, -f, +refspec); --force-with-lease only on protected branches;
#   - pushes to a protected branch;
#   - recursive rm / Remove-Item on a variable (an empty variable deletes the wrong tree);
#   - any change to ZW_PROTECTED_BRANCHES in a settings file, or to zw.protectedBranches in a git
#     config file: only the user writes that line.
# And it gives Claude one notice per session, without blocking, when a code file of the project
# is about to change by Edit or Write and no prompt of the queue is in progress (D-028).
#
# Protected branches, for the repository a push runs in: zw.protectedBranches in that
# repository's own git config (git config --local, includes ignored), if it is set; otherwise the
# env variable ZW_PROTECTED_BRANCHES, which a project sets in the "env" of its
# .claude/settings.json; otherwise "main". Both are a list separated by spaces or commas; an empty
# value means no protected branch. So a nested repository (a private locale/) can push its main
# while the project's main stays protected: the user runs
#     git -C locale config zw.protectedBranches ""      ('""' in Windows PowerShell 5.1)
# The repository of a push follows git -C and, in a command without subshells, pipes or groups,
# a cd before it; otherwise the push counts as protected if any directory it may run in protects
# the branch. A push of the current branch from a repository that cannot be known (git -C $R, a
# cd to a variable or to a directory not there) is stopped while some branch is protected.
#
# What counts as a change to a settings file in a command: its target is a settings file (a
# redirection, tee, sed -i, the destination of cp, a file that mv, rm or git touches, Set-Content
# and the like), or the command runs code written in line (python -c, a heredoc to an interpreter)
# that names the variable, or names a settings file as a path and contains a write. The same for a
# git config file and the key; a command that names the key and writes to a target it cannot know
# (a variable, a substitution) is stopped too. A command that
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
KEY=zw.protectedBranches
KEYN=protectedbranches    # the key's name in lower case: git config keys ignore case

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
# A git configuration file: .git/config, config.worktree, a module's or worktree's config,
# ~/.gitconfig, ~/.config/git/config.
is_gitcfg() {
    local x="/${1//\\//}"
    x=${x,,}
    case $x in */.gitconfig|*.git/config|*.git/config.worktree|*.git/worktrees/*/config*|*.git/modules/*/config|*/git/config) return 0 ;; esac
    return 1
}
m_key="changes $KEY in a git config file. Only the user writes it (git config): ask them to do it. To read it: git config --get $KEY."
m_var="changes $VAR in a settings file. Only the user writes that line: ask them to do it."
m_cmd="$m_var If the command only reads a settings file, read it with Read, or put the script in a file and run that: a command with code written in line that names a settings file cannot be told from one that rewrites it."

# --- Edit, Write, MultiEdit on a settings file ---------------------------------------------
# in_progress FILE: the prompt's header line says it is in progress.
in_progress() {
    local l
    [ -f "$1" ] || return 1
    { read -r l; read -r l; } < "$1"
    [[ $l == *"in corso"* || $l == *"in progress"* ]]
}
# code_notice: a code file of the project is about to change while no prompt of its queues is in
# progress. Code changes only from a prompt (D-028 of zw), unless the user asked for that change
# now: so this is a notice to Claude, not a block, and it comes once per session.
code_notice() {
    local root=${CLAUDE_PROJECT_DIR:-$dir} f=$file s mark q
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
    jstr session_id; s=$J
    mark=${CLAUDE_PLUGIN_DATA:-${TMPDIR:-/tmp}}/code-notice-${s:-none}
    [ -e "$mark" ] && return
    # The queues (D-045 of -z-w): docs/prompt/ and docs/<area>/prompt/, under any folder. Those of
    # the root's docs/ are read first, without a process; the others are asked to git (tracked and
    # new files, not the ignored ones) only if none of those has a prompt in progress.
    q=0
    for f in "$root"/docs/prompt "$root"/docs/*/prompt; do [ -d "$f" ] && q=1; done
    for f in "$root"/docs/prompt/[0-9]*.md "$root"/docs/*/prompt/[0-9]*.md; do
        in_progress "$f" && return
    done
    while IFS= read -r -d '' f; do
        [ -f "$root/$f" ] || continue
        q=1
        case ${f##*/} in [0-9]*) in_progress "$root/$f" && return ;; esac
    done < <(git -C "$root" ls-files -co --exclude-standard -z -- ':(glob)**/docs/prompt/*.md' ':(glob)**/docs/*/prompt/*.md' 2>/dev/null)
    [ -d "${mark%/*}" ] || mkdir -p "${mark%/*}" 2>/dev/null
    # Marked without a queue too: git is not asked again at every edit of the session.
    : > "$mark" 2>/dev/null
    [ $q = 1 ] || return
    printf '{"hookSpecificOutput":{"hookEventName":"PreToolUse","additionalContext":"%s"}}\n' \
        "zw notice: you are about to change a code file (${file//\"/\'}) and no prompt of the queue (docs/prompt/ or docs/<area>/prompt/, under any folder) is in progress. In this project code changes only from a prompt, run by another session (D-028 of zw): unless the user asked for this change now, stop, tell them, and offer to write the prompt with the brief skill. If they did ask, go on. This notice comes once per session."
}

case $tool in
Edit|Write|MultiEdit)
    jstr file_path; file=${J//\\//}
    code_notice
    if is_gitcfg "$file"; then
        [[ ${in,,} == *"$KEYN"* ]] && block "$m_key"
        [ -f "$file" ] && grep -qiF "$KEYN" "$file" && block "$m_key"
        exit 0
    fi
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

if [ "${!VAR+set}" = set ]; then envprot=${!VAR}; envsrc=$VAR; else envprot=main; envsrc="default of $VAR"; fi
# prot_for DIR: P = the protected branches of the repository at DIR, as " a b ", and PS where they
# come from: the repository's own zw.protectedBranches, else the variable. DIR "?" is not known.
prot_for() {
    local v
    if [ "$1" != '?' ] && v=$(git -C "$1" config --local --no-includes --get "$KEY" 2>/dev/null); then
        P=$v; PS="$KEY of $1"
    else
        P=$envprot; PS=$envsrc
    fi
    P=${P//$'\t'/ }; P=" ${P//,/ } "
}
# resolve BASE PATH: R = PATH seen from the directory BASE; "?" when it cannot be known (a
# variable, a substitution, cd -, a base not known).
resolve() {
    local p=${2//\\//}
    case $p in
    '?'|-|*'$'*|*'`'*|*'%'*) R='?' ;;
    '~') R=$HOME ;;
    '~/'*) R=$HOME/${p:2} ;;
    /*|[A-Za-z]:/*) R=$p ;;
    *) if [ "$1" = '?' ]; then R='?'; else R=$1/$p; fi ;;
    esac
}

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
# an apostrophe in its prose does not swallow the commands after it. The & of a redirection (2>&1,
# &>) does not split. A cd whose effect on the commands after it cannot be followed (see endseg)
# sets FLAT=0.
split_commands() {
    SEGS=()
    local s=$cmd n=${#cmd} i=0 c nx m=N cur= esc='\' sp=0 w tail pre t body bad=0 depth=0 prevsep=start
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
                cur+=$c; endseg '$('; i=$((i+1)); depth=$((depth+1))
                stk[sp]=D; pc[sp]=0; sp=$((sp+1)); m=N
            elif [ "$c" = '`' ]; then
                endseg '`'; depth=$((depth+1)); stk[sp]=B; pc[sp]=0; sp=$((sp+1)); m=N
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
                endseg '`'
                if [ $sp -gt 0 ] && [ "${stk[sp-1]}" = B ]; then sp=$((sp-1)); m=D; depth=$((depth-1)); fi ;;
            '<')
                if [ "$nx" = '<' ] && [ "${s:i+2:1}" != '<' ] \
                   && [[ ${s:i} =~ ^\<\<-?[[:space:]]*[\'\"]?([A-Za-z_][A-Za-z0-9_.-]*)[\'\"]? ]]; then
                    here+=("${BASH_REMATCH[1]}"); cur+=${BASH_REMATCH[0]}; i=$((i+${#BASH_REMATCH[0]}-1))
                else
                    cur+=$c
                fi ;;
            $'\n')
                endseg nl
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
            ';') endseg ';' ;;
            '&')
                if [ "$nx" = '&' ]; then endseg '&&'; i=$((i+1))
                elif [ "$nx" = '>' ] || [ "${s:i-1:1}" = '>' ]; then cur+=$c
                else endseg '&'
                fi ;;
            '|')
                if [ "$nx" = '|' ]; then endseg '||'; i=$((i+1)); else endseg '|'; fi ;;
            '{') endseg '{'; depth=$((depth+1)) ;;
            '}') endseg '}'; [ $depth -gt 0 ] && depth=$((depth-1)) ;;
            '(')
                [ $sp -gt 0 ] && pc[sp-1]=$((pc[sp-1]+1))
                endseg '('; depth=$((depth+1)) ;;
            ')')
                endseg ')'; [ $depth -gt 0 ] && depth=$((depth-1))
                if [ $sp -gt 0 ] && [ "${stk[sp-1]}" = D ]; then
                    if [ "${pc[sp-1]}" = 0 ]; then sp=$((sp-1)); m=D; else pc[sp-1]=$((pc[sp-1]-1)); fi
                fi ;;
            *) cur+=$c ;;
            esac ;;
        esac
        i=$((i+1))
    done
    endseg end
    if [ $m != N ] || [ $sp != 0 ] || [ ${#here[@]} != 0 ] || [ $bad = 1 ]; then
        SEGS=(); split_naive "$cmd"; FLAT=0
    fi
}
# endseg SEP: cur is a whole simple command, ended by SEP; prevsep ended the one before. A cd holds
# for the commands after it when it runs in the shell itself (outside any subshell, group,
# substitution or pipe) and they run after it only if it ran: before it the start, ; a newline or
# &&; after it &&, ; a newline or the end, but not && before and ; after (a && cd x; git push
# runs the push where it was when a fails). Any other cd sets FLAT=0.
endseg() {
    local x=${cur#"${cur%%[![:space:]]*}"}
    if [[ $x =~ ^(cd|chdir|set-location|sl|pushd|push-location|popd|pop-location)([[:space:]]|$) ]]; then
        case $depth:$prevsep:$1 in
        0:start:'&&'|0:start:';'|0:start:nl|0:start:end) ;;
        0:';':'&&'|0:';':';'|0:';':nl|0:';':end) ;;
        0:nl:'&&'|0:nl:';'|0:nl:nl|0:nl:end) ;;
        0:'&&':'&&'|0:'&&':end) ;;
        *) FLAT=0 ;;
        esac
    fi
    SEGS+=("$cur"); cur=; prevsep=$1
}
# FLAT: every cd in the command holds for the commands after it (see endseg).
FLAT=1
# Only a command with a quote, a backtick, a heredoc or a cd needs the careful split.
if [[ $cmd == *[\'\"\`\\]* || $cmd == *'<<'* \
      || $cmd =~ (^|[^[:alnum:]_.-])(cd|chdir|set-location|sl|pushd|push-location|popd|pop-location)([[:space:]]|$) ]]; then
    split_commands
else
    SEGS=(); split_naive "$cmd"
fi

names_var=0; names_settings=0; names_key=0; names_gitcfg=0
[[ $cmd == *"$VAR"* ]] && names_var=1
[[ $cmd =~ settings(\.local)?\.json ]] && names_settings=1
[[ $cmd == *"$KEYN"* ]] && names_key=1        # nocasematch: any case
# A git config file, or a directory that holds one (cd .git && ... > config).
[[ $cmd =~ git[/\\]config|\.gitconfig|[./\\]git([/\\[:space:]\"\']|$) ]] && names_gitcfg=1

GT=()   # git config files the command writes (see tok_is_settings)
# tok_is_settings TOKEN: a path whose last part is a settings file (either slash). When the command
# names the variable, a target that is a shell variable or a substitution could be one too. A
# target that is a git config file goes in GT.
tok_is_settings() {
    local x=${1//\\//}
    x=${x%%[\);,]*}; x=${x#of=}
    local d
    is_gitcfg "$x" && GT+=("$x")
    # A target not known (a variable, a substitution) in a command that names the key may be a
    # git config file; a relative one may be one seen from a directory a cd went to.
    [ $names_key = 1 ] && [[ $x == *'$'* || $x == *'`'* || $x == *'%'* ]] && block "$m_key"
    case $x in /*|[A-Za-z]:/*|'~'*|*'$'*|*'`'*) ;; *)
        for d in "${dirs[@]}"; do
            [ "$d" = '?' ] && continue
            is_gitcfg "$d/$x" && GT+=("$d/$x")
        done ;;
    esac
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

# check_push GDIR: blocks a push from the repository at GDIR that reaches one of its protected
# branches. Uses refs, all, lease from the push being read.
check_push() {
    local current= r dst
    prot_for "$1"
    [ -z "${P// /}" ] && return
    [ $all = 1 ] && block "pushes every branch, protected ones included (${P:1:-1}: $PS).$hint"
    [ "$1" != '?' ] && current=$(git -C "$1" symbolic-ref --short -q HEAD 2>/dev/null)
    for r in "${refs[@]}"; do
        dst=${r#+}; [[ $dst == *:* ]] && dst=${dst##*:}
        dst=${dst#refs/heads/}
        [ "$dst" = HEAD ] && dst=$current
        # The current branch of a repository the guard cannot find may be a protected one.
        [ -z "$dst" ] && [ "$1" = '?' ] && block "pushes the current branch of a repository the guard cannot find (a variable, a substitution, or a cd that may fail), which may be protected (${P:1:-1}: $PS). Write git -C <path written out> push, or name the branch to push.$hint"
        [ -n "$dst" ] && [[ $P == *" $dst "* ]] && [ $lease = 1 ] && block "forces a push to the protected branch $dst (--force-with-lease; ${P:1:-1}: $PS). History on a protected branch is not rewritten: ask the user.$hint"
        [ -n "$dst" ] && [[ $P == *" $dst "* ]] && block "pushes to the protected branch $dst (${P:1:-1}: $PS). It is updated another way (a pull request, or by the user).$hint"
    done
}

# qwords: QT = the words of $1 as git sees them: split on white space outside quotes, the quotes
# removed. A quoted string stays one word, so the text of a message (-m "a -n b", a PowerShell
# here-string @'...'@) is a word that is not an option, while "--no-verify" and "-n" written
# whole in quotes still are one. The escape of the tool (a backslash; a backtick in PowerShell)
# makes the next character plain, in "..." and outside quotes (as in split_commands).
qwords() {
    QT=()
    local s=$1 n=${#1} i=0 c m=N cur= has=0 esc='\'
    [ "$tool" = PowerShell ] && esc='`'
    while [ $i -lt $n ]; do
        c=${s:i:1}
        case $m in
        S) if [ "$c" = "'" ]; then m=N; else cur+=$c; fi ;;
        D) if [ "$c" = '"' ]; then m=N
           elif [ "$c" = "$esc" ] && [ $((i+1)) -lt $n ]; then i=$((i+1)); cur+=${s:i:1}
           else cur+=$c; fi ;;
        N) case $c in
           "$esc") has=1; if [ $((i+1)) -lt $n ]; then i=$((i+1)); cur+=${s:i:1}; fi ;;
           "'") m=S; has=1 ;;
           '"') m=D; has=1 ;;
           [[:space:]]) if [ $has = 1 ]; then QT+=("$cur"); cur=; has=0; fi ;;
           *) cur+=$c; has=1 ;;
           esac ;;
        esac
        i=$((i+1))
    done
    [ $has = 1 ] && QT+=("$cur")
}
# qstart: QI = the index in QT of the command, after VAR=value prefixes and wrappers.
qstart() {
    QI=0
    while [ $QI -lt ${#QT[@]} ] && [[ ${QT[QI]} =~ ^([A-Za-z_][A-Za-z0-9_]*=.*|sudo|command|env|exec|time|nohup|!)$ ]]; do QI=$((QI+1)); done
}

hit=0          # something in the command changes a settings file (see the header)
interp=0       # an interpreter runs, so there may be code written in line
cdir=$dir      # where the next command runs, after the cd seen so far ("?" if not known)
dirs=("$dir")  # every directory a command may run in: the session's and each cd's
for seg in "${SEGS[@]}"; do
    seg=${seg//$'\n'/ }
    raw=$seg   # with its quotes: the path of a cd may hold spaces
    seg=${seg//[\"\']/}
    read -ra t <<< "$seg"
    # Skip VAR=value prefixes and wrappers.
    while [ ${#t[@]} -gt 0 ] && [[ ${t[0]} =~ ^([A-Za-z_][A-Za-z0-9_]*=.*|sudo|command|env|exec|time|nohup|!)$ ]]; do t=("${t[@]:1}"); done
    [ ${#t[@]} -gt 0 ] || continue
    # The name of the command from the words with their quotes kept together: a quoted path with
    # a space ("C:/Program Files/Git/cmd/git.exe") is one word, while in $t it is cut in two.
    # Only the start of the segment is read: the name is there, and a long heredoc costs time.
    c0=${t[0]}
    if [[ $raw == *[\"\']* ]]; then qwords "${raw:0:400}"; qstart; c0=${QT[QI]:-$c0}; fi
    c0=${c0##*[/\\]}; c0=${c0%.exe}

    case $c0 in
    cd|chdir|set-location|sl|pushd|push-location)
        p=; take=0
        for a in "${t[@]:1}"; do
            if [ $take = 1 ]; then p=$a; break; fi
            case $a in
            -path|-literalpath) take=1 ;;
            -) p=-; break ;;
            -*) ;;
            *) p=$a; break ;;
            esac
        done
        # A path in quotes is taken whole (cd "My Dir").
        re='^[[:space:]]*[^[:space:]]+([[:space:]]+-[A-Za-z-]*)*[[:space:]]+("([^"]*)"|'\''([^'\'']*)'\'')'
        [[ $raw =~ $re ]] && p=${BASH_REMATCH[3]}${BASH_REMATCH[4]}
        resolve "$cdir" "${p:-?}"
        # A cd that may fail (a directory not there, or not known) leaves the command where it
        # was when the next command follows a ; so every directory counts from here on, and
        # where it goes is not known.
        [ "$R" != '?' ] && [ -d "$R" ] || { FLAT=0; R='?'; }
        cdir=$R; dirs+=("$R") ;;
    popd|pop-location)
        cdir='?'; dirs+=('?'); FLAT=0 ;;
    git)
        # Global options, then the subcommand. cps: the -C paths, in order.
        # All of them come from the words of the command with its quotes kept together (qwords),
        # not from $t, which is cut on every space: a quoted value with a space (git -C "a b" push,
        # git -c "user.name=A B" config) would give a wrong subcommand, and the text of a message
        # ("a -Ponte b", a here-string) would give words that look like options.
        qwords "$raw"; qstart; i=$((QI+1)); cps=()
        while [ $i -lt ${#QT[@]} ]; do
            # [ = ] and not case: nocasematch is on, and -c (a config value) would match -C (a path).
            gopt=${QT[i]}
            if [ "$gopt" = -C ]; then i=$((i+1)); cps+=("${QT[i]}")
            elif [ "$gopt" = -c ] || [ "$gopt" = --git-dir ] || [ "$gopt" = --work-tree ] || [ "$gopt" = --namespace ]; then i=$((i+1))
            elif [[ $gopt != -* ]]; then break
            fi
            i=$((i+1))
        done
        sub=${QT[i]}; args=("${QT[@]:i+1}")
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
        if [ "$sub" = config ]; then
            # git config that names the key, or the section zw with a section command, and is not
            # only a read (--get, --list, get, list).
            ro=0; wr=0; sect=0; verb=
            for a in "${args[@]}"; do
                case $a in
                --get|--get-all|--get-regexp|--get-urlmatch|-l|--list) ro=1 ;;
                --unset|--unset-all|--add|--replace-all|-e|--edit|--rename-section|--remove-section) wr=1 ;;
                -*) ;;
                *) [ -z "$verb" ] && verb=$a; [[ $a == zw ]] && sect=1 ;;
                esac
            done
            case $verb in get|list) ro=1 ;; set|unset|edit|rename-section|remove-section) wr=1 ;; esac
            if [ $names_key = 1 ] || [ $sect = 1 ]; then
                [ $ro = 0 ] || [ $wr = 1 ] && block "$m_key"
            fi
            continue
        fi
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
            # A redirection (2>&1, >/dev/null, 2> file) is not a remote or a branch; an operator
            # alone takes the next word with it.
            [0-9]'>'*|[0-9]'<'*|'>'*|'<'*|'&>'*)
                [[ $a =~ ^[0-9]*(\>\>?|\<)$|^\&\>\>?$ ]] && j=$((j+1)) ;;
            # A redirection written against the word (main>log) is not part of it.
            *)  a=${a%%[<>]*}; a=${a%&}
                if [ -n "$a" ]; then
                    if [ $n = 0 ]; then remote=$a; else refs+=("$a"); fi; n=$((n+1))
                fi ;;
            esac
            j=$((j+1))
        done
        for r in "${refs[@]}"; do
            [[ $r == +* ]] && block "forces a push (+$r). History on the remote is not rewritten: ask the user."
        done
        [ ${#refs[@]} = 0 ] && [ $tags = 0 ] && refs=(HEAD)
        # The repository of the push: where the command runs (after cd), then each -C. When cd
        # cannot be followed (FLAT=0), every directory the command may run in is checked.
        hint=
        if [ $FLAT = 1 ]; then
            bases=("$cdir")
        else
            bases=("${dirs[@]}")
            [ ${#dirs[@]} -gt 1 ] && hint=" The command has a cd the guard cannot follow, so every directory it may push from counts: if the push is from another repository, write git -C <dir> push."
        fi
        for gdir in "${bases[@]}"; do
            for p in "${cps[@]}"; do resolve "$gdir" "$p"; gdir=$R; done
            check_push "$gdir"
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

# The rest matters only for a command that names the variable, the key, a settings file or a git
# config file.
[ $names_var = 1 ] || [ $names_settings = 1 ] || [ $names_key = 1 ] || [ $names_gitcfg = 1 ] || exit 0

# A redirection whose target is a settings file or a git config file (not /dev/null, $null, NUL,
# &1 and the like).
rest=$cmd; re='(^|[^->=])>>?[[:space:]]*([^[:space:]&|;>]+)'
while [[ $rest =~ $re ]]; do
    x=${BASH_REMATCH[2]//[\'\"]/}
    case $x in /dev/null|'$null'|nul) ;; *) tok_is_settings "$x" && hit=1 ;; esac
    rest=${rest#*"${BASH_REMATCH[0]}"}
done

# A write: a file opened to write, write(), dump(), shutil, os.replace and the like, Node's fs
# writers, PowerShell's writers, a shell redirection or command run from the code.
IFS= read -r re_write <<'RE'
open\([^)]*,[[:space:]]*(mode[[:space:]]*=[[:space:]]*)?['"][rbtU]*[wax+]|mode[[:space:]]*=[[:space:]]*['"][^'"]*[wax+]|\.write[a-z_]*\(|write_text|write_bytes|\.dump\(|shutil\.|os\.(replace|rename|remove|unlink|truncate|system|popen)|subprocess|\.(unlink|rename)\(|writeFile|appendFile|writeSync|createWriteStream|renameSync|unlinkSync|copyFile|File\.(write|open)|(Set|Add|Clear)-Content|Out-File|New-Item|Remove-Item|Copy-Item|Move-Item|WriteAll|File\]::Write|[^->=]>>?[[:space:]]*[^[:space:]&|;>]
RE

# Code written in line (python -c, a heredoc to an interpreter): it may write anywhere, so one that
# names the variable or the key is stopped, and one that names a settings file as a path and writes
# is too. One that names a git config file and writes counts as writing it.
if [ $interp = 1 ]; then
    [ $names_key = 1 ] && block "$m_key"
    if [ $hit = 0 ] && [ $names_var = 1 ]; then
        hit=1
    elif [ $hit = 0 ] && [ $names_settings = 1 ]; then
        # A settings file named as a path: a string that is only a path, or a path with a directory
        # (the closing quote may be escaped, as in node -e "...\"x/settings.json\"...").
        IFS= read -r re_path <<'RE'
['"][^'" ]*settings(\.local)?\.json\\*['"]|['"][^'"]*[/\\][^'"/\\]*settings(\.local)?\.json\\*['"]
RE
        [[ $cmd =~ $re_path ]] && [[ $cmd =~ $re_write ]] && hit=1
    fi
    if [ $names_gitcfg = 1 ] && [[ $cmd =~ $re_write ]]; then
        rest=$cmd; re='([^[:space:]'\''"=(),]*(git[/\\]config(\.worktree)?|\.gitconfig))'
        while [[ $rest =~ $re ]]; do
            GT+=("${BASH_REMATCH[1]}"); rest=${rest#*"${BASH_REMATCH[0]}"}
        done
    fi
fi

# A git config file written: stopped if the command names the key, or if the file, seen from any
# directory the command may run in, holds it.
for g in "${GT[@]}"; do
    [ $names_key = 1 ] && block "$m_key"
    for d in "${dirs[@]}" "$dir"; do
        resolve "$d" "$g"
        [ "$R" != '?' ] && [ -f "$R" ] && grep -qiF "$KEYN" "$R" && block "$m_key"
    done
done

[ $hit = 1 ] || exit 0
[ $names_var = 1 ] && block "$m_cmd"
var_in_reach && block "$m_cmd"
exit 0

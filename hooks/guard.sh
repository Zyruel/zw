#!/usr/bin/env bash
# PreToolUse hook (Bash, PowerShell, Edit, Write, MultiEdit): the base guard of zw. It stops what
# must never happen in any project:
#   - git hooks skipped with --no-verify (or commit -n);
#   - force pushes (--force, -f, +refspec); --force-with-lease only on protected branches;
#   - pushes to a protected branch;
#   - recursive rm / Remove-Item on a variable (an empty variable deletes the wrong tree);
#   - any change to ZW_PROTECTED_BRANCHES in a settings file: only the user writes that line.
#
# Protected branches: the env variable ZW_PROTECTED_BRANCHES, a list separated by spaces or
# commas. Unset means "main"; set to an empty string means no protected branch. A project sets it
# in the "env" of its .claude/settings.json.
#
# A project adds its own rules with its own PreToolUse hook: Claude Code runs every matching hook
# and a block from any of them wins.
#
# Exit 2 blocks the call and the reason reaches Claude on stderr. Needs bash and GNU sed (Git Bash
# on Windows). Self-test: bash hooks/guard.sh --test

VAR=ZW_PROTECTED_BRANCHES

if [ "$1" = "--test" ]; then
    self=$0
    T=$(mktemp -d) || exit 1
    trap 'rm -rf "$T"' EXIT
    git init -q -b main "$T/repo-main" && git init -q -b dev "$T/repo-dev" || exit 1
    mkdir -p "$T/p/.claude" "$T/q/.claude" "$T/home"
    printf '{\n  "env": {\n    "%s": "main nightly"\n  },\n  "permissions": {\n    "allow": ["Bash(ls:*)"]\n  }\n}\n' "$VAR" > "$T/p/.claude/settings.json"
    printf '{\n  "permissions": {\n    "allow": ["Bash(ls:*)"]\n  }\n}\n' > "$T/q/.claude/settings.json"
    mkdir -p "$T/r/.claude"   # the variable on one line, empty, with CRLF line ends
    printf '{\r\n  "env": { "%s": "" },\r\n  "permissions": { "allow": ["Bash(ls:*)"] },\r\n  "model": ""\r\n}\r\n' "$VAR" > "$T/r/.claude/settings.json"
    D=$(cd "$T" && pwd -W 2>/dev/null || pwd)                   # C:/... on Windows
    b='\\'; W=${D//\//"$b"}                                     # C:\\... as JSON writes it
    ok=0; ko=0
    run() { # expected, branches (@unset or a list, "" for empty), JSON input, label
        local r
        if [ "$2" = @unset ]; then
            printf '%s' "$3" | env -u "$VAR" HOME="$T/home" CLAUDE_PROJECT_DIR="$T/q" bash "$self" 2>/dev/null
        else
            printf '%s' "$3" | env "$VAR=$2" HOME="$T/home" CLAUDE_PROJECT_DIR="$T/q" bash "$self" 2>/dev/null
        fi
        r=$?
        if [ "$r" = "$1" ]; then ok=$((ok+1)); else ko=$((ko+1)); echo "WRONG ($r instead of $1, branches '$2'): $4"; fi
    }
    # Commands: expected|branches|command (<NL> is a newline), run from repo-main.
    while IFS='|' read -r exp br c; do
        [ -z "$exp" ] && continue
        [ "$br" = '""' ] && br=
        j=$(printf '%s' "$c" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' -e 's/<NL>/\\n/g')
        run "$exp" "$br" "{\"tool_name\":\"Bash\",\"cwd\":\"$D/repo-main\",\"tool_input\":{\"command\":\"$j\"}}" "$c"
    done <<'CASES'
2|@unset|git commit --no-verify -m x
2|@unset|git push --no-verify origin dev
2|@unset|git commit -n -m x
2|@unset|git commit -anm x
2|@unset|git merge --no-verify dev
2|@unset|git push --force origin dev
2|@unset|git push -f origin dev
2|@unset|git push -uf origin dev
2|@unset|git push origin +dev
2|""|git push --force origin dev
2|@unset|git push origin main
2|@unset|git push origin dev:main
2|@unset|git push origin HEAD:refs/heads/main
2|@unset|cd x && git push -u origin main
2|@unset|git push
2|@unset|git push origin
2|@unset|git push origin HEAD
2|@unset|git push --all origin
2|@unset|git -C ../repo-main push origin main
2|main nightly|git push origin nightly
2|main,nightly|git push origin dev:nightly
2|main nightly|git push
2|@unset|git status; git push origin main
2|@unset|git push origin --delete main
0|@unset|git push origin dev
0|@unset|git push -u origin dev
0|@unset|git push origin v1.0.0
0|@unset|git push --tags origin
0|@unset|git push --force-with-lease origin dev
0|@unset|git push --force-with-lease=dev:abc123 origin dev
0|main nightly|git push --force-with-lease --force-if-includes origin dev
0|""|git push --force-with-lease origin main
0|nightly|git push --force-with-lease origin main
2|@unset|git push --force-with-lease origin main
2|@unset|git push --force-with-lease=main:abc123 origin main
2|@unset|git push --force-with-lease
2|@unset|git push --force-if-includes --force-with-lease origin HEAD
2|main nightly|git push --force-with-lease origin dev:nightly
2|@unset|git -C ../repo-main push --force-with-lease origin
0|@unset|git -C ../repo-dev push --force-with-lease origin
0|@unset|git push --follow-tags origin dev
0|@unset|git -C ../repo-dev push
0|@unset|git -C ../repo-dev push origin
0|""|git push origin main
0|""|git push
0|main nightly|git push origin main-old
0|nightly|git push origin main
0|@unset|git push -n origin dev
0|@unset|git fetch origin main
0|@unset|git merge --ff-only origin/main
0|@unset|git log --oneline main
0|@unset|grep -n "git push origin main" CLAUDE.md
0|@unset|git commit -q -F - <<'EOF'<NL>Never use --no-verify or push to main<NL>EOF
2|@unset|rm -rf $DIR
2|@unset|rm -rf "$TMP"/build
2|@unset|rm -fr ${OUT}
2|@unset|rm -r -f -- "$x"
2|@unset|rm --recursive $HOME/cache
2|@unset|cd /tmp && rm -rf "$(pwd)/x"
2|@unset|Remove-Item -Recurse -Force $dir
2|@unset|Remove-Item $env:TEMP\x -Recurse
2|@unset|rm -r -fo $out
2|@unset|ri -rec $p
0|@unset|rm -rf build/tmp
0|@unset|rm -rf "C:/Users/user/AppData/Local/Temp/x"
0|@unset|rm -f $LOG
0|@unset|rm $file
0|@unset|Remove-Item -Recurse -Force C:\temp\x
0|@unset|Remove-Item $f
0|@unset|Remove-Item $f -ErrorAction SilentlyContinue
0|@unset|Remove-Item -Force $f
0|@unset|echo "rm -rf $DIR"
2|@unset|echo '"ZW_PROTECTED_BRANCHES": ""' >> .claude/settings.json
2|@unset|python -c "import json; ZW_PROTECTED_BRANCHES=1"
2|@unset|(Get-Content .claude/settings.json) -replace 'ZW_PROTECTED_BRANCHES','X' | Set-Content .claude/settings.json
0|@unset|grep ZW_PROTECTED_BRANCHES .claude/settings.json
0|@unset|echo $ZW_PROTECTED_BRANCHES
0|@unset|sed -i 's/a/b/' .claude/settings.json
0|@unset|cat .claude/settings.json 2>/dev/null
CASES
    # Whole inputs: expected|branches|JSON; @D@ is the test folder with /, @W@ with \\.
    while IFS='|' read -r exp br j; do
        [ -z "$exp" ] && continue
        j=${j//@D@/"$D"}; j=${j//@W@/"$W"}
        run "$exp" "$br" "$j" "${j:0:150}"
    done <<'CASES'
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/q/.claude/settings.json","old_string":"\"permissions\": {","new_string":"\"env\": {\"ZW_PROTECTED_BRANCHES\": \"\"},\n  \"permissions\": {"}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@W@\\p\\.claude\\settings.json","old_string":"\"main nightly\"","new_string":"\"\""}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/p/.claude/settings.json","old_string":"nightly\"\n  },","new_string":"x\"\n  },"}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/p/.claude/settings.json","old_string":"\"env\": {\n    \"ZW_PROTECTED_BRANCHES\": \"main nightly\"\n  },\n","new_string":""}}
2|@unset|{"tool_name":"Write","tool_input":{"file_path":"@D@/p/.claude/settings.json","content":"{}\n"}}
2|@unset|{"tool_name":"Write","tool_input":{"file_path":"@D@/q/.claude/settings.local.json","content":"{\"env\":{\"ZW_PROTECTED_BRANCHES\":\"\"}}"}}
2|@unset|{"tool_name":"MultiEdit","tool_input":{"file_path":"@D@/p/.claude/settings.json","edits":[{"old_string":"ls","new_string":"cat"}]}}
2|@unset|{"tool_name":"PowerShell","cwd":"@W@\\p","tool_input":{"command":"Copy-Item C:\\x\\other.json .claude\\settings.json"}}
2|@unset|{"tool_name":"Bash","cwd":"@D@/p","tool_input":{"command":"rm .claude/settings.json"}}
2|@unset|{"tool_name":"Bash","cwd":"@D@/p","tool_input":{"command":"sed -i 's/main/dev/' .claude/settings.json"}}
0|@unset|{"tool_name":"Bash","cwd":"@D@/p","tool_input":{"command":"grep -n main .claude/settings.json"}}
2|@unset|{"tool_name":"PowerShell","cwd":"@W@\\repo-main","tool_input":{"command":"git push origin main"}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/r/.claude/settings.json","old_string":"\"\" },","new_string":"\"main\" },"}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/r/.claude/settings.json","old_string":"{ \"","new_string":"{ \"X"}}
2|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/r/.claude/settings.json","old_string":"\"\"","new_string":"\"x\"","replace_all":true}}
0|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/r/.claude/settings.json","old_string":"\"model\": \"\"","new_string":"\"model\": \"haiku\""}}
0|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/r/.claude/settings.json","old_string":"[\"Bash(ls:*)\"] },","new_string":"[\"Bash(ls:*)\", \"Bash(cat:*)\"] },"}}
0|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/p/.claude/settings.json","old_string":"\"Bash(ls:*)\"","new_string":"\"Bash(ls:*)\", \"Bash(cat:*)\""}}
0|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/q/.claude/settings.json","old_string":"ls","new_string":"cat"}}
0|@unset|{"tool_name":"Write","tool_input":{"file_path":"@D@/q/.claude/settings.json","content":"{}\n"}}
0|@unset|{"tool_name":"Edit","tool_input":{"file_path":"@D@/p/docs/notes.md","old_string":"a","new_string":"ZW_PROTECTED_BRANCHES"}}
0|@unset|{"tool_name":"PowerShell","cwd":"@W@\\q","tool_input":{"command":"Copy-Item C:\\x\\other.json .claude\\settings.json"}}
0|@unset|{"tool_name":"Read","tool_input":{"file_path":"@D@/p/.claude/settings.json"}}
CASES
    echo "tests: $ok passed, $ko wrong"
    [ "$ko" = 0 ]; exit
fi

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
case $tool in
Edit|Write|MultiEdit)
    jstr file_path; file=${J//\\//}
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

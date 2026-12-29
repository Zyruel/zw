#!/usr/bin/env bash
# The cycle check of zw (D-064 of -z-w): the filter in front of ciclo.py, which says what it
# records and what it warns about. It runs around every command, so it starts Python only for a
# call that may matter: a commit or coda.py, a code review, an agent, or any command of a project
# that declares its verification commands. It never blocks: exit 0 always.
IFS= read -r -d '' in

case $in in
*'"hook_event_name":"UserPromptExpansion"'*) [[ $in == *code-review* ]] || exit 0 ;;
*'"tool_name":"Skill"'*) [[ $in == *code-review* ]] || exit 0 ;;
*'"tool_name":"Agent"'*) ;;
*'"hook_event_name":"PreToolUse"'*) [[ $in == *commit* || $in == *coda.py* ]] || exit 0 ;;
*)
    if [[ $in != *coda.py* ]]; then
        cfg=${CLAUDE_PROJECT_DIR:-$PWD}/.claude/review.json
        [ -f "$cfg" ] || exit 0
        list=$(<"$cfg"); [[ $list == *'"verify"'* ]] || exit 0
        # Python only when the input holds one of the listed commands. A list this cannot read
        # (an escape, a `]` inside a command) goes to Python.
        list=${list#*'"verify"'}; list=${list#*'['}; list=${list%%']'*}
        if [[ $list != *\\* ]]; then
            found=
            while [[ $list =~ \"([^\"]+)\" ]]; do
                [[ $in == *"${BASH_REMATCH[1]}"* ]] && { found=1; break; }
                list=${list#*"${BASH_REMATCH[0]}"}
            done
            [ -n "$found" ] || exit 0
        fi
    fi ;;
esac

py=$(command -v python) || py=$(command -v python3) || exit 0
printf '%s' "$in" | "$py" -I -X utf8 "${BASH_SOURCE[0]%/*}/ciclo.py"
exit 0

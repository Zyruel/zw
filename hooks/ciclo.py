#!/usr/bin/env python3
"""The cycle check of zw: does the close of a code prompt come with tests, review and lesson?

Called by ciclo.sh with the JSON of a hook on stdin. It records in a file outside git, one per
repository, what it sees happen:

  - a verification command of the project (`"verify"` in `.claude/review.json`) that ended with
    exit 0, or failed (a command in the background never says how it ended, so it does not count);
  - a `/code-review`, and an agent that was started;
  - `coda.py start`, with the commit the prompt started from.

And before a `git commit` that takes a prompt out of its queue (or a `coda.py close` of a prompt
never committed) it looks at what should be there, if code changed since the prompt started:

  - every verification command passed after the last change to a code file;
  - `Code-Review: <level>` in the message and a `/code-review` recorded, or `Code-Review: agent`
    and an agent started after the last change. When the message has no `Code-Review:` line and no
    code is left to commit, the line is read from the last commit since the start that touches code;
  - a `Lesson:` line.

`Skip-checks: <reason>` in the message skips it. It only warns (additionalContext) and records:
it never blocks, and whatever goes wrong here ends with exit code 0.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "skills" / "next"))
from coda import QUEUE_FILE, number_of  # noqa: E402

# The same list as the guard's code notice and the `next` skill.
CODE = re.compile(r"\.(py|sh|bash|zsh|ps1|psm1|psd1|bat|cmd|js|mjs|cjs|ts|tsx|jsx|kt|kts|java|c|h|"
                  r"cc|cpp|cxx|hpp|hlsl|cs|gd|gdshader|lua|go|rs|rb|php|swift|sql|html|htm|css|scss|"
                  r"vue|svelte)$", re.I)
HEREDOC = re.compile(r"<<-?[ \t]*[\'\"]?([A-Za-z_][\w.-]*)[\'\"]?[^\n]*\n.*?^[ \t]*\1[ \t]*$",
                     re.S | re.M)
HERESTRING = re.compile(r"@([\'\"])[ \t]*\r?\n.*?^\1@", re.S | re.M)


def git(repo, *args):
    r = subprocess.run(["git", "-C", str(repo), "-c", "core.quotepath=off"] + list(args),
                       capture_output=True)
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def toplevel(folder):
    out = git(folder, "rev-parse", "--show-toplevel")
    return Path(out.strip()) if out else None


def queue_file(path):
    """The match of a prompt file of a queue (not the README), or None."""
    m = QUEUE_FILE.match(path)
    return m if m and re.match(r"\d+-", m.group(3)) else None


def has_queue(repo):
    out = git(repo, "ls-files", "-co", "--exclude-standard", "--",
              ":(glob)**/docs/prompt/README.md", ":(glob)**/docs/*/prompt/README.md")
    return bool(out and out.strip())


def native(path):
    """/c/x, as Git Bash writes it, is C:/x for Python on Windows."""
    m = re.match(r"/([a-zA-Z])(/.*|$)", path) if os.name == "nt" else None
    return "%s:%s" % (m.group(1), m.group(2) or "/") if m else path


# --- the record -------------------------------------------------------------------------------
def record_file(repo):
    base = os.environ.get("CLAUDE_PLUGIN_DATA") or os.path.join(tempfile.gettempdir(), "zw-data")
    key = hashlib.sha1(os.path.normcase(str(repo.resolve())).encode("utf-8")).hexdigest()[:16]
    return Path(base) / "cycle" / (key + ".jsonl")


def write(repo, kind, **fields):
    f = record_file(repo)
    f.parent.mkdir(parents=True, exist_ok=True)
    fields.update(t=time.time(), kind=kind)
    with open(f, "a", encoding="utf-8") as out:
        out.write(json.dumps(fields, ensure_ascii=False) + "\n")


def read(repo):
    try:
        lines = record_file(repo).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


# --- the command ------------------------------------------------------------------------------
def segments(command):
    """[(words, separator after)] of each simple command; heredoc and here-string bodies left out."""
    text = HERESTRING.sub("''", command)
    text = HEREDOC.sub("", text)
    out, words, word, quote, i = [], [], None, None, 0

    def end_word():
        nonlocal word
        if word is not None:
            words.append(word)
            word = None

    def end(sep):
        nonlocal words
        end_word()
        if words:
            out.append((words, sep))
        elif out and sep not in ("\n", ""):
            out[-1] = (out[-1][0], sep)
        words = []

    while i < len(text):
        c = text[i]
        if quote:
            if c == quote:
                quote = None
            elif c == "\\" and quote == '"' and text[i + 1:i + 2] in ('"', "\\"):
                word += text[i + 1]
                i += 1
            else:
                word += c
        elif c in "\'\"":
            quote, word = c, word or ""
        elif c == "\\" and text[i + 1:i + 2] == "\n":
            i += 1
        elif c in " \t\r":
            end_word()
        elif text[i:i + 2] in ("&&", "||"):
            end(text[i:i + 2])
            i += 1
        elif c == "&" and (text[i - 1:i] == ">" or text[i + 1:i + 2] == ">"):
            word = (word or "") + c
        elif c in ";|&\n()":
            end(c)
        else:
            word = (word or "") + c
        i += 1
    end("")
    return out


def plain(words):
    """The words without VAR=value prefixes and redirections."""
    out, skip = [], False
    for w in words:
        if skip:
            skip = False
        elif re.match(r"^(\d*(>>?|<)|&>>?)$", w):
            skip = True
        elif re.match(r"^(\d*[<>]|&>)", w):
            continue
        elif not out and re.match(r"^[A-Za-z_]\w*=", w):
            continue
        else:
            out.append(w)
    return out


def parse(command, cwd):
    """What the command does: [(kind, folder it runs in, detail)], kind commit / git-rm / coda."""
    found, here = [], Path(cwd)
    for words, _ in segments(command):
        w = plain(words)
        if not w:
            continue
        name = re.split(r"[/\\]", w[0])[-1].lower()
        name = name[:-4] if name.endswith(".exe") else name
        if name in ("cd", "set-location", "pushd"):
            args = [a for a in w[1:] if not a.startswith("-")]
            if args:
                here = here / native(os.path.expanduser(args[0]))
        elif name == "git":
            folder, i = here, 1
            while i < len(w) and w[i].startswith("-"):
                if w[i] == "-C" and i + 1 < len(w):
                    folder = folder / native(w[i + 1])
                i += 2 if w[i] in ("-C", "-c", "--git-dir", "--work-tree", "--namespace") else 1
            if w[i:i + 1] == ["commit"]:
                found.append(("commit", folder, w[i + 1:]))
            elif w[i:i + 1] == ["rm"]:
                found.append(("git-rm", folder, [a for a in w[i + 1:] if not a.startswith("-")]))
        else:
            for i, a in enumerate(w[:-3]):
                if re.split(r"[/\\]", a)[-1] == "coda.py" and w[i + 1] in ("start", "close"):
                    word = w[i + 4] if len(w) > i + 4 else ""
                    found.append(("coda", here, (w[i + 1], w[i + 2], number_of(w[i + 3]), word)))
    return found


# --- what is seen happen ----------------------------------------------------------------------
def configured(repo):
    try:
        cfg = json.loads((repo / ".claude" / "review.json").read_text(encoding="utf-8-sig"))
        return [" ".join(c.split()) for c in cfg.get("verify", []) if isinstance(c, str) and c.strip()]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def saw_command(data, repo, failed):
    command = data.get("tool_input", {}).get("command", "")
    if data.get("tool_input", {}).get("run_in_background") or data.get("is_interrupt"):
        return
    if not failed:
        for kind, folder, detail in parse(command, data.get("cwd", ".")):
            if kind == "coda" and detail[0] == "start" and re.match(r"in (corso|progress)", detail[3]):
                top = toplevel(folder)
                if top:
                    head = (git(top, "rev-parse", "HEAD") or "").strip()
                    write(top, "start", queue=rel(top, folder / native(detail[1])), number=detail[2],
                          head=head)
    segs, here = segments(command), Path(data.get("cwd") or ".")
    top = toplevel(here) or repo
    for i, (words, _) in enumerate(segs):
        w = plain(words)
        if w[:1] == ["cd"] and w[1:]:
            here = here / native(os.path.expanduser(w[-1]))
            top = toplevel(here) or repo
            continue
        text = " ".join(w)
        # not in the list, or after `||`: it may not have run at all
        if text not in configured(top) or (i and segs[i - 1][1] == "||"):
            continue
        # exit 0 says the command passed only if nothing but `&&` comes after it
        if failed:
            # one exit code for the whole command: in a chain, which part failed is not known
            write(top, "verify", cmd=text, ok=False, chain=len(segs) > 1)
        elif all(sep == "&&" for _, sep in segs[i:-1]) and segs[-1][1] in ("", "\n", "&&"):
            write(top, "verify", cmd=text, ok=True)


# --- the close --------------------------------------------------------------------------------
def rel(repo, path):
    try:
        return Path(os.path.realpath(path)).relative_to(os.path.realpath(repo)).as_posix()
    except ValueError:
        return Path(path).as_posix()


def closing(repo, found):
    """The prompt files this command takes out of their queue: {path: committed}."""
    out = {}
    commits = any(k == "commit" and toplevel(f) == repo for k, f, _ in found)
    if commits:
        status = git(repo, "diff", "--name-status", "-M", "HEAD", "--") or ""
        for line in status.splitlines():
            parts = line.split("\t")
            if parts[0] == "D" and queue_file(parts[1]):
                out[parts[1]] = True
    for kind, folder, detail in found:
        if toplevel(folder) != repo:
            continue
        paths = []
        if kind == "git-rm" and commits:
            paths = [rel(repo, folder / native(a)) for a in detail]
        elif kind == "coda" and detail[0] == "close":
            paths = [rel(repo, p) for p in (folder / native(detail[1])).glob(detail[2] + "-*.md")]
        for path in paths:
            if not queue_file(path):
                continue
            committed = git(repo, "cat-file", "-e", "HEAD:" + path) is not None
            # a committed prompt removed by coda.py alone is checked at its commit
            if commits or not committed:
                out[path] = committed
    return out


def changed_code(repo, records, path):
    """The code files changed since the prompt started, when that was, and from which commit."""
    m = queue_file(path)
    queue, number = path.rsplit("/", 1)[0], re.match(r"\d+", m.group(3)).group(0)
    # the first start: a later one (the prompt resumed, or set back to ready) would leave out
    # the code committed in between
    start = next((r for r in records if r["kind"] == "start" and r.get("queue") == queue
                  and r.get("number") == number and r.get("head")), None)
    base = start["head"] if start else (git(repo, "log", "-1", "--format=%H", "HEAD", "--", path)
                                        or "").strip() or "HEAD"
    # a review older than the prompt's start does not count
    since = start["t"] if start else float((git(repo, "log", "-1", "--format=%ct", base) or "").strip() or 0)
    names = (git(repo, "diff", "--name-only", base, "--") or "").splitlines()
    names += (git(repo, "ls-files", "-o", "--exclude-standard") or "").splitlines()
    return sorted({n for n in names if CODE.search(n)}), since, base


def earlier_review_line(repo, base):
    """`Code-Review:` of the last commit since `base` that touches code, when all code is committed."""
    pending = (git(repo, "diff", "--name-only", "HEAD", "--") or "").splitlines()
    pending += (git(repo, "ls-files", "-o", "--exclude-standard") or "").splitlines()
    if any(CODE.search(n) for n in pending):
        return ""
    # one block per commit, newest first: the hash, then the files it touches
    # --cc: a merge lists the files it changed against both parents, not nothing
    log = git(repo, "log", "--cc", "--format=%x00%H", "--name-only", base + "..HEAD") or ""
    for block in log.split("\0")[1:]:
        head, *names = block.split("\n")
        if any(CODE.search(n) for n in names):
            message = git(repo, "log", "-1", "--format=%B", head) or ""
            # at line start only: the quote `trailer` allows is the one of a command
            mark = re.search(r"^[ \t]*Code-Review:[ \t]*(\S.*?)[ \t]*$", message, re.M)
            return mark.group(1) if mark else ""
    return ""


def message_of(repo, command, found):
    """The command, plus the message file of a commit, or the message an amend keeps."""
    text = command
    for kind, folder, args in found:
        if kind != "commit":
            continue
        for i, a in enumerate(args):
            name = None
            if a in ("-F", "--file") and i + 1 < len(args):
                name = args[i + 1]
            elif a.startswith("--file="):
                name = a[7:]
            if name and name != "-":
                try:
                    text += "\n" + (folder / native(name)).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    pass
        if "--amend" in args and "--no-edit" in args:
            text += "\n" + (git(repo, "log", "-1", "--format=%B") or "")
    return text


def trailer(text, name):
    m = re.search(r"(?:^|[\'\"])[ \t]*" + name + r":[ \t]*([^\r\n\'\"]*)", text, re.M)
    return m.group(1).strip() if m else ""


def check(repo, found, command, path, committed):
    records = read(repo)
    code, started, base = changed_code(repo, records, path)
    if not code:
        return None
    message = message_of(repo, command, found)
    if trailer(message, "Skip-checks"):
        write(repo, "skip", prompt=path, reason=trailer(message, "Skip-checks"))
        return None
    edited = max((os.path.getmtime(repo / n) for n in code if (repo / n).is_file()), default=0)
    missing = []
    checks = configured(repo)
    if not checks:
        missing.append("tests not checked: no \"verify\" list of commands in .claude/review.json")
    for cmd in checks:
        last = next((r for r in reversed(records) if r["kind"] == "verify" and r.get("cmd") == cmd), None)
        if not last:
            missing.append("tests: `%s` not seen to run (in the foreground)" % cmd)
        elif not last.get("ok") and last.get("chain"):
            missing.append("tests: `%s` was in a command that failed (which part is not known): "
                           "run it again" % cmd)
        elif not last.get("ok"):
            missing.append("tests: `%s` failed the last time" % cmd)
        elif last["t"] < edited:
            missing.append("tests: `%s` ran before the last change to the code" % cmd)
    agent = any(r["kind"] == "agent" and r["t"] >= edited for r in records)
    reviewed = any(r["kind"] == "review" and r["t"] >= started for r in records)
    if committed:
        mark = trailer(message, "Code-Review") or earlier_review_line(repo, base)
        if not mark:
            missing.append("review: no `Code-Review: <level>` or `Code-Review: agent` line in the message "
                           "(or, with all code committed, in the last commit of code)")
        elif mark.lower() == "agent":
            if not agent:
                missing.append("review: `Code-Review: agent`, but no agent started after the last change to the code")
        elif not reviewed:
            missing.append("review: `Code-Review: %s`, but no /code-review seen since the prompt started" % mark)
        if not trailer(message, "Lesson"):
            missing.append("lesson: no `Lesson:` line in the message (`Lesson: none`, or the skill file corrected)")
    elif not reviewed and not agent:
        missing.append("review: no /code-review and no agent seen")
    if not missing:
        return None
    write(repo, "warning", prompt=path, missing=missing)
    return "%s: %s" % (path, "; ".join(missing))


def before(data):
    command = data.get("tool_input", {}).get("command", "")
    found = parse(command, data.get("cwd", "."))
    notes = []
    for repo in {toplevel(f) for k, f, d in found if k == "commit" or (k == "coda" and d[0] == "close")}:
        if not repo:
            continue
        for path, committed in closing(repo, found).items():
            note = check(repo, found, command, path, committed)
            if note:
                notes.append(note)
    if notes:
        text = ("zw cycle check (a warning, nothing is blocked): this closes a prompt that changed code, "
                "and something is missing. %s. Do what is missing before going on, or tell the user; a "
                "`Skip-checks: <reason>` line in the commit message records why not." % " | ".join(notes))
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "additionalContext": text}}))


def main():
    data = json.loads(sys.stdin.buffer.read().decode("utf-8", "replace"))
    event, tool = data.get("hook_event_name"), data.get("tool_name")
    # the folder the session is in, which in a worktree is not CLAUDE_PROJECT_DIR
    repo = toplevel(data.get("cwd") or ".") or toplevel(os.environ.get("CLAUDE_PROJECT_DIR") or ".")
    if event == "PreToolUse" and tool in ("Bash", "PowerShell"):
        before(data)
        return
    if repo is None:
        return
    if tool in ("Bash", "PowerShell"):
        saw_command(data, repo, event == "PostToolUseFailure")
    elif not has_queue(repo):
        return
    elif event == "UserPromptExpansion":
        if data.get("command_name", "").endswith("code-review"):
            write(repo, "review", via="typed")
    elif tool == "Skill":
        if data.get("tool_input", {}).get("skill", "").endswith("code-review"):
            write(repo, "review", via="skill")
    elif tool == "Agent":
        write(repo, "agent")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # a check that fails must not stop the session
        print("zw cycle check failed: %r" % e, file=sys.stderr)
    sys.exit(0)

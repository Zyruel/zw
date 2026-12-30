"""Collect the data of one work cycle of a project, for the zw:review skill.

Usage, from the project folder (any folder inside the repository):
    python -I -X utf8 collect.py [VERSION [PREVIOUS]] [--since DATE] [--until DATE]
                                 [--out DIR] [--config FILE] [--transcripts DIR] [--compare FILE]
    python -I -X utf8 collect.py --dialog SESSION_ID [--chars N]

The cycle:
- VERSION: from the tag of PREVIOUS (default: the tag before) to the tag of VERSION, or to now
  when that tag does not exist yet. Tags may be written with or without a leading "v".
- --since DATE (YYYY-MM-DD or ISO time, local time when no zone): from DATE to --until or now.
- nothing: the latest tag, or, in a repository without tags, from the end of the previous
  cycle found in the output folder.

It reads the Claude Code transcripts of the project (~/.claude/projects, or CLAUDE_CONFIG_DIR)
and the git history, read only, and writes <out>/<cycle>-data.md and <cycle>-data.json.
The output folder (default locale/reviews) must be ignored by git when it is inside the
repository: the data file holds the user's messages and paths of the machine. Words listed in
.git/info/private-words.txt (or parole-private.txt) are masked, and the home folder becomes ~.

--dialog prints the dialog of one session (user messages, Claude's text, tools in between), to
look into a session without reading the whole transcript.

Standard library only: it must run wherever Python 3.9+ is installed.
"""

import argparse
import collections
import datetime as dt
import heapq
import json
import os
import pathlib
import posixpath
import re
import statistics
import subprocess
import sys

# ------------------------------------------------------------------ error categories
#
# The raw text of an error changes (paths, numbers), its cause does not. Each entry is
# (regular expression, label); the label may use the groups of the expression ({0}). The first
# match wins. A project adds its own categories in .claude/review.json (key "categories",
# same shape): they are tried before these. An error that matches nothing is grouped by its
# normalized first line, as "other: ...". When an "other:" line repeats, add a category.
CATEGORIES = [
    (r"PreToolUse:\w+ hook error: \[[^\]]*\]:\s*([^\n]{1,80})", "hook: {0}"),
    (r"denied by a built-in Claude Code safety check", "permission: Claude Code safety check (removal)"),
    (r"auto mode classifier gave no verdict", "permission: the classifier gave no verdict"),
    (r"Permission for this action was denied", "permission: denied by the classifier"),
    (r"doesn't want to proceed|user rejected|rejected by the user", "permission: denied by the user"),
    (r"frontmost", "screen: the right window was not in front"),
    (r"granted at tier", "screen: app with a limited tier"),
    (r"is not granted for this session|Call request_access", "screen: app not granted (request_access)"),
    (r"request_access.*(not found|unknown|not recognized)", "screen: request_access with a wrong name"),
    (r"could not be verified", "screen: action not verified in time"),
    (r"Another Claude session is currently using the computer", "screen: in use by another session"),
    (r"exceeds the coordinate frame|would run with the left mouse", "screen: batch refused (coordinates or keys)"),
    (r"No such tool available", "tool missing or not loaded"),
    (r"InputValidationError", "tool called with wrong parameters"),
    (r"You hadn't viewed the live version", "Artifact: publish without reading the live version"),
    (r"publish touches files whose published content", "Artifact: publish touches files not read"),
    (r"Publish refused.*newer version", "Artifact: a newer version was published meanwhile"),
    (r"Publish refused.*identical content", "Artifact: identical content"),
    (r"is already archived", "session: already archived"),
    (r"Remote Control, and this turn can't start", "session: cannot start one over Remote Control"),
    (r"needs \"scope\"|Pass \{\"items\"", "task list: update_plan called the wrong way"),
    (r"preview_stop takes a process id", "browser: preview_stop with the wrong id"),
    (r"page tools can't act on it", "browser: page tools on a local file"),
    (r"Blocked: sleep", "Bash: sleep blocked"),
    (r"Tool call interrupted", "call interrupted by the end of the session"),
    (r"String to replace not found|old_string.*not found", "Edit: text to replace not found"),
    (r"Found \d+ matches of the string", "Edit: text to replace not unique"),
    (r"has not been read yet|must Read", "Edit/Write without a Read first"),
    (r"has been modified since read|modified since", "Edit: file changed after the Read"),
    (r"File content \(\d+ tokens\) exceeds maximum", "Read: file too large (offset and limit)"),
    (r"unexpected EOF|syntax error near|unterminated", "shell: quotes or syntax"),
    (r"No such file or directory|cannot find the path|Impossibile trovare il percorso|File does not exist", "path does not exist"),
    (r"UnicodeEncodeError|UnicodeDecodeError|charmap", "Python: console or file encoding"),
    (r"Traceback \(most recent call last\)|File \"<stdin>\", line \d+", "Python: exception"),
    (r"timed out|Timeout", "timeout"),
]

# Files that describe how the project works, not what it does: their changes are listed apart.
# A project replaces this with "process_files" in .claude/review.json.
PROCESS_FILES = r"^(\.claude/|\.githooks/|git-hooks/|CLAUDE\.md|AGENTS\.md|README\.md|CHANGELOG\.md|docs/)"

CONFIG_FILE = ".claude/review.json"
OUT_DIR = "locale/reviews"
MAX_MSG = 400        # characters kept of each user message
TOP = 25             # rows of the rankings
SEQ_MIN, SEQ_MAX = 3, 5
OVER = 400_000       # context beyond which a turn costs a lot
BIG_RESULT = 20_000  # characters of a tool result that count as a big read
TOP_RESULTS = 10     # biggest tool results kept for each session
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
# A prompt of the queue: docs/prompt/NNN-*.md or docs/<area>/prompt/NNN-*.md, under any folder of
# the repository (app/docs/prompt/...). A prompt is closed when its file is removed (git rm).
PROMPT_FILE = re.compile(r"^(?:[^/]+/)*docs/(?:[^/]+/)?prompt/\d+-[^/]*\.md$")

# The three fixed headings of the closing message of `close` (zw#13), with the pattern that finds
# each in the user's language: point by point, not verified, retrospective. A project in another
# language replaces the patterns with "close_titles" (three of them, same order) in review.json.
CLOSE_TITLES = [("point by point", r"point by point|punto per punto"),
                ("not verified", r"not verified|non verificato"),
                ("retrospective", r"retrospective|retrospettiva")]

ROOT = None          # repository root (main working tree)
TRACKED = {}         # lower-case path of a tracked file -> path, from git ls-files (today's tree)
PRIVATE = None       # regular expression of the private words
HOME = None


# ------------------------------------------------------------------------ helpers

def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8",
                       errors="replace", cwd=ROOT)
    return r.stdout.strip() if r.returncode == 0 else ""


def when(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def parse_date(s):
    d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return d if d.tzinfo else d.astimezone()


def short(s, n):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[: n - 1] + "…"


def clean(s):
    s = s or ""
    if HOME:
        s = HOME.sub("~", s)
    if PRIVATE:
        s = PRIVATE.sub("[private]", s)
    return s


def norm_path(p):
    return (p or "").replace("\\", "/").rstrip("/").lower()


def rel_path(p):
    """A path relative to the repository when it is inside, else with the home folder as ~."""
    n = (p or "").replace("\\", "/")
    root = ROOT.as_posix()
    if norm_path(n).startswith(norm_path(root) + "/"):
        return n[len(root) + 1:]
    return clean(n)


def mega(n):
    return "%.1f M" % (n / 1e6) if n >= 1e6 else "%dk" % (n // 1000)


def chars(n):
    """A number of characters: as it is under 1000, else in k or M."""
    return str(n) if n < 1000 else mega(n)


def local(w):
    return w.astimezone().strftime("%m-%d %H:%M") if w else "-"


def table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |" for r in rows]
    return out


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for b in content:
            if isinstance(b, dict):
                if b.get("type") == "text":
                    out.append(b.get("text", ""))
                elif b.get("type") == "image":
                    out.append("[image]")
            elif isinstance(b, str):
                out.append(b)
        return "\n".join(out)
    return ""


def records(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                yield json.loads(line)
            except ValueError:
                continue


# ---------------------------------------------------------------------- the project

def find_root(start):
    top = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                         cwd=start)
    if top.returncode != 0:
        sys.exit("not inside a git repository: run it from the project folder")
    common = subprocess.run(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
                            capture_output=True, text=True, cwd=start).stdout.strip()
    # In a linked worktree the main working tree is the parent of the common .git folder.
    if common and pathlib.Path(common).name == ".git":
        return pathlib.Path(common).parent
    return pathlib.Path(top.stdout.strip())


def load_config(path):
    p = pathlib.Path(path) if path else ROOT / CONFIG_FILE
    if not p.exists():
        if path:
            sys.exit("config file not found: %s" % path)
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit("%s is not valid JSON: %s" % (p, e))


def private_words():
    info = pathlib.Path(git("rev-parse", "--path-format=absolute", "--git-common-dir") or ROOT / ".git") / "info"
    words = []
    for name in ("private-words.txt", "parole-private.txt"):
        try:
            lines = (info / name).read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        words += [r.strip() for r in lines if r.strip() and not r.lstrip().startswith("#")]
    if not words:
        return None
    return re.compile("|".join(re.escape(x) for x in sorted(set(words), key=len, reverse=True)), re.I)


def permission_rules():
    """The Bash and PowerShell allow rules of the project and of the user."""
    files = [ROOT / ".claude" / "settings.json", ROOT / ".claude" / "settings.local.json"]
    conf = os.environ.get("CLAUDE_CONFIG_DIR")
    files.append((pathlib.Path(conf) if conf else pathlib.Path.home() / ".claude") / "settings.json")
    out = []
    for f in files:
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for rule in (d.get("permissions") or {}).get("allow", []):
            m = re.match(r"^(Bash|PowerShell)\((.*)\)$", rule)
            if not m:
                continue
            pat = m.group(2)
            if pat.endswith(":*"):
                rx = re.escape(pat[:-2]) + ".*"
            else:
                rx = ".*".join(re.escape(x) for x in pat.split("*"))
            out.append((m.group(1), re.compile(rx + r"\Z", re.S)))
    return out


# ------------------------------------------------------------------- errors, commands

def compile_categories(extra):
    return [(re.compile(p, re.I), label) for p, label in list(extra) + CATEGORIES]


def normalize(s):
    s = re.sub(r"[A-Za-z]:[\\/][^\s'\"]*|/[a-z]/[^\s'\"]*", "<path>", s)
    s = re.sub(r"\b[0-9a-f]{7,}\b", "<id>", s)
    s = re.sub(r"\d+", "N", s)
    return short(s, 90)


def category(err, cats):
    for rx, label in cats:
        m = rx.search(err)
        if m:
            return label.format(*[short(g, 60) for g in m.groups()]) if m.groups() else label
    lines = [r for r in err.splitlines() if r.strip() and not r.startswith("Exit code")]
    head = err.splitlines()[0] if err.strip() else "(empty)"
    return "other: " + normalize(lines[0] if lines else head)


# Commands that read or touch up text: many and scattered, in sequences they would hide the
# steps that matter (build, test, commit).
READ_ONLY = {"grep", "rg", "sed", "awk", "cat", "head", "tail", "ls", "file", "wc", "find", "echo",
             "printf", "cut", "sort", "uniq", "diff", "cmp", "stat", "test", "[", "true", "sleep", "cd",
             "get-content", "select-string", "get-childitem", "write-output", "write-host"}
CD = re.compile(r"^\s*(cd|set-location)\s+(\"[^\"]*\"|'[^']*'|\S+)\s*(&&|;)\s*", re.I)
# -X and -W take a value (`python -I -X utf8 - <<EOF` is the form the base prescribes).
INLINE_PY = re.compile(r"\b(python[0-9.]*|py)(\.exe)?\s+(?:-[XW]\s+\S+\s+|-\S+\s+)*(-c\b|-\s*<<|<<|-\s*$)", re.I | re.M)
PY_WRITES = re.compile(r"\.write\(|write_text|write_bytes|open\([^)]*['\"][wa]b?['\"]|shutil\.(copy|move)|os\.remove|unlink\(")


def without_cd(cmd):
    return CD.sub("", cmd.strip())


def command_key(cmd):
    """The command reduced to its form (program, subcommand or script), to count repetitions
    without the arguments splitting them."""
    segs = pieces(cmd)
    if not segs:
        return "cd"
    s = re.sub(r"^(\w+=\S+\s+)+", "", segs[0])
    w = [x.strip("'\"&") for x in s.split()]
    w = [x for x in w if x]
    if not w:
        return "?"
    p = re.sub(r"^.*[\\/]", "", w[0]).lower()
    if p == "cmd" and len(w) > 2:   # cmd //c '.\build.bat dev' -> build.bat dev
        iw = w[2:]
        return re.sub(r"^.*[\\/]", "", iw[0]) + (" " + iw[1] if len(iw) > 1 and re.match(r"^\w+$", iw[1]) else "")
    if p in ("git", "gh", "npm", "pnpm", "yarn", "cargo", "go", "dotnet", "winget", "taskkill", "tasklist") and len(w) > 1:
        sub = [x for x in w[1:] if not x.startswith("-")]
        return p + (" " + sub[0] if sub else "") + (" " + sub[1] if p == "gh" and len(sub) > 1 else "")
    if re.match(r"^python[0-9.]*(\.exe)?$", p) or p in ("py", "powershell", "pwsh", "bash", "sh", "node"):
        script = next((x for x in w[1:] if re.search(r"\.(py|ps1|sh|bat|js|mjs)$", x, re.I)), None)
        if script:
            return re.sub(r"\.exe$", "", p) + " " + re.sub(r"^.*[\\/]", "", script)
        return re.sub(r"\.exe$", "", p) + " (inline code)"
    return p


# Commands that only read: Claude Code runs them without a rule, also as a piece of a compound
# command (https://code.claude.com/docs/en/permissions). An approximation of its own list:
# sed, awk and find are left out because they can write.
READS = {"grep", "rg", "cat", "head", "tail", "ls", "file", "wc", "echo", "printf", "cut", "sort",
         "uniq", "diff", "cmp", "stat", "test", "[", "true", "pwd", "get-content", "select-string",
         "get-childitem", "write-output", "write-host", "select-object", "measure-object"}
SPLIT = re.compile(r"\s*(?:&&|\|\||\|&|;|\||\n)\s*")


def pieces(cmd):
    """The pieces of a compound command, without cd and variable assignments."""
    segs = SPLIT.split(without_cd(cmd))
    return [x for x in segs if x and not re.match(r"^(cd\b|set-location\b|\$?\w+=\S*$)", x, re.I)]


def allowed(tool, cmd, rules):
    """Allowed without a prompt by the rules: the whole command matches a rule, or every piece of
    it (split at &&, ||, ;, |, newlines) matches a rule or only reads, as Claude Code checks a
    compound command. The split ignores quotes: an approximation."""
    def ok(c):
        return any(t == tool and rx.match(c) for t, rx in rules)
    if ok(without_cd(cmd)):
        return True
    ps = pieces(cmd)
    return bool(ps) and all(ok(x) or reads(x) for x in ps)


# A redirection to a file (> x, >> x, 2> x), not to /dev/null, $null, NUL or another descriptor.
WRITES_TO = re.compile(r">>?\s*(?!&|/dev/null\b|\$null\b|nul\b)\S", re.I)


def reads(piece):
    """The piece only reads: its program is in READS and it writes no file (a redirection, sort -o)."""
    w = piece.split()
    if not w or w[0].lower() not in READS or WRITES_TO.search(piece):
        return False
    return not (w[0].lower() == "sort" and any(a == "-o" or a.startswith(("-o", "--output")) for a in w[1:]))


# ------------------------------------------- writes from the shell to tracked files
#
# A shell command that rewrites a file of the repository, instead of an Edit or a Write: sed -i,
# perl -i, a redirection (> and >>), tee, a PowerShell cmdlet. Tracked = listed by `git ls-files`
# today, or touched by a commit of the cycle: a file created and deleted without a commit is not
# seen, and neither is a file inside a worktree (an approximation; the report says it).
REDIRECT = re.compile(r"(?<![=\-<>])>>?(?!&)\s*(\"[^\"]+\"|'[^']+'|[^\s\"'<>|;&]+)")
CMDLETS = {"set-content", "add-content", "out-file"}
HEREDOC = re.compile(r"<<-?\s*['\"]?([A-Za-z_]\w*)['\"]?")   # not <<< and not 1<<2
TOKENS = re.compile(r"\"[^\"]*\"|'[^']*'|\S+")


def shell_pieces(cmd, carry=True):
    """The pieces of a compound command, cut at &&, ||, ;, | and a new line when they are not inside
    quotes (a quote stays open across lines, so a message on several lines is one piece), without
    the text of here-documents and without comments. If a quote is still open at the end (a stray
    apostrophe, a PowerShell escaped quote), the command is read again with the quotes starting
    again at every line, so the damage stops at one line."""
    out, tag, cur, q = [], None, [], None
    for line in without_cd(cmd).split("\n"):
        if tag:   # inside a here-document or a PowerShell here-string: text, not commands
            ended = line.startswith(tag) if tag[0] in "'\"" else line.strip() == tag
            tag = None if ended else tag
            continue
        i = 0
        while i < len(line):
            ch = line[i]
            if q:
                q = None if ch == q else q
                cur.append(ch)
            elif ch == "@" and line[i + 1:i + 2] in ("'", '"') and not line[i + 2:].strip():
                tag = line[i + 1] + "@"   # a PowerShell here-string: its text may hold any quote
                cur.append(ch)
                break
            elif ch in "'\"":
                q = ch
                cur.append(ch)
            elif ch == "#" and (i == 0 or line[i - 1].isspace()):
                break   # a comment: the rest of the line
            elif ch == "<" and (i == 0 or line[i - 1] != "<") and not line.startswith("<<<", i) \
                    and HEREDOC.match(line, i) and line[:i].count("((") <= line[:i].count("))"):
                tag = HEREDOC.match(line, i).group(1)   # a here-document starts here, outside quotes
                cur.append(ch)   # (not inside $(( )) or (( )): there << is a shift
            elif ch in ";|" or line.startswith("&&", i):
                out.append("".join(cur))
                cur = []
                i += line.startswith("&&", i)   # the second "&"; "||" gives an empty piece, dropped
            else:
                cur.append(ch)
            i += 1
        if q and carry:
            cur.append("\n")   # the quote goes on in the next line
        else:
            q = None
            out.append("".join(cur))
            cur = []
    if q:
        return shell_pieces(cmd, False)
    out.append("".join(cur))
    return [x.strip().lstrip("&").strip() for x in out if x.strip()]


def mask_quotes(s):
    """The same text with the characters inside quotes replaced by NUL (the quotes stay): a `>`
    inside a message is not a redirection."""
    out, q = [], None
    for ch in s:
        if q:
            out.append(ch if ch == q else "\0")
            q = None if ch == q else q
        else:
            out.append(ch)
            q = ch if ch in "'\"" else None
    return "".join(out)


def tracked_path(tok, base):
    """The tracked file a word of a command names (relative to the folder `base`), else None."""
    t = tok.strip().strip("'\"").rstrip(";)").replace("\\", "/")
    if not t or t.startswith(("-", "$", "~")):
        return None
    t = re.sub(r"^/([A-Za-z])/", r"\1:/", t)     # Git Bash: /c/Users -> c:/Users
    if not re.match(r"^([A-Za-z]:)?/", t):
        t = posixpath.join(base or ROOT.as_posix(), t)
    t = posixpath.normpath(t)
    root = ROOT.as_posix()
    if t.lower().startswith(root.lower() + "/"):
        t = t[len(root) + 1:]
    elif re.match(r"^([A-Za-z]:)?/", t):
        return None
    return TRACKED.get(t.lower())


def join_dir(base, d):
    """The folder `d` names, from the folder `base` (a cd)."""
    d = d.strip("'\"").replace("\\", "/")
    d = re.sub(r"^/([A-Za-z])/", r"\1:/", d)
    return d if re.match(r"^([A-Za-z]:)?/", d) else posixpath.join(base or ROOT.as_posix(), d)


def shell_writes(cmd, cwd):
    """[(kind, tracked file)] written by a shell command: sed -i, perl -i, > and >>, tee, a
    PowerShell cmdlet."""
    base = (cwd or "").replace("\\", "/")
    m = CD.match(cmd.strip())
    if m:   # "cd folder && sed -i ...": the folder, as the command sees it
        base = join_dir(base, m.group(2))
    found = []
    for piece in shell_pieces(cmd):
        w = TOKENS.findall(re.sub(r"^(\w+=\S+\s+)+", "", piece))
        if not w:
            continue
        prog = re.sub(r"^.*[\\/]", "", w[0].strip("'\"")).lower()
        prog = re.sub(r"\.exe$", "", prog)
        args = w[1:]
        if prog in ("cd", "set-location", "pushd") and args:   # a later cd: the next pieces run there
            base = join_dir(base, args[0])
            continue
        kind = None
        if prog == "sed" and any(re.match(r"^-[bnErsuz]*i", a) or a.startswith("--in-place") for a in args):
            kind = "sed -i"
        elif prog == "perl" and any(re.match(r"^-[aclnpstuwW0-9]*i", a) for a in args):
            kind = "perl -i"
        elif prog == "tee":
            kind = "tee"
        elif prog in CMDLETS:
            kind = "PowerShell " + prog
        if kind:
            found += [(kind, f) for f in (tracked_path(a, base) for a in args) if f]
        for r in REDIRECT.finditer(mask_quotes(piece)):
            f = tracked_path(piece[r.start(1):r.end(1)], base)
            if f:
                found.append(("redirect", f))
    return found


def target_of(name, cmd, inp):
    """What a tool call was about, to say what a big result was: the command, the file, the pattern."""
    if cmd:
        return short(without_cd(cmd), 80)
    if inp.get("file_path"):
        return rel_path(inp["file_path"])
    for k in ("pattern", "url", "query", "description", "skill", "subagent_type"):
        if inp.get(k):
            return short(str(inp[k]), 80)
    return ""


# ------------------------------------------------------------------- the transcripts

def transcripts_base(arg):
    if arg:
        return pathlib.Path(arg)
    conf = os.environ.get("CLAUDE_CONFIG_DIR")
    return (pathlib.Path(conf) if conf else pathlib.Path.home() / ".claude") / "projects"


def first_cwd(folder):
    for f in sorted(folder.glob("*.jsonl")):
        for o in records(f):
            if o.get("cwd"):
                return o["cwd"]
    return None


def transcript_folders(base):
    """The folders of the project and of its worktrees. Claude Code names a folder after the
    session's working folder, with every character that is not a letter or a digit turned
    into "-": a prefix match also catches sibling folders ("app" and "app-old"), so the working
    folder written in the transcripts decides."""
    if not base.is_dir():
        return []
    code = re.sub(r"[^A-Za-z0-9]", "-", ROOT.as_posix()).lower()
    root = norm_path(ROOT.as_posix())
    out = []
    for d in sorted(base.iterdir()):
        name = d.name.lower()
        if not d.is_dir() or not name.startswith(code):
            continue
        cwd = first_cwd(d)
        if cwd is not None:
            c = norm_path(cwd)
            if c == root or c.startswith(root + "/"):
                out.append(d)
        elif name == code or name.startswith(code + "--claude-worktrees-"):
            out.append(d)
    return out


def longest(files):
    """One file per name, the biggest, in order of name. A session that moves to a worktree
    leaves a copy of its file in both folders, one the start of the other or identical (zw#19).
    The copies are not merged by record: if two ever diverged, the records that only the smaller
    one holds would be lost."""
    kept = {}
    for f in files:
        if f.name not in kept or f.stat().st_size > kept[f.name].stat().st_size:
            kept[f.name] = f
    return [kept[n] for n in sorted(kept)]


class Session:
    def __init__(self, sid, folder):
        self.sid = sid
        self.folder = folder
        self.title = None
        self.start = self.end = None
        self.resumed = False        # has records before the window
        self.copied = 0             # records copied from another session, not counted
        self.messages = []
        self.app_messages = 0       # messages written by the app's buttons, not counted above
        self.tools = collections.Counter()
        self.errors = collections.Counter()
        self.skills = collections.Counter()
        self.agents = collections.Counter()
        self.closing = None         # text of the assistant after the first call of `close`
        self.close_calls = 0        # calls of `close`: by Claude (Skill) or typed by the user (/zw:close)
        self.commands = []          # (key, command, allowed by the rules)
        self.inline_py = 0
        self.inline_py_writes = 0
        self.edits = collections.Counter()
        self.interruptions = 0
        self.decisions = collections.Counter()
        self.build = collections.Counter()
        self.cost = None
        self.models = collections.Counter()
        self.efforts = collections.Counter()
        # Per "model / effort" of the turn that made the call: calls, errors, hook blocks.
        self.by_run = collections.defaultdict(collections.Counter)
        self.versions = set()
        self.compactions = 0
        self.cycle_warnings = 0
        self.big_results = 0
        # Where the context went: Read results by file (calls, characters), the reads without
        # offset and limit, images, the biggest results, writes from the shell to tracked files.
        self.read_n = collections.Counter()
        self.read_chars = collections.Counter()
        self.whole_n = collections.Counter()
        self.whole_chars = collections.Counter()      # size of the biggest whole read of the file
        self.images = collections.Counter()           # by tool
        self.image_chars = 0                          # base64 characters of the images
        self.top = []                                 # (characters, tool, target)
        self.shell_writes = collections.Counter()     # (file, kind) -> times
        # Tokens: every answer has its usage, written on several lines with the same id: it
        # counts once.
        self.tok = collections.Counter()
        self.sub_tok = collections.Counter()
        self.contexts = []          # context of each turn of the main conversation
        self.ids = set()
        self.sub = 0
        self.sub_tools = 0
        self.sub_errors = 0

    @property
    def reads(self):
        return sum(self.read_n.values())

    @property
    def rereads(self):
        return self.reads - len(self.read_n)

    @property
    def whole_reads(self):
        return sum(self.whole_n.values())

    @property
    def peak(self):
        return max(self.contexts) if self.contexts else 0

    @property
    def over(self):
        return sum(c > OVER for c in self.contexts)


def is_close(skill):
    """The skill `close`, with or without the name of the plugin in front (zw:close)."""
    return (skill or "").split(":")[-1] == "close"


def closings(ss):
    """The sessions that called `close`: for each fixed heading, those whose messages after the
    first call never have it, and the sessions that called `close` more than once."""
    done = [s for s in ss if s.closing is not None]
    missing = {}
    for name, pat in CLOSE_TITLES:
        rx = re.compile(pat, re.I)
        missing[name] = [s.sid[:8] for s in done if not rx.search(s.closing)]
    again = [s.sid[:8] for s in done if s.close_calls > 1]
    return {"sessions": len(done), "missing": missing, "repeated": again}


SYSREM = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
CMDNAME = re.compile(r"<command-name>(.*?)</command-name>", re.S)
CMDARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)
# Messages that a button of the desktop app writes in the user's name (apply the findings of
# /code-review, commit, retry after an error). Their record is the same as a typed one
# (origin human, promptSource sdk), so only the text at the start tells them apart. The texts
# are those seen in transcripts: in another language of the app they are not recognised.
APP_MESSAGE = re.compile(r"Apply (these \d+ code-review findings|this code-review finding) with the minimal edit"
                         r"|Esegui il commit delle modifiche (dell|nell)\u2019albero di lavoro"
                         r"|Si \u00e8 verificato un problema mentre stavi lavorando\.")


def human_message(o):
    """The text written by the user, without the system reminders; None when the record is not
    theirs. A message sent while Claude is working is not a user record but an attachment of
    type queued_command."""
    if o.get("isMeta") or o.get("isSidechain") or o.get("isCompactSummary"):
        return None
    queued = o.get("attachment") or {}
    if o.get("type") == "attachment" and queued.get("type") == "queued_command":
        kind, content = (queued.get("origin") or {}).get("kind"), queued.get("prompt")
    elif o.get("type") == "user":
        kind = (o.get("origin") or {}).get("kind")
        kind = "human" if o.get("turnOrigin") == "human" else kind
        content = (o.get("message") or {}).get("content")
    else:
        return None
    if kind != "human":
        return None
    if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return None
    t = text_of(content)
    m = CMDNAME.search(t)
    if m:   # a command such as /release: its name with the arguments
        a = CMDARGS.search(t)
        return (m.group(1).strip() + " " + (a.group(1).strip() if a else "")).strip()
    t = SYSREM.sub("", t).strip()
    return t or None


def measure_result(s, b, name, cmd, inp, cwd, size):
    """Where the context went, from one tool result `b` of `size` characters: images, Read by
    file, the biggest results, writes from the shell to tracked files."""
    blocks = [x for x in (b.get("content") if isinstance(b.get("content"), list) else [])
              if isinstance(x, dict) and x.get("type") == "image"]
    if blocks:
        s.images[name] += len(blocks)
        s.image_chars += sum(len((x.get("source") or {}).get("data") or "") for x in blocks)
    if b.get("is_error"):
        return
    if size:
        s.top.append((size, name, target_of(name, cmd, inp)))
        if len(s.top) > 4 * TOP_RESULTS:
            s.top = heapq.nlargest(TOP_RESULTS, s.top)
    if name == "Read" and inp.get("file_path") and not blocks:
        p = rel_path(inp["file_path"])
        s.read_n[p] += 1
        s.read_chars[p] += size
        if not inp.get("offset") and not inp.get("limit"):   # the whole file
            s.whole_n[p] += 1
            s.whole_chars[p] = max(s.whole_chars[p], size)
    elif cmd:
        for kind, f in shell_writes(cmd, cwd):
            s.shell_writes[(f, kind)] += 1


def examine(path, s, lo, hi, rules, cats, build, sub=False):
    uses = {}           # tool_use_id -> (name, command, model / effort of the turn, input, folder)
    inside = False
    for o in records(path):
        t = o.get("type")
        if t == "custom-title":
            s.title = o.get("customTitle") or s.title
        if t == "cost-state" and not sub:
            s.cost = o.get("totalCostUSD")
        # A side chat or a fork starts with a copy of the other session's records, which keep
        # its id: they are counted there, not twice (in the 1.0.0-beta.12 of [z]f a side chat
        # repeated 61.7 M tokens and 31 turns over 400k).
        rs = o.get("sessionId")
        if rs and rs != s.sid:
            s.copied += not sub
            continue
        ts = o.get("timestamp")
        if not ts:
            continue
        w = when(ts)
        if w < lo:
            s.resumed = s.resumed or not sub
            continue
        if w > hi:
            continue
        inside = True
        if not sub:
            s.start = min(s.start or w, w)
            s.end = max(s.end or w, w)
            if o.get("version"):
                s.versions.add(o["version"])
            if t == "system" and "compact" in (o.get("subtype") or ""):
                s.compactions += 1
            m = human_message(o)
            if m and APP_MESSAGE.match(m):
                s.app_messages += 1
            elif m:
                s.messages.append((w, m))
                if is_close(m.split()[0].lstrip("/")) and m.startswith("/"):
                    s.close_calls += 1
                    if s.closing is None:
                        s.closing = ""
        att = o.get("attachment") or {}
        # the warnings of zw's cycle check (hooks/ciclo.py), in the session or its subagents
        if att.get("type") == "hook_additional_context":
            s.cycle_warnings += sum("zw cycle check" in str(x) for x in att.get("content") or [])
        msg = o.get("message") or {}
        run = None
        if t == "assistant" and not sub:
            model = msg.get("model") or ""
            model = re.sub(r"^claude-", "", model) if model and not model.startswith("<") else "?"
            run = "%s / %s" % (model, o.get("effort") or "?")
        u = msg.get("usage")
        if t == "assistant" and isinstance(u, dict) and msg.get("id") not in s.ids:
            s.ids.add(msg.get("id"))
            read = u.get("cache_read_input_tokens") or 0
            written = (u.get("input_tokens") or 0) + (u.get("cache_creation_input_tokens") or 0)
            tk = s.sub_tok if sub else s.tok
            tk["read"] += read
            tk["written"] += written
            tk["output"] += u.get("output_tokens") or 0
            tk["turns"] += 1
            if not sub:
                if read + written:
                    s.contexts.append(read + written)
                if msg.get("model") and not msg["model"].startswith("<"):
                    s.models[msg["model"]] += 1
                if o.get("effort"):
                    s.efforts[o["effort"]] += 1
        content = msg.get("content")
        if not isinstance(content, list):
            continue
        for b in content:
            if not isinstance(b, dict):
                continue
            if b.get("type") == "text" and t == "assistant" and not sub and s.closing is not None:
                s.closing += "\n" + (b.get("text") or "")
            if b.get("type") == "tool_use":
                name, inp = b.get("name", "?"), b.get("input") or {}
                if sub:
                    s.sub_tools += 1
                    continue
                s.tools[name] += 1
                cmd = inp.get("command") if name in ("Bash", "PowerShell") else None
                uses[b.get("id")] = (name, cmd, run, inp, o.get("cwd"))
                s.by_run[run or "?"]["calls"] += 1
                if name == "Skill":
                    s.skills[inp.get("skill", "?")] += 1
                    if is_close(inp.get("skill")):
                        s.close_calls += 1
                        if s.closing is None:
                            s.closing = ""
                elif name in ("Agent", "Task"):
                    s.agents[inp.get("subagent_type") or "general-purpose"] += 1
                elif name in ("Edit", "Write", "MultiEdit", "NotebookEdit") and inp.get("file_path"):
                    s.edits[rel_path(inp["file_path"])] += 1
                elif cmd:
                    s.commands.append((command_key(cmd), cmd, allowed(name, cmd, rules)))
                    if INLINE_PY.search(cmd):
                        s.inline_py += 1
                        s.inline_py_writes += bool(PY_WRITES.search(cmd))
            elif b.get("type") == "tool_result":
                text = text_of(b.get("content"))
                if sub:
                    s.sub_errors += bool(b.get("is_error"))
                    continue
                s.big_results += len(text) > BIG_RESULT
                name, cmd, run, inp, cwd = uses.get(b.get("tool_use_id"), ("?", None, None, {}, None))
                measure_result(s, b, name, cmd, inp, cwd, len(text))
                if build and cmd and build[0].search(cmd):
                    s.build["runs"] += 1
                    if b.get("is_error"):
                        s.build["failed"] += 1
                    if build[1] and build[1].search(text):
                        s.build["with warnings"] += 1
                if b.get("is_error"):
                    k = category(text, cats)
                    s.errors[k] += 1
                    s.by_run[run or "?"]["errors"] += 1
                    s.by_run[run or "?"]["hook blocks"] += k.startswith("hook")
            elif b.get("type") == "text" and "[Request interrupted by user" in b.get("text", ""):
                s.interruptions += 1
        d = o.get("permissionDecision")
        if isinstance(d, dict) and not sub:
            s.decisions["%s/%s" % (d.get("decision"), d.get("reasonType") or d.get("source"))] += 1
    return inside


COPIES = []     # sessions left out because they only copy another one


def sessions(folders, lo, hi, rules, cats, build):
    found = []
    for f in longest(f for d in folders for f in d.glob("*.jsonl")):
        s = Session(f.stem, f.parent.name)
        if not examine(f, s, lo, hi, rules, cats, build):
            continue
        if s.copied and not s.tok["turns"] and not s.messages and not s.app_messages:
            COPIES.append(s)    # only a copy of another session: nothing of its own to count
            continue
        # From every folder: a subagent can be next to a copy that was not kept.
        for sf in longest(sf for d in folders for sf in (d / f.stem / "subagents").glob("*.jsonl")):
            if examine(sf, s, lo, hi, rules, cats, build, sub=True):
                s.sub += 1
        found.append(s)
    found.sort(key=lambda s: s.start or lo)
    return found


def memory_size(folders):
    total, files, index = 0, 0, 0
    for folder in folders:
        mem = folder / "memory"
        if mem.is_dir():
            for f in mem.rglob("*"):
                if f.is_file():
                    total += f.stat().st_size
                    files += 1
                    if f.name == "MEMORY.md":
                        index += len(f.read_text(encoding="utf-8", errors="replace").splitlines())
    return {"bytes": total, "files": files, "index_lines": index}


# ---------------------------------------------------------------------------- git

def resolve_tag(v):
    """The tag of a version: the name as given, with or without a `v`, or a tag that has a prefix
    in front (the name of the app: `z-f-v1.0.0`). Several prefixed tags end with the version:
    stop with the list, the user gives the full tag."""
    bare = v.lstrip("v")
    if not bare:
        return None
    for t in (v, "v" + bare, bare):
        if git("rev-parse", "-q", "--verify", "refs/tags/" + t):
            return t
    found = [t for t in git("tag", "--list").split()
             if any(t.endswith(sep + x) for sep in "-_/" for x in ("v" + bare, bare))]
    if len(found) > 1:
        sys.exit("several tags end with %s: %s; give the full tag" % (v, ", ".join(sorted(found))))
    return found[0] if found else None


def tag_date(t):
    d = git("for-each-ref", "--format=%(creatordate:iso-strict)", "refs/tags/" + t)
    return when(d) if d else None


def tag_end(t):
    """Where the commits of a tag's cycle end: the last commit after the tag, up to HEAD, made
    no later than the tag itself (the tag is on the last commit of what is released, and the
    closing commits of the session can come before the tag is made); else the tag. Only the
    first-parent line is looked at: a commit of a side branch merged later can be newer than the
    closing, and the range up to it would leave the main line out."""
    d = tag_date(t)
    later = git("rev-list", "-1", "--abbrev-commit", "--first-parent", "--ancestry-path",
                "--before=" + d.isoformat(), "%s..HEAD" % t) if d else ""
    return later or t


def cycle(a, previous):
    """The window, the git range and the name of the cycle. Annotated tags carry the moment of
    the release; commit dates say when the work was ready."""
    now = dt.datetime.now(dt.timezone.utc)
    if a.since:
        lo = parse_date(a.since)
        hi = parse_date(a.until) if a.until else now
        name = a.version or lo.astimezone().strftime("%Y-%m-%d")
        return dict(name=name, lo=lo, hi=hi, rev=None, label="from %s" % a.since)
    # By tag date, newest first, not by name: the name can change between two versions
    # (`z-f-v1.0` then `v1.1`) and the order by name puts them the wrong way round. The name
    # decides only a tie (two tags made in the same second).
    tags = git("tag", "--sort=-v:refname", "--sort=-creatordate").split()
    if not a.version and not tags:
        if previous:
            lo = when(previous["cycle"]["until"])
            return dict(name=lo.astimezone().strftime("%Y-%m-%d"), lo=lo, hi=now, rev=None,
                        label="from the end of the previous cycle (%s)" % previous["cycle"]["name"])
        sys.exit("no tags in this repository: give the start of the cycle with --since YYYY-MM-DD")
    v = a.version or tags[0]
    vt = resolve_tag(v)
    if a.previous:
        pt = resolve_tag(a.previous)
        if not pt:
            sys.exit("tag %s does not exist" % a.previous)
    else:
        older = tags[tags.index(vt) + 1:] if vt else tags
        if not older:
            sys.exit("no tag before %s: use --since" % v)
        pt = older[0]
    lo = tag_date(pt)
    hi = tag_date(vt) if vt else None
    end = vt or "HEAD"
    if hi is None:   # version not released yet: the cycle reaches now
        hi = now
    # The name is the version without the prefix of the tag (`z-f-v1.0` and `release/v1.0` give
    # `1.0`): the same cycle gets one name, and the name of its files has no `/`. The version is
    # the first `N.N...` that runs to the end after a separator, so a number in the prefix
    # (`app-2-v1.0`, `x_2024_v1.0`) is not taken for it; without a dot, the first number.
    name = v
    if not re.match(r"v?\d", v):
        m = (re.search(r"[-_/](v?\d+(?:\.\d+)+(?:[-+].*)?)$", v)
             or re.search(r"[-_/](v?\d.*)$", v))
        name = m.group(1) if m else v
    # The commits follow the window of the sessions, which ends at the tag's date; the next cycle
    # starts from the same commit, so none is counted twice or lost.
    rev = "%s..%s" % (tag_end(pt), tag_end(vt) if vt else end)
    return dict(name=name.lstrip("v").replace("/", "-"), lo=lo, hi=hi, rev=rev,
                label="%s → %s" % (pt, vt or "now (tag not created yet)"))


def history(c):
    if c["rev"]:
        rng = c["rev"]
        log = git("-c", "core.quotepath=false", "log", "--reverse", "--no-merges", "--format=@@%h\t%cI\t%s", "--name-only", rng)
        stat = git("diff", "--shortstat", rng)
    else:
        rng = "commits from %s to %s" % (local(c["lo"]), local(c["hi"]))
        args = ["--since=" + c["lo"].isoformat(), "--until=" + c["hi"].isoformat(), "HEAD"]
        log = git("-c", "core.quotepath=false", "log", "--reverse", "--no-merges", "--format=@@%h\t%cI\t%s", "--name-only", *args)
        first = git("rev-list", "-1", "--before=" + c["lo"].isoformat(), "HEAD") or EMPTY_TREE
        last = git("rev-list", "-1", "--until=" + c["hi"].isoformat(), "HEAD")
        stat = git("diff", "--shortstat", first, last) if last else ""
    commits, files = [], collections.defaultdict(list)
    for line in log.splitlines():
        if line.startswith("@@"):
            h, d, subj = line[2:].split("\t", 2)
            commits.append([h, d, subj, []])
        elif line.strip() and commits:
            commits[-1][3].append(line.strip())
            files[line.strip()].append(commits[-1][0])
    return rng, commits, files, stat


def closed_prompts(c):
    """The prompts of the queues closed in the cycle: prompt files (PROMPT_FILE) removed by a
    commit."""
    if c["rev"]:
        args = [c["rev"]]
    else:
        args = ["--since=" + c["lo"].isoformat(), "--until=" + c["hi"].isoformat(), "HEAD"]
    log = git("-c", "core.quotepath=false", "log", "--no-merges", "--diff-filter=D", "--name-only", "--format=", *args)
    return sorted({x.strip() for x in log.splitlines() if PROMPT_FILE.match(x.strip())})


def skip_checks(c):
    """The commits of the cycle that skip zw's cycle check with a `Skip-checks:` line."""
    args = [c["rev"]] if c["rev"] else ["--since=" + c["lo"].isoformat(), "--until=" + c["hi"].isoformat(), "HEAD"]
    return len(git("log", "--format=%h", "--extended-regexp", "--grep=^Skip-checks: *[^ ]", *args).split())


# --------------------------------------------------------------------------- totals

def totals(c, ss, commits, mem, closed):
    tk, stk, errs, skills, agents = (collections.Counter() for _ in range(5))
    contexts, peaks, firsts = [], [], []
    for s in ss:
        tk.update(s.tok)
        stk.update(s.sub_tok)
        errs.update(s.errors)
        skills.update(s.skills)
        agents.update(s.agents)
        contexts += s.contexts
        if s.contexts:
            peaks.append(s.peak)
            if not s.resumed:
                firsts.append(s.contexts[0])
    ctx_sum = sum(contexts) or 1
    over_tok = sum(x for x in contexts if x > OVER)
    tool_calls = sum(sum(s.tools.values()) for s in ss)
    n_err = sum(errs.values())
    old = [s for s in ss if s.resumed]
    runs = collections.defaultdict(collections.Counter)
    for s in ss:
        for k, v in s.by_run.items():
            runs[k].update(v)
            runs[k]["sessions"] += 1
    by_run = {k: dict(v, errors_per_100_calls=round(100 * v["errors"] / v["calls"], 2) if v["calls"] else 0)
              for k, v in sorted(runs.items(), key=lambda kv: -kv[1]["calls"])}
    no_cost = [s.sid[:8] for s in ss if s.cost is None]
    cl = closings(ss)
    # Per file, over all the sessions: Read calls, re-reads (calls after the first in a session),
    # whole reads, characters.
    fr = {}
    for s in ss:
        for f, n in s.read_n.items():
            d = fr.setdefault(f, {"reads": 0, "rereads": 0, "whole": 0, "chars": 0, "whole_chars": 0, "sessions": 0})
            d["reads"] += n
            d["rereads"] += n - 1
            d["whole"] += s.whole_n[f]
            d["chars"] += s.read_chars[f]
            d["whole_chars"] = max(d["whole_chars"], s.whole_chars[f])
            d["sessions"] += 1
    top_files = [dict(file=clean(f), **d) for f, d in sorted(fr.items(), key=lambda kv: -kv[1]["chars"])[:TOP]]
    whole = sorted(((n, s.sid[:8], f, s.whole_n[f]) for s in ss for f, n in s.whole_chars.items()), reverse=True)
    top_results = sorted(((n, s.sid[:8], tool, tg) for s in ss for n, tool, tg in s.top), reverse=True)[:TOP_RESULTS]
    sw = collections.defaultdict(lambda: {"times": 0, "kinds": collections.Counter(), "sessions": set()})
    for s in ss:
        for (f, kind), n in s.shell_writes.items():
            sw[f]["times"] += n
            sw[f]["kinds"][kind] += n
            sw[f]["sessions"].add(s.sid[:8])
    shell_files = [{"file": clean(f), "times": d["times"], "kinds": dict(d["kinds"]), "sessions": sorted(d["sessions"])}
                   for f, d in sorted(sw.items(), key=lambda kv: -kv[1]["times"])]
    images = collections.Counter()
    for s in ss:
        images.update(s.images)
    per_session = [{"id": s.sid[:8], "read_calls": s.reads, "files_read": len(s.read_n),
                    "rereads": s.rereads, "whole_reads": s.whole_reads,
                    "read_chars": sum(s.read_chars.values()), "images": sum(s.images.values()),
                    "shell_writes": sum(s.shell_writes.values())} for s in ss]
    return {
        "cycle": {"name": c["name"], "label": c["label"], "since": c["lo"].isoformat(), "until": c["hi"].isoformat()},
        "collected": dt.datetime.now(dt.timezone.utc).isoformat(),
        "sessions": len(ss),
        "resumed": sum(s.resumed for s in ss),
        "resumed_read": sum(s.tok["read"] for s in old),
        "resumed_turns_over": sum(s.over for s in old),
        "copied_records": sum(s.copied for s in ss + COPIES),
        "copied_sessions": sum(bool(s.copied) for s in ss + COPIES),
        "copy_only_sessions": [s.sid[:8] for s in COPIES],
        "subagents": sum(s.sub for s in ss),
        "user_messages": sum(len(s.messages) for s in ss),
        "app_messages": sum(s.app_messages for s in ss),
        "tool_calls": tool_calls,
        "sub_tool_calls": sum(s.sub_tools for s in ss),
        "errors": n_err,
        "errors_per_100_calls": round(100 * n_err / tool_calls, 2) if tool_calls else 0,
        "sub_errors": sum(s.sub_errors for s in ss),
        "hook_blocks": sum(n for k, n in errs.items() if k.startswith("hook")),
        "permission_denied": sum(n for k, n in errs.items() if k.startswith("permission")),
        "interruptions": sum(s.interruptions for s in ss),
        "compactions": sum(s.compactions for s in ss),
        "inline_python": sum(s.inline_py for s in ss),
        "inline_python_writes": sum(s.inline_py_writes for s in ss),
        "big_results": sum(s.big_results for s in ss),
        "read_calls": sum(s.reads for s in ss),
        "files_read": len(fr),
        "rereads": sum(s.rereads for s in ss),
        "read_chars": sum(sum(s.read_chars.values()) for s in ss),
        "whole_reads": sum(s.whole_reads for s in ss),
        "whole_read_chars": sum(sum(s.whole_chars.values()) for s in ss),
        "images": sum(images.values()),
        "image_chars": sum(s.image_chars for s in ss),
        "images_by_tool": dict(images.most_common()),
        "shell_writes": sum(d["times"] for d in shell_files),
        "shell_write_files": shell_files,
        "top_read_files": top_files,
        "whole_reads_biggest": [{"session": sid, "file": clean(f), "chars": n, "times": k} for n, sid, f, k in whole[:TOP]],
        "top_results": [{"session": sid, "tool": tool, "target": clean(tg), "chars": n} for n, sid, tool, tg in top_results],
        "per_session_reads": per_session,
        "tokens": dict(tk),
        "sub_tokens": dict(stk),
        "context_mean": sum(contexts) // len(contexts) if contexts else 0,
        "context_first_median": int(statistics.median(firsts)) if firsts else 0,
        "peak_median": int(statistics.median(peaks)) if peaks else 0,
        "peak_max": max(peaks) if peaks else 0,
        "sessions_over": sum(p > OVER for p in peaks),
        "turns_over": sum(x > OVER for x in contexts),
        "turns_over_pct": round(100 * sum(x > OVER for x in contexts) / len(contexts), 1) if contexts else 0,
        "tokens_over_pct": round(100 * over_tok / ctx_sum, 1),
        "cost_usd": round(sum(s.cost or 0 for s in ss), 2),
        "cost_missing": no_cost,
        "by_model_effort": by_run,
        "commits": len(commits),
        "read_per_commit": tk["read"] // len(commits) if commits else 0,
        "closed_prompts": len(closed),
        "cycle_warnings": sum(s.cycle_warnings for s in ss),
        "skip_checks": skip_checks(c),
        "read_per_prompt": tk["read"] // len(closed) if closed else 0,
        "memory": mem,
        "error_categories": dict(errs.most_common()),
        "skills": dict(skills.most_common()),
        "agents": dict(agents.most_common()),
        "closing_sessions": cl["sessions"],
        "closing_no_point_by_point": len(cl["missing"]["point by point"]),
        "closing_no_not_verified": len(cl["missing"]["not verified"]),
        "closing_no_retrospective": len(cl["missing"]["retrospective"]),
        "closing_repeated": len(cl["repeated"]),
    }


COMPARE = [
    ("sessions", "sessions"), ("user messages", "user_messages"), ("tool calls", "tool_calls"),
    ("errors", "errors"), ("errors per 100 calls", "errors_per_100_calls"), ("hook blocks", "hook_blocks"),
    ("permission errors", "permission_denied"), ("interruptions", "interruptions"),
    ("inline Python", "inline_python"), ("compactions", "compactions"), ("big tool results", "big_results"),
    ("tokens read", ("tokens", "read")), ("tokens out", ("tokens", "output")),
    ("subagent tokens read", ("sub_tokens", "read")), ("commits", "commits"),
    ("tokens read per commit", "read_per_commit"), ("closed prompts", "closed_prompts"),
    ("tokens read per closed prompt", "read_per_prompt"),
    ("Read calls", "read_calls"), ("re-reads of a file", "rereads"), ("whole-file reads", "whole_reads"),
    ("characters read by Read", "read_chars"), ("images in results", "images"),
    ("shell writes to tracked files", "shell_writes"), ("mean context", "context_mean"),
    ("first-turn context (median)", "context_first_median"), ("peak (max)", "peak_max"),
    ("turns over %dk" % (OVER // 1000), "turns_over"), ("tokens over %dk, %%" % (OVER // 1000), "tokens_over_pct"),
    ("memory bytes", ("memory", "bytes")),
    ("sessions that called `close`", "closing_sessions"),
    ("closings without «point by point»", "closing_no_point_by_point"),
    ("closings without «not verified»", "closing_no_not_verified"),
    ("closings without «retrospective»", "closing_no_retrospective"),
    ("sessions with `close` more than once", "closing_repeated"),
    ("cycle check warnings", "cycle_warnings"),
    ("commits with Skip-checks", "skip_checks"),
]


def pick(d, k):
    if isinstance(k, tuple):
        return (d.get(k[0]) or {}).get(k[1], 0)
    return d.get(k, 0)


def has(d, k):
    if isinstance(k, tuple):
        return k[0] in d   # the section is there; a count of zero may be missing from it
    return k in d


def fmt(n):
    if isinstance(n, float):
        return "%g" % n
    return mega(n) if isinstance(n, int) and n >= 10_000 else str(n)


def find_previous(out, current_name, until=None):
    """The data of the previous cycle: the latest one in the output folder that ends before
    this one ends."""
    best = None
    for f in out.glob("*-data.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
            end = when(d["cycle"]["until"])
        except (OSError, ValueError, KeyError):
            continue
        if d["cycle"]["name"] == current_name or (until and end > until):
            continue
        if best is None or end > when(best["cycle"]["until"]):
            best = d
    return best


# ---------------------------------------------------------------------------- report

def write(c, ss, tot, prev, commits, files, rng, stat, config):
    L = []
    a = L.append
    a("# Cycle data: %s" % c["name"])
    a("")
    a("Window: %s → %s (%s). Collected %s by `zw:review`. Private file: it stays out of the "
      "repository." % (local(c["lo"]), local(c["hi"]), c["label"], dt.datetime.now().strftime("%Y-%m-%d %H:%M")))
    a("")
    a("## Summary")
    a("")
    tk, stk = collections.Counter(tot["tokens"]), collections.Counter(tot["sub_tokens"])
    a("- Sessions: %d (resumed from before the cycle: %d); subagents: %d" % (tot["sessions"], tot["resumed"], tot["subagents"]))
    if tot["resumed"]:
        a("- Of the totals below, in the resumed sessions (work of the cycle before, inside the "
          "window): %s read, %d turns over %dk" % (mega(tot["resumed_read"]), tot["resumed_turns_over"], OVER // 1000))
    if tot["copied_records"]:
        a("- Records copied from another session (side chats, forks), not counted: %d in %d sessions%s"
          % (tot["copied_records"], tot["copied_sessions"],
             "; left out, only a copy: " + ", ".join(tot["copy_only_sessions"]) if tot["copy_only_sessions"] else ""))
    a("- User messages: %d%s" % (tot["user_messages"],
        " (plus %d from the app's buttons)" % tot["app_messages"] if tot["app_messages"] else ""))
    a("- Tool calls: %d (plus %d in subagents); errors: %d (plus %d in subagents), %s per 100 calls"
      % (tot["tool_calls"], tot["sub_tool_calls"], tot["errors"], tot["sub_errors"], tot["errors_per_100_calls"]))
    a("- Hook blocks: %d; permission errors: %d; interruptions: %d; compactions: %d"
      % (tot["hook_blocks"], tot["permission_denied"], tot["interruptions"], tot["compactions"]))
    a("- Inline Python: %d commands (%d of them write files); tool results over %dk characters: %d"
      % (tot["inline_python"], tot["inline_python_writes"], BIG_RESULT // 1000, tot["big_results"]))
    a("- Read: %d calls on %d files, %d of them re-reads of a file already read in the session; %d whole-file "
      "reads (no offset or limit); %s characters; images in results: %d; shell writes to tracked files: %d"
      % (tot["read_calls"], tot["files_read"], tot["rereads"], tot["whole_reads"], chars(tot["read_chars"]),
         tot["images"], tot["shell_writes"]))
    a("- Tokens: %s read from cache, %s written, %s out, in %d turns (subagents: %s read, %s out, %d turns)"
      % (mega(tk["read"]), mega(tk["written"]), mega(tk["output"]), tk["turns"], mega(stk["read"]),
         mega(stk["output"]), stk["turns"]))
    a("- Context: mean %s per turn, first turn %s (median of new sessions), peak %s (median %s); "
      "turns over %dk: %d (%s%% of the turns, %s%% of the context tokens) in %d sessions"
      % (mega(tot["context_mean"]), mega(tot["context_first_median"]), mega(tot["peak_max"]), mega(tot["peak_median"]),
         OVER // 1000, tot["turns_over"], tot["turns_over_pct"], tot["tokens_over_pct"], tot["sessions_over"]))
    missing = tot.get("cost_missing") or []
    if tot["cost_usd"] and missing:
        a("- Cost recorded by the sessions: partial, %.2f $ from %d sessions of %d; not recorded in %s "
          "(compare tokens). For resumed sessions it is the whole cost, also from before the cycle"
          % (tot["cost_usd"], tot["sessions"] - len(missing), tot["sessions"], ", ".join(missing)))
    elif tot["cost_usd"]:
        a("- Cost recorded by the sessions: %.2f $ (for resumed sessions it is the whole cost, also "
          "from before the cycle)" % tot["cost_usd"])
    else:
        a("- Cost: not recorded in the transcripts (compare tokens)")
    m = tot["memory"]
    a("- Claude Code memory of the project: %d files, %s bytes, MEMORY.md %d lines" % (m["files"], m["bytes"], m["index_lines"]))
    a("- Git (%s): %d commits; %s; %s tokens read per commit; %d prompts closed, %s tokens read per closed prompt"
      % (rng, len(commits), stat or "no difference", mega(tot["read_per_commit"]), tot["closed_prompts"],
         mega(tot["read_per_prompt"]) if tot["closed_prompts"] else "-"))
    a("- Cycle check of zw: %d warnings at a close, %d commits with `Skip-checks:`"
      % (tot["cycle_warnings"], tot["skip_checks"]))
    a("")
    if tot.get("by_model_effort"):
        a("By model and effort of the turn that made the call (`effort` of the `assistant` record; "
          "subagents left out):")
        a("")
        L += table(["model / effort", "sessions", "tool calls", "errors", "per 100 calls", "hook blocks"],
                   [[k, v.get("sessions", 0), v.get("calls", 0), v.get("errors", 0), v["errors_per_100_calls"],
                     v.get("hook blocks", 0)] for k, v in tot["by_model_effort"].items()])
        a("")

    if prev:
        a("## Compared with the previous cycle (%s)" % prev["cycle"]["name"])
        a("")
        a("For the proposals of the previous review: each one names the number it should move.")
        a("")
        rows = []
        for label, k in COMPARE:
            p, n = pick(prev, k), pick(tot, k)
            if not has(prev, k):    # a measure the previous cycle's data file did not have yet
                rows.append([label, "n/a", fmt(n), "-"])
                continue
            rows.append([label, fmt(p), fmt(n), ("%+.0f%%" % (100.0 * (n - p) / p)) if p else "-"])
        L += table(["measure", prev["cycle"]["name"], c["name"], "change"], rows)
        a("")
        pc, nc = prev.get("error_categories", {}), tot["error_categories"]
        keys = sorted(set(pc) | set(nc), key=lambda k: -(nc.get(k, 0) + pc.get(k, 0)))[:20]
        L += table(["error category", prev["cycle"]["name"], c["name"]], [[clean(k), pc.get(k, 0), nc.get(k, 0)] for k in keys]) if keys else ["no errors in either cycle"]
        a("")

    a("## Sessions")
    a("")
    a("Cloud sessions and sessions on other computers leave no transcripts here.")
    a("")
    rows = []
    has_cost = bool(tot["cost_usd"])   # a session without the record shows "-"
    for s in ss:
        rows.append([s.sid[:8], clean(short(s.title or "(no title)", 50)), local(s.start), local(s.end),
                     len(s.messages), sum(s.tools.values()), sum(s.errors.values()), s.sub,
                     mega(s.tok["read"]) + (" *" if s.resumed else ""), mega(s.tok["output"]),
                     mega(sum(s.contexts) // len(s.contexts)) if s.contexts else "-", mega(s.peak), s.over,
                     s.compactions, mega(s.sub_tok["read"]) if s.sub_tok else "-",
                     ", ".join(re.sub(r"^claude-", "", k) for k, _ in s.models.most_common(2)) or "-",
                     ", ".join(k for k, _ in s.efforts.most_common(2)) or "-"]
                    + (["%.2f" % s.cost if s.cost else "-"] if has_cost else [])
                    + [", ".join("%s %d" % kv for kv in s.skills.most_common()) or "-"])
    L += table(["id", "title", "start", "end", "msg", "tools", "errors", "sub", "read", "out", "mean ctx",
                "peak", ">%dk" % (OVER // 1000), "compact", "read sub", "model", "effort"] + (["cost $"] if has_cost else []) + ["skills"], rows)
    a("")
    a("`read`: tokens read from cache (the context read again at every turn, the biggest item); "
      "`mean ctx` and `peak`: context per turn; `>%dk`: turns beyond that size. `*` session resumed "
      "from before the cycle: only the numbers inside the window." % (OVER // 1000))
    a("")

    a("## Skills, commands and subagents")
    a("")
    slash = collections.Counter()
    for s in ss:
        for _, msg in s.messages:
            if msg.startswith("/"):
                slash[msg.split()[0]] += 1
    a("- Skills called by Claude: " + (", ".join("`%s` %d" % kv for kv in tot["skills"].items()) or "none"))
    a("- Commands typed by the user: " + (", ".join("`%s` %d" % kv for kv in slash.most_common()) or "none"))
    a("- Subagents by type: " + (", ".join("`%s` %d" % kv for kv in tot["agents"].items()) or "none"))
    versions = sorted(set().union(*[s.versions for s in ss])) if ss else []
    a("- Claude Code versions: " + (", ".join(versions) or "not recorded"))
    cl = closings(ss)
    if cl["sessions"]:
        a("- Closings (sessions that called `close`): %d. Messages after the call without a heading: %s; "
          "`close` called more than once: %s" % (
              cl["sessions"],
              "; ".join("«%s» %d%s" % (n, len(v), " (%s)" % ", ".join(v) if v else "") for n, v in cl["missing"].items()),
              ", ".join(cl["repeated"]) or "none"))
    a("")

    a("## Most used tools")
    a("")
    st = collections.Counter()
    for s in ss:
        st.update(s.tools)
    L += table(["tool", "calls"], st.most_common(TOP))
    a("")

    a("## Errors by category")
    a("")
    where = collections.defaultdict(set)
    for s in ss:
        for k in s.errors:
            where[k].add(s.sid[:8])
    L += table(["category", "times", "sessions"],
               [[clean(k), n, "%d: %s" % (len(where[k]), ", ".join(sorted(where[k])))] for k, n in list(tot["error_categories"].items())[:40]])
    a("")

    a("## Permission decisions")
    a("")
    dec = collections.Counter()
    for s in ss:
        dec.update(s.decisions)
    a(", ".join("`%s` %d" % kv for kv in dec.most_common()) or "none recorded")
    a("")

    a("## Most used shell commands")
    a("")
    a("`allowed`: how many times the command was already allowed by the rules in the project or user "
      "settings: a compound command when every piece matches a rule or only reads, as Claude Code "
      "checks it. A frequent command never allowed is a candidate for a rule or a script.")
    a("")
    cm, ok, sess, example = collections.Counter(), collections.Counter(), collections.defaultdict(set), {}
    for s in ss:
        for k, cmd, p in s.commands:
            cm[k] += 1
            ok[k] += p
            sess[k].add(s.sid[:8])
            example.setdefault(k, cmd)
    L += table(["command", "times", "allowed", "sessions", "example"],
               [[k, n, ok[k], len(sess[k]), "`%s`" % clean(short(without_cd(example[k]), 80)).replace("`", "'")]
                for k, n in cm.most_common(TOP)])
    a("")

    a("## Repeated command sequences")
    a("")
    a("The same %d–%d command forms in a row, in at least two sessions: candidates for a script or "
      "a skill. Commands that read or touch up text (grep, sed, cat…) are left out." % (SEQ_MIN, SEQ_MAX))
    a("")
    seq, seq_s = collections.Counter(), collections.defaultdict(set)
    for s in ss:
        ks = [k for k, _, _ in s.commands if (k.split() or ["?"])[0] not in READ_ONLY]
        for n in range(SEQ_MIN, SEQ_MAX + 1):
            for i in range(len(ks) - n + 1):
                g = tuple(ks[i:i + n])
                if len(set(g)) > 1:   # "git diff" repeated is not a sequence
                    seq[g] += 1
                    seq_s[g].add(s.sid[:8])
    good = [(g, n) for g, n in seq.items() if len(seq_s[g]) >= 2 and n >= 3]
    # Keep the longest sequence when a shorter one has the same count.
    good.sort(key=lambda gn: (-gn[1], -len(gn[0])))
    kept = []
    for g, n in good:
        if any(n == n2 and len(g2) > len(g) and any(g2[i:i + len(g)] == g for i in range(len(g2) - len(g) + 1))
               for g2, n2 in good):
            continue
        kept.append((g, n))
    L += table(["sequence", "times", "sessions"], [[" → ".join(g), n, len(seq_s[g])] for g, n in kept[:15]]) if kept else ["none"]
    a("")

    a("## Inline Python")
    a("")
    a("Python written on the fly (`python -c`, `python - <<EOF`): a step repeated by hand is a "
      "candidate for a script.")
    a("")
    L += table(["session", "inline", "writing files"],
               [[s.sid[:8], s.inline_py, s.inline_py_writes] for s in ss if s.inline_py]) if tot["inline_python"] else ["none"]
    a("")

    a("## Where the context went")
    a("")
    a("Characters of the results, from the transcripts (about 4 characters a token). Read results include "
      "the line numbers Read adds. A re-read is a Read of a file already read in the same session; a "
      "whole-file read has no `offset` and no `limit`. Results that are errors and everything the "
      "subagents did are left out (their tokens are counted apart).")
    a("")
    rows = [[p["id"], p["read_calls"], p["files_read"], p["rereads"], p["whole_reads"], chars(p["read_chars"]),
             p["images"], p["shell_writes"]] for p in tot["per_session_reads"]
            if p["read_calls"] or p["images"] or p["shell_writes"]]
    L += table(["session", "Read calls", "files", "re-reads", "whole-file", "characters", "images", "shell writes"],
               rows) if rows else ["none"]
    a("")
    a("Files read the most (characters over all the sessions):")
    a("")
    L += table(["file", "calls", "re-reads", "whole-file", "characters", "sessions"],
               [[f["file"], f["reads"], f["rereads"], f["whole"], chars(f["chars"]), f["sessions"]]
                for f in tot["top_read_files"]]) if tot["top_read_files"] else ["none"]
    a("")
    a("Files read whole, the biggest (size of the biggest whole read, times read whole in the session):")
    a("")
    L += table(["session", "file", "characters", "times"],
               [[w["session"], w["file"], chars(w["chars"]), w["times"]]
                for w in tot["whole_reads_biggest"]]) if tot["whole_reads_biggest"] else ["none"]
    a("")
    a("The %d biggest tool results of the cycle:" % TOP_RESULTS)
    a("")
    L += table(["session", "tool", "command or file", "characters"],
               [[r["session"], r["tool"], "`%s`" % r["target"].replace("`", "'"), chars(r["chars"])]
                for r in tot["top_results"]]) if tot["top_results"] else ["none"]
    a("")
    if tot["images"]:
        a("Images in results (screenshots, images read): %d, %s base64 characters. By tool: %s"
          % (tot["images"], chars(tot["image_chars"]), ", ".join("`%s` %d" % kv for kv in tot["images_by_tool"].items())))
    else:
        a("Images in results: none")
    a("")

    a("## Writes from the shell to tracked files")
    a("")
    a("`sed -i`, `perl -i`, redirections (`>`, `>>`), `tee` and the PowerShell cmdlets that write, on a "
      "file the repository tracks, instead of Edit or Write (inline Python that writes is counted above). "
      "Tracked = listed by `git ls-files` today or touched by a commit of the cycle: an approximation (a file "
      "created and deleted without a commit is not seen, nor is a file in a worktree). A command is counted "
      "when it did not return an error.")
    a("")
    L += table(["file", "times", "by kind", "sessions"],
               [[f["file"], f["times"], ", ".join("%s %d" % kv for kv in f["kinds"].items()),
                 "%d: %s" % (len(f["sessions"]), ", ".join(f["sessions"]))]
                for f in tot["shell_write_files"][:TOP]]) if tot["shell_write_files"] else ["none"]
    a("")

    if config.get("build"):
        a("## Builds")
        a("")
        b = collections.Counter()
        for s in ss:
            b.update(s.build)
        a("Build commands (`%s`): %d runs, %d failed, %d with warnings in the output."
          % (config["build"].get("command"), b["runs"], b["failed"], b["with warnings"]))
        a("")

    a("## Files edited by Claude")
    a("")
    ed, ed_s = collections.Counter(), collections.defaultdict(set)
    for s in ss:
        for f, n in s.edits.items():
            ed[f] += n
            ed_s[f].add(s.sid[:8])
    L += table(["file", "Edit/Write", "sessions"], [[f, n, len(ed_s[f])] for f, n in ed.most_common(TOP)]) if ed else ["none"]
    a("")

    a("## Git")
    a("")
    for h, d, subj, fs in commits:
        a("- `%s` %s %s (%d files)" % (h, local(when(d)), clean(subj), len(fs)))
    a("")
    more = sorted(((f, hs) for f, hs in files.items() if len(hs) > 1), key=lambda x: -len(x[1]))
    a("Files touched by more than one commit (possible rework):")
    a("")
    L += table(["file", "commits"], [[f, len(hs)] for f, hs in more[:TOP]]) if more else ["none"]
    a("")
    proc = re.compile(config.get("process_files") or PROCESS_FILES, re.I)
    changed = sorted(f for f in files if proc.match(f))
    a("Process files and documents changed: " + (", ".join("`%s`" % f for f in changed) or "none"))
    a("")

    a("## Messages from the user")
    a("")
    a("Cut to %d characters, private words masked." % MAX_MSG)
    for s in ss:
        if not s.messages:
            continue
        a("")
        a("### %s · %s" % (s.sid[:8], clean(s.title or "(no title)")))
        a("")
        for w, msg in s.messages:
            a("- %s — %s" % (local(w), clean(short(msg, MAX_MSG))))
    a("")
    return "\n".join(L)


# ---------------------------------------------------------------------------- dialog

def dialog(base, sid, chars):
    files = longest(f for d in transcript_folders(base) for f in d.glob("*.jsonl") if f.stem.startswith(sid))
    if len(files) != 1:
        sys.exit("%d sessions start with %s" % (len(files), sid))
    pend = []
    # Turns and cache read of the stretch of work after a message, and of the whole session.
    stretch, total = [0, 0], [0, 0]
    seen, asked = set(), set()

    def flush():
        if pend:
            print("   [tools: %s%s]" % (", ".join(pend[:40]), " ...+%d" % (len(pend) - 40) if len(pend) > 40 else ""))
            pend.clear()

    def close():
        flush()
        if stretch[0]:
            print("   = %d turns, %s read" % (stretch[0], mega(stretch[1])))
            stretch[:] = [0, 0]

    for o in records(files[0]):
        if o.get("isSidechain"):
            continue
        own = (o.get("sessionId") or files[0].stem) == files[0].stem   # not copied from another session
        msg = o.get("message") or {}
        u = msg.get("usage")
        if own and o.get("type") == "assistant" and isinstance(u, dict) and msg.get("id") not in seen:
            seen.add(msg.get("id"))
            for n in (stretch, total):
                n[0] += 1
                n[1] += u.get("cache_read_input_tokens") or 0
        m = human_message(o)
        if m:
            close()
            print("\n##### USER %s\n%s" % ((o.get("timestamp") or "")[:16], clean(m[:8000])))
        elif o.get("type") == "user" and isinstance(msg.get("content"), list):
            if any(isinstance(c, dict) and c.get("tool_use_id") in asked and not c.get("is_error")
                   for c in msg["content"]):
                close()   # the user's answer to a question ends a stretch too
        elif o.get("type") == "assistant":
            for c in msg.get("content") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_use":
                    if c.get("name") == "AskUserQuestion":
                        asked.add(c.get("id"))
                    i = c.get("input") or {}
                    d = i.get("description") or i.get("file_path") or i.get("skill") or i.get("pattern") or ""
                    pend.append(c.get("name", "?") + (":" + clean(str(d))[:60] if d else ""))
                elif c.get("type") == "text" and c.get("text", "").strip():
                    flush()
                    print("\n--- CLAUDE\n" + clean(c["text"][:chars]))
    close()
    print("   = total: %d turns, %s read" % (total[0], mega(total[1])))


# ------------------------------------------------------------------------------ main

def main():
    global ROOT, PRIVATE, HOME
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Collect the data of a work cycle for zw:review.")
    ap.add_argument("version", nargs="?", help="version (tag) that closes the cycle")
    ap.add_argument("previous", nargs="?", help="version (tag) that opens the cycle")
    ap.add_argument("--since", help="start of the cycle, YYYY-MM-DD or ISO time")
    ap.add_argument("--until", help="end of the cycle (default: now)")
    ap.add_argument("--out", help="output folder (default: %s in the repository)" % OUT_DIR)
    ap.add_argument("--config", help="config file (default: %s)" % CONFIG_FILE)
    ap.add_argument("--transcripts", help="folder with one subfolder per project (default: ~/.claude/projects)")
    ap.add_argument("--compare", help="data JSON of the previous cycle (default: the latest in the output folder)")
    ap.add_argument("--project", default=".", help="project folder (default: the current one)")
    ap.add_argument("--dialog", metavar="SESSION_ID", help="print the dialog of one session and stop")
    ap.add_argument("--chars", type=int, default=4000, help="characters of Claude's text in --dialog")
    a = ap.parse_args()

    ROOT = find_root(a.project)
    PRIVATE = private_words()
    HOME = re.compile(re.escape(str(pathlib.Path.home())).replace(r"\\", r"[\\/]+"), re.I)
    base = transcripts_base(a.transcripts)
    if a.dialog:
        dialog(base, a.dialog, a.chars)
        return

    out = pathlib.Path(a.out) if a.out else ROOT / OUT_DIR
    if not out.is_absolute():
        out = pathlib.Path.cwd() / out
    try:
        rel = out.resolve().relative_to(ROOT.resolve())
    except ValueError:
        rel = None   # outside the repository: git never sees it
    if rel is not None and subprocess.run(["git", "check-ignore", "-q", (rel / "x-data.md").as_posix()],
                                          cwd=ROOT).returncode != 0:
        sys.exit("%s is not ignored by git: add %s/ to .gitignore first (the data hold the "
                 "user's messages)" % (rel.as_posix(), rel.parts[0] if rel.parts else rel))

    config = load_config(a.config)
    cats = compile_categories(config.get("categories", []))
    if config.get("close_titles"):
        if len(config["close_titles"]) != len(CLOSE_TITLES):
            sys.exit("close_titles in %s needs %d patterns (%s)" % (CONFIG_FILE, len(CLOSE_TITLES),
                     ", ".join(n for n, _ in CLOSE_TITLES)))
        for p in config["close_titles"]:
            try:
                re.compile(p)
            except (re.error, TypeError) as e:
                sys.exit("close_titles in %s: %r is not a regular expression (%s)" % (CONFIG_FILE, p, e))
        CLOSE_TITLES[:] = [(n, p) for (n, _), p in zip(CLOSE_TITLES, config["close_titles"])]
    b = config.get("build") or {}
    build = (re.compile(b["command"], re.I), re.compile(b["warning"]) if b.get("warning") else None) if b.get("command") else None

    previous = json.loads(pathlib.Path(a.compare).read_text(encoding="utf-8")) if a.compare else find_previous(out, None)
    c = cycle(a, previous)
    if not a.compare:
        previous = find_previous(out, c["name"], c["hi"])
    folders = transcript_folders(base)
    rng, commits, files, stat = history(c)
    # Tracked: in the tree today, or touched by a commit of the cycle (a prompt of the queue is
    # edited while it runs and removed when it closes: it is not in the tree any more).
    TRACKED.update({f.lower(): f for f in git("-c", "core.quotepath=false", "ls-files").splitlines()})
    TRACKED.update({f.lower(): f for f in files})
    ss = sessions(folders, c["lo"], c["hi"], permission_rules(), cats, build)
    tot = totals(c, ss, commits, memory_size(folders), closed_prompts(c))
    tot["transcript_folders"] = len(folders)

    out.mkdir(parents=True, exist_ok=True)
    dest = out / ("%s-data.md" % c["name"])
    dest.write_text(write(c, ss, tot, previous, commits, files, rng, stat, config), encoding="utf-8")
    (out / ("%s-data.json" % c["name"])).write_text(json.dumps(tot, indent=1, ensure_ascii=False), encoding="utf-8")
    print("%s (%s): %d sessions in %d transcript folders, %d user messages, %d errors, %d commits; wrote %s"
          % (c["name"], c["label"], len(ss), len(folders), tot["user_messages"], tot["errors"], len(commits),
             clean(dest.as_posix())))
    if not ss:
        print("No sessions in the window: the transcripts may be on another computer or in the cloud.")


if __name__ == "__main__":
    main()

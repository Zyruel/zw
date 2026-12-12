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
import json
import os
import pathlib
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
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"

ROOT = None          # repository root (main working tree)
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
INLINE_PY = re.compile(r"\b(python[0-9.]*|py)(\.exe)?\s+(-\S+\s+)*(-c\b|-\s*<<|<<|-\s*$)", re.I | re.M)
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


class Session:
    def __init__(self, sid, folder):
        self.sid = sid
        self.folder = folder
        self.title = None
        self.start = self.end = None
        self.resumed = False        # has records before the window
        self.copied = 0             # records copied from another session, not counted
        self.messages = []
        self.tools = collections.Counter()
        self.errors = collections.Counter()
        self.skills = collections.Counter()
        self.agents = collections.Counter()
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
        self.big_results = 0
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
    def peak(self):
        return max(self.contexts) if self.contexts else 0

    @property
    def over(self):
        return sum(c > OVER for c in self.contexts)


SYSREM = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
CMDNAME = re.compile(r"<command-name>(.*?)</command-name>", re.S)
CMDARGS = re.compile(r"<command-args>(.*?)</command-args>", re.S)


def human_message(o):
    """The text written by the user, without the system reminders; None when the record is not
    theirs."""
    if o.get("type") != "user" or o.get("isMeta") or o.get("isSidechain") or o.get("isCompactSummary"):
        return None
    kind = (o.get("origin") or {}).get("kind")
    if kind != "human" and o.get("turnOrigin") != "human":
        return None
    content = (o.get("message") or {}).get("content")
    if isinstance(content, list) and any(isinstance(b, dict) and b.get("type") == "tool_result" for b in content):
        return None
    t = text_of(content)
    m = CMDNAME.search(t)
    if m:   # a command such as /release: its name with the arguments
        a = CMDARGS.search(t)
        return (m.group(1).strip() + " " + (a.group(1).strip() if a else "")).strip()
    t = SYSREM.sub("", t).strip()
    return t or None


def examine(path, s, lo, hi, rules, cats, build, sub=False):
    uses = {}           # tool_use_id -> (name, command, model / effort of the turn)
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
            if m:
                s.messages.append((w, m))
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
            if b.get("type") == "tool_use":
                name, inp = b.get("name", "?"), b.get("input") or {}
                if sub:
                    s.sub_tools += 1
                    continue
                s.tools[name] += 1
                cmd = inp.get("command") if name in ("Bash", "PowerShell") else None
                uses[b.get("id")] = (name, cmd, run)
                s.by_run[run or "?"]["calls"] += 1
                if name == "Skill":
                    s.skills[inp.get("skill", "?")] += 1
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
                name, cmd, run = uses.get(b.get("tool_use_id"), ("?", None, None))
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
    for folder in folders:
        for f in sorted(folder.glob("*.jsonl")):
            s = Session(f.stem, folder.name)
            if not examine(f, s, lo, hi, rules, cats, build):
                continue
            if s.copied and not s.tok["turns"] and not s.messages:
                COPIES.append(s)    # only a copy of another session: nothing of its own to count
                continue
            for sf in sorted((folder / f.stem / "subagents").glob("*.jsonl")):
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
    for t in (v, "v" + v.lstrip("v"), v.lstrip("v")):
        if git("rev-parse", "-q", "--verify", "refs/tags/" + t):
            return t
    return None


def tag_date(t):
    d = git("for-each-ref", "--format=%(creatordate:iso-strict)", "refs/tags/" + t)
    return when(d) if d else None


def cycle(a, previous):
    """The window, the git range and the name of the cycle. Annotated tags carry the moment of
    the release; commit dates say when the work was ready."""
    now = dt.datetime.now(dt.timezone.utc)
    if a.since:
        lo = parse_date(a.since)
        hi = parse_date(a.until) if a.until else now
        name = a.version or lo.astimezone().strftime("%Y-%m-%d")
        return dict(name=name, lo=lo, hi=hi, rev=None, label="from %s" % a.since)
    tags = git("tag", "--sort=-v:refname").split()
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
    return dict(name=v.lstrip("v"), lo=lo, hi=hi, rev="%s..%s" % (pt, end),
                label="%s → %s" % (pt, vt or "now (tag not created yet)"))


def history(c):
    if c["rev"]:
        rng = c["rev"]
        log = git("log", "--reverse", "--no-merges", "--format=@@%h\t%cI\t%s", "--name-only", rng)
        stat = git("diff", "--shortstat", rng)
    else:
        rng = "commits from %s to %s" % (local(c["lo"]), local(c["hi"]))
        args = ["--since=" + c["lo"].isoformat(), "--until=" + c["hi"].isoformat(), "HEAD"]
        log = git("log", "--reverse", "--no-merges", "--format=@@%h\t%cI\t%s", "--name-only", *args)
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


# --------------------------------------------------------------------------- totals

def totals(c, ss, commits, mem):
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
        "memory": mem,
        "error_categories": dict(errs.most_common()),
        "skills": dict(skills.most_common()),
        "agents": dict(agents.most_common()),
    }


COMPARE = [
    ("sessions", "sessions"), ("user messages", "user_messages"), ("tool calls", "tool_calls"),
    ("errors", "errors"), ("errors per 100 calls", "errors_per_100_calls"), ("hook blocks", "hook_blocks"),
    ("permission errors", "permission_denied"), ("interruptions", "interruptions"),
    ("inline Python", "inline_python"), ("compactions", "compactions"), ("big tool results", "big_results"),
    ("tokens read", ("tokens", "read")), ("tokens out", ("tokens", "output")),
    ("subagent tokens read", ("sub_tokens", "read")), ("commits", "commits"),
    ("tokens read per commit", "read_per_commit"), ("mean context", "context_mean"),
    ("first-turn context (median)", "context_first_median"), ("peak (max)", "peak_max"),
    ("turns over %dk" % (OVER // 1000), "turns_over"), ("tokens over %dk, %%" % (OVER // 1000), "tokens_over_pct"),
    ("memory bytes", ("memory", "bytes")),
]


def pick(d, k):
    if isinstance(k, tuple):
        return (d.get(k[0]) or {}).get(k[1], 0)
    return d.get(k, 0)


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
    a("- User messages: %d" % tot["user_messages"])
    a("- Tool calls: %d (plus %d in subagents); errors: %d (plus %d in subagents), %s per 100 calls"
      % (tot["tool_calls"], tot["sub_tool_calls"], tot["errors"], tot["sub_errors"], tot["errors_per_100_calls"]))
    a("- Hook blocks: %d; permission errors: %d; interruptions: %d; compactions: %d"
      % (tot["hook_blocks"], tot["permission_denied"], tot["interruptions"], tot["compactions"]))
    a("- Inline Python: %d commands (%d of them write files); tool results over %dk characters: %d"
      % (tot["inline_python"], tot["inline_python_writes"], BIG_RESULT // 1000, tot["big_results"]))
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
    a("- Git (%s): %d commits; %s; %s tokens read per commit" % (rng, len(commits), stat or "no difference", mega(tot["read_per_commit"])))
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
    files = [f for d in transcript_folders(base) for f in d.glob("*.jsonl") if f.stem.startswith(sid)]
    if len(files) != 1:
        sys.exit("%d sessions start with %s" % (len(files), sid))
    pend = []

    def flush():
        if pend:
            print("   [tools: %s%s]" % (", ".join(pend[:40]), " ...+%d" % (len(pend) - 40) if len(pend) > 40 else ""))
            pend.clear()

    for o in records(files[0]):
        if o.get("isSidechain"):
            continue
        m = human_message(o)
        if m:
            flush()
            print("\n##### USER %s\n%s" % ((o.get("timestamp") or "")[:16], clean(m[:8000])))
        elif o.get("type") == "assistant":
            for c in (o.get("message") or {}).get("content") or []:
                if not isinstance(c, dict):
                    continue
                if c.get("type") == "tool_use":
                    i = c.get("input") or {}
                    d = i.get("description") or i.get("file_path") or i.get("skill") or i.get("pattern") or ""
                    pend.append(c.get("name", "?") + (":" + clean(str(d))[:60] if d else ""))
                elif c.get("type") == "text" and c.get("text", "").strip():
                    flush()
                    print("\n--- CLAUDE\n" + clean(c["text"][:chars]))
    flush()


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
    b = config.get("build") or {}
    build = (re.compile(b["command"], re.I), re.compile(b["warning"]) if b.get("warning") else None) if b.get("command") else None

    previous = json.loads(pathlib.Path(a.compare).read_text(encoding="utf-8")) if a.compare else find_previous(out, None)
    c = cycle(a, previous)
    if not a.compare:
        previous = find_previous(out, c["name"], c["hi"])
    folders = transcript_folders(base)
    ss = sessions(folders, c["lo"], c["hi"], permission_rules(), cats, build)
    rng, commits, files, stat = history(c)
    tot = totals(c, ss, commits, memory_size(folders))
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

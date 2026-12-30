#!/usr/bin/env python3
"""The list of a project's prompt queues, and the two edits that every session repeats by hand.

    python -I -X utf8 coda.py list
    python -I -X utf8 coda.py start <queue folder> <number> "<state word>"
    python -I -X utf8 coda.py close <queue folder> <number>

`list` shows every queue of the repository under the current folder: a `docs/prompt/` or
`docs/<area>/prompt/` under any folder, taken from git (tracked files and new ones that are not
ignored; without git, only the queues of `docs/`). For each queue with a README it prints
`queue: <folder>`; for each prompt `==> <path> <== <name>` and its first two lines. The name is
the number, with the folders that hold the queue in front, `docs` and `prompt` left out
(`app/023`, `z-f/101`). A project with no queue prints nothing.

`start` writes the state word in the prompt's header line (`State: ...`, second line of the
file) and in the State cell of its row in the queue's `README.md`.

`close` removes the prompt file (`git rm -q -f`, or a plain delete if git does not track it)
and its row. It then lists the prompts that waited on it and have no other open dependency:
they can start now. It does not rewrite the "After" and "In parallel with" cells of the other
rows: a dependency on a closed prompt counts as met (see the `next` skill).

The queue table is the one the `new-project` skill writes: a row is
`| [NNN](NNN-name.md) title | state | after | in parallel with |`; the three last cells are read
from the right, so a title may hold ` | `. `| [NNN · title](NNN-name.md) | ...` is read too: the
number comes from the file the link points to. A file keeps the line endings it has.
Exit code 0 when done, 1 with a message on stderr when not.
"""
import re
import subprocess
import sys
from pathlib import Path


def fail(message):
    print("coda.py: " + message, file=sys.stderr)
    sys.exit(1)


def read_lines(path):
    """Lines with their endings; the original text is `"".join(lines)`."""
    return path.read_bytes().decode("utf-8").splitlines(keepends=True)


def write_lines(path, lines):
    path.write_bytes("".join(lines).encode("utf-8"))


def split_end(line):
    body = line.rstrip("\r\n")
    return body, line[len(body):]


QUEUE_FILE = re.compile(r"^((?:[^/]+/)*?)docs/(?:([^/]+)/)?prompt/([^/]+\.md)$")


def queue_paths():
    """Paths of the .md files in the queues, relative to the current folder, with `/`."""
    try:
        r = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "-z", "--",
                            ":(glob)**/docs/prompt/*.md", ":(glob)**/docs/*/prompt/*.md"],
                           capture_output=True)
        code, out = r.returncode, r.stdout.decode("utf-8", "replace")
    except OSError:
        code, out = 1, ""
    if code == 0:
        paths = out.split("\0")
    else:
        paths = [f.as_posix() for g in ("docs/prompt/*.md", "docs/*/prompt/*.md") for f in Path().glob(g)]
    # -c lists a file removed from disk and not yet from git
    return sorted({x for x in paths if x and Path(x).is_file()})


def list_queues():
    for path in queue_paths():
        m = QUEUE_FILE.match(path)
        if not m:
            continue
        folder, area, name = m.group(1), m.group(2), m.group(3)
        if name == "README.md":
            print("queue: " + path.rsplit("/", 1)[0])
            continue
        n = re.match(r"(\d+)-", name)
        if not n:
            continue
        shown = folder + (area + "/" if area else "") + n.group(1)
        print("==> %s <== %s" % (path, shown))
        for line in Path(path).read_bytes().decode("utf-8", "replace").splitlines()[:2]:
            print(line)


def number_of(text):
    return "%03d" % int(text) if text.isdigit() else text


def find_prompt(queue, number):
    files = sorted(queue.glob(number + "-*.md"))
    if len(files) != 1:
        fail("%d files %s-*.md in %s, expected one" % (len(files), number, queue))
    return files[0]


def split_row(body):
    """The cells of a table row, the last three read from the right. A cell may be empty, and
    `\\|` is a pipe inside a cell."""
    parts = re.split(r"(?<!\\)\|", body.strip()[1:])
    if len(parts) > 1 and not parts[-1]:
        del parts[-1]
    if len(parts) > 4:
        parts[:-3] = ["|".join(parts[:-3])]
    return [c.strip() for c in parts]


def join_row(cells):
    return "|" + "|".join(" %s " % c if c else " " for c in cells) + "|"


def table_rows(lines):
    """Index and cells of each row of the queue table: [title, state, after, parallel]."""
    rows = []
    for i, line in enumerate(lines):
        body = line.rstrip("\r\n")
        # a link whose text is the number alone, whatever it points to; else the text holds the
        # title too (with one level of [brackets]) and the number is read from the file it points
        # to. Only the first cell's link counts
        m = (re.match(r"^\|\s*\[(\w+)\]\(", body) or
             re.match(r"^\|\s*\[(?:[^\[\]]|\[[^\[\]]*\])*\]\((?:\./)?(\d\w*)-[^)]*\.md(?:#[^)]*)?\)", body))
        if not m:
            continue
        cells = split_row(body)
        if len(cells) != 4:
            continue  # not a queue row (another table of the README)
        rows.append((i, m.group(1), cells))
    return rows


def find_row(rows, number, readme):
    found = [r for r in rows if r[1] == number]
    if len(found) != 1:
        fail("%d rows of %s in %s, expected one" % (len(found), number, readme))
    return found[0]


def start(queue, number, word):
    prompt = find_prompt(queue, number)
    readme = queue / "README.md"
    plines = read_lines(prompt)
    for i, line in enumerate(plines[:6]):
        body, end = split_end(line)
        m = re.match(r"^(Stato|State): .*?(?= · (?:Dopo|After|In parallelo|In parallel|Esecuzione|Execution)\b|$)", body)
        if m:
            plines[i] = m.group(1) + ": " + word + body[m.end():] + end
            break
    else:
        fail("no `Stato:` or `State:` in the first lines of %s" % prompt.name)
    rlines = read_lines(readme)
    i, _, _ = find_row(table_rows(rlines), number, readme)
    body, end = split_end(rlines[i])
    parts = split_row(body)
    parts[1] = word
    rlines[i] = join_row(parts) + end
    write_lines(prompt, plines)
    write_lines(readme, rlines)
    print("%s: state \"%s\" in %s and in its row of %s" % (number, word, prompt.name, readme.name))


def dependencies(cell):
    """What the After cell names: a number of this queue, or something else (`area/NNN`)."""
    return [t.strip() for t in re.split(r"[,;]", cell) if t.strip() not in ("", "—", "-")]


def close(queue, number):
    prompt = find_prompt(queue, number)
    readme = queue / "README.md"
    rlines = read_lines(readme)
    i, _, _ = find_row(table_rows(rlines), number, readme)
    del rlines[i]
    tracked = subprocess.run(["git", "ls-files", "--error-unmatch", prompt.name], cwd=queue,
                             capture_output=True).returncode == 0
    if tracked:
        r = subprocess.run(["git", "rm", "-q", "-f", prompt.name], cwd=queue, capture_output=True, text=True)
        if r.returncode:
            fail("git rm failed: " + r.stderr.strip())
    else:
        prompt.unlink()
    write_lines(readme, rlines)
    open_numbers = {r[1] for r in table_rows(rlines)}
    free = []
    for _, n, cells in table_rows(rlines):
        deps = dependencies(cells[2])
        # a dependency in another queue (`area/NNN`) is not known here: it counts as still open
        if number in deps and not [d for d in deps if d != number and (d in open_numbers or not d.isdigit())]:
            free.append(n)
    print("%s: %s %s and its row of %s removed" % (number, prompt.name, "git rm" if tracked else "deleted", readme.name))
    print("can start now (they waited only on %s): %s" % (number, ", ".join(free) if free else "none"))


def main(argv):
    if argv[1:] == ["list"]:
        list_queues()
        return
    if len(argv) == 5 and argv[1] == "start":
        action, args = start, (argv[3], argv[4])
    elif len(argv) == 4 and argv[1] == "close":
        action, args = close, (argv[3],)
    else:
        fail("usage: coda.py list | coda.py start <queue folder> <number> \"<state word>\" | coda.py close <queue folder> <number>")
    queue = Path(argv[2])
    if not (queue / "README.md").is_file():
        fail("no README.md in " + str(queue))
    action(queue, number_of(args[0]), *args[1:])


if __name__ == "__main__":
    main(sys.argv)

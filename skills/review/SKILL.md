---
name: review
description: Review of a work cycle (between two releases, or from a date) - a script collects the data from the Claude Code transcripts and git, Claude judges process, skills, scripts and permissions and writes numbered proposals in a private report; the user chooses which to apply. Use when the user asks what can be learned from a project's sessions, or after a release.
argument-hint: "[version [previous]] | --since YYYY-MM-DD"
allowed-tools: Bash(python -I -X utf8 ${CLAUDE_SKILL_DIR}/collect.py *)
---

# Review of a work cycle

Usually started by the user after a release, in a new session with a free context. If Claude
starts it from a request in words ("what can we learn from these sessions?"), it first says what
the review will do and that a new session is better (it reads every transcript of the cycle), and
starts only on the user's yes.

The review **looks at how the work was done, not at the project's code**: what cost time, what
is repeated by hand, which rules did not hold. It proposes and waits. The changes it makes
itself are text: skills, settings, the project's `CLAUDE.md` and its documents. A change to code
(a script, a hook, a program, their tests) goes to a work session through a prompt (section 7).

Rules for the whole procedure:

- **Private data stay in `locale/`:** what comes from the transcripts (the user's messages,
  paths, names, costs) stays in the output folder, which git ignores. Files under version
  control get only rules and aggregate numbers. Private words are masked by the script: never
  copy them back, not even in the report.
- **Evidence, not impressions:** every observation cites numbers, a session (8-character id) or
  a commit. What went well gets one line, without praise: it says what not to change.
- **Every proposal names the number it should move** (errors of a category, tokens read per
  commit or per closed prompt, turns over 400k, inline Python, re-reads of a file, shell writes
  to tracked files): the next review checks it.

## 1. The cycle

- Argument `<version> [<previous>]`: from the tag of the previous version (default: the tag
  before) to the tag of the version; without that tag yet, up to now. Say so.
  The tag may have the name of the app in front (`z-f-v1.0.0`); with several tags that end
  with the version the script stops with their list: pass the full tag.
- Argument `--since YYYY-MM-DD` (and `--until`): a cycle by dates, for projects without tags.
- No argument: the latest tag; in a repository without tags, from the end of the previous
  review found in the output folder. The first review of a project without tags: ask the user
  the start date.

## 2. The data

From the project folder:

```
python -I -X utf8 ${CLAUDE_SKILL_DIR}/collect.py <arguments of step 1>
```

It writes `locale/reviews/<cycle>-data.md` (to read) and `<cycle>-data.json` (for the next
review's comparison). Options: `--out` another folder, `--config` another config file,
`--compare` a given previous cycle, `--transcripts` another transcripts folder.

- **Output folder not ignored by git:** the script refuses. Tell the user: `locale/` must be in
  `.gitignore` first. Add it only with their yes.
- **Not a git repository:** the script stops ("not inside a git repository"). Say it; git is the
  first question of `new-project` in adopt mode. Do not write scripts to read the transcripts
  instead.
- **Zero sessions, or a short window with many commits:** the transcripts are not on this
  computer (cloud sessions, another PC). Stop and say it: the review can be done on git alone,
  saying that half of the data is missing.
- **Error categories:** built in at the top of `collect.py`, for what is the same in every
  project (Claude Code tools, permissions, shell, Python). A project adds its own in
  `.claude/review.json`, tried first:
  ```json
  {
    "categories": [["regular expression", "label, {0} for the first group"]],
    "verify": ["each verification command, as it is run"],
    "build": {"command": "regex of a build command", "warning": "regex of a warning in its output"},
    "process_files": "regex of the paths that describe how the project works",
    "close_titles": ["regex of «point by point»", "regex of «not verified»", "regex of «retrospective»"]
  }
  ```
  A repeated error left in "other:" becomes a category: in the project's file when it belongs
  to the project, in the plugin when it is a Claude Code message. It is a proposal like the
  others.

- **Cycle check:** the data file counts the warnings zw gave at the close of a prompt and the
  commits with `Skip-checks:`. When there are any, say for each whether it was right (something
  really was missing) or wrong: a later decision on blocking rests on these numbers.

## 3. What to read

- The data file, in full.
- The project's `CLAUDE.md`, its documents index, its skills (`.claude/skills/*/SKILL.md`),
  hooks and `.claude/settings.json`.
- The documents of open items, ideas and decisions: what the cycle added or removed
  (`git diff <range> -- <file>`).
- The previous report (`locale/reviews/<previous>.md`): the proposals chosen and rejected, and
  the numbers they named.
- **Sessions to look into** (the most errors, tokens or correcting messages): first the user's
  messages in the data file, then the dialog of the session:
  `python -I -X utf8 ${CLAUDE_SKILL_DIR}/collect.py --dialog <id>`, which also says, after the
  work that follows each of the user's messages, how many turns it took and how many tokens it
  read from the cache. If that is not enough, at most 2–3 read-only `Explore` subagents, one per
  session, each with a precise question and the path of the transcript, told to search it with
  grep and not to read it whole.

## 4. The previous proposals

For each proposal applied after the previous review: the number it named, before and after, from
the "Compared with the previous cycle" table of the data file. Verdict: **worked**, **did not
work** (the proposal is reopened or changed), or **cannot tell** (and what would tell). Rejected
proposals come back only with new evidence, saying what changed.

## 5. The judgment, by area

For each area answer with the evidence; an area with nothing to say gets "nothing to report".

- **Process:** In what order was the work done? How many fix or review commits after a push,
  files touched by many commits? What would have found those problems earlier? Did parallel
  sessions step on each other (same files, the screen)? Were steps of `CLAUDE.md` skipped?
- **Decisions:** Which were taken, changed or postponed (git log, the user's messages)? Did they
  end up where they belong? Did the user have to repeat or correct something a written rule
  would have avoided?
- **Skills used:** Used when needed? Missing where they would have helped? Instructions ignored,
  wrong or outdated? Errors repeated that a skill already forbade: the rule is not enough, it
  moves or becomes automatic (a hook, a check, a script). The data file's "Closings" line
  counts the messages after `close` without each of its three headings.
- **New skills:** work done by hand in several sessions with the same steps. Proposed only with
  at least two cases in the cycle, or one here and one in the previous review.
- **Scripts, permissions, hooks:** repeated command sequences and inline Python → a script in
  the project or in the skill that uses it; frequent commands never allowed and without risk →
  an allow rule; repeated errors a check before the command would prevent → a hook, with a
  message that says what to do.
- **Context and tokens:** tokens read from cache are the item that weighs. Which sessions cost
  most and why (long context, retries, subagents, screenshots, big tool results)? What would have
  shortened them? First-turn context, mean context and turns over 400k are the numbers to watch.
  The data file's "Where the context went" section answers the why without a script of your
  own: Read results by file (calls, re-reads, whole-file reads with their size), the images in
  results (screenshots), the 10 biggest results, and per session. Tokens read per closed
  prompt (a `git rm` of a queue prompt in the cycle) stand beside tokens per commit.
- **Shell writes:** the data file's "Writes from the shell to tracked files" lists `sed -i`,
  `perl -i`, redirections, `tee` and writing cmdlets on files the repository tracks, with the
  inline Python that writes. Many on the same file are a candidate for a script or a rule; the
  guard does not block them (D-049: measure first, then decide again).
- **Base or project:** a lesson the user's other projects also show belongs in the base (the
  plugin or the user's `CLAUDE.md`), not only here: say so in the proposal.

## 6. The report

In `locale/reviews/<cycle>.md`, in the language of the project's documents:

```
# Review of the cycle <previous> → <version> (or <from date> → <to date>), <yyyy-mm-dd>

<N> sessions, <M> user messages, <X> errors, <T> tokens read, <K> commits (<R> of fixes).

## Previous proposals
- <n>. <title>: <number> before → after. Worked / did not work / cannot tell.

## What worked
- one line each, with the number that says it.

## Observations
### Process
- observation, with the evidence (session, commit, numbers).
...

## Proposals
1. **Short title** (priority high/medium/low). Evidence: … File: `…`, what to change in one or
   two sentences. Number to move: … (for example "errors 'Edit: text to replace not found',
   now 12 per cycle, expected under 3").
2. ...

## Outcome
(after the user's answer) chosen: 1, 3 (reason); rejected: 2 (reason).
```

At most 8–10 proposals, ordered by benefit; the smallest ones are gathered into one. In chat:
the summary in numbers, the verdicts on the previous proposals, the proposals (title, priority,
one line) and the path of the file.

## 7. The chosen proposals

- Ask the user which to apply, and the reason for each choice. Do **only those**.
- **Text here, code in a prompt:** a chosen change to skills, settings, `CLAUDE.md` or documents
  is applied in this session. A chosen change to code (a script, a hook, a program, their tests)
  is not applied: write it as a prompt for the project's queue with `zw:brief`. A review's
  context is long, and code written in it costs many times a session that starts from a prompt.
- A new skill is written like the others in the project; the prompt of a new script says to try
  it on the cycle just reviewed.
- For a prompt written here, give the command `/zw:next <number>`; do not propose or start a
  session for it: a session started from here reports back, and the whole context of the
  review is read again.
- Fill in "Outcome", with the reason of every rejected proposal; a rejected proposal also goes
  in the project's ideas document, if it has one. The next review does not propose it again
  without new evidence.
- Commit only as the project says, with the review's files by name; the data and the report
  stay in `locale/`.

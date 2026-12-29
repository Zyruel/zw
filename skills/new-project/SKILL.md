---
name: new-project
description: Set up a project for the base - the documents index, the seven document types, the prompt queue, a local folder ignored by git, the review config. Two modes - new (a project that is starting - asks four questions and creates the structure) and "adopt" (a project that exists - maps the documents it has onto the types, proposes only what is missing, rewrites nothing, and lists what its CLAUDE.md and skills repeat of the base). Use when the user starts a project or brings an existing one into the base.
argument-hint: "[adopt] [what the project is]"
---

# A project in the base

The base (the user's CLAUDE.md and this plugin) brings the fixed rules: language with the
user, evidence, decided and proposed, how to ask, how to close, the guard. A project brings
its own: what it is, the language of its documents, how to verify, what not to touch, its
domain. This skill prepares the project's part, and copies nothing of the base into it.

## The structure

Seven document types, the same in every project, plus an eighth where needed. Names in the
project's language. The first line of each new file says what it is for, who updates it and
when; `docs/README.md` is the index.

| Type | Answers | Updated |
| --- | --- | --- |
| Rules | How it must be done | Only with the user's yes |
| Architecture | How it is made now | In the same commit as the code |
| Decisions | Why it is so | Entries are added, never rewritten |
| Open items | What is left to do or verify | Entries come and go |
| Ideas | What could be done | Entries move out when they become decisions |
| History | What happened | Generated from git, logs, reviews |
| For users | How to use it | At every release |
| Domain, only where needed | The facts it rests on | With the sources |

```text
README.md                for users
CLAUDE.md                what the project is, its rules, a pointer to docs/README.md
docs/
  README.md              index: file, what for, when read, how updated
  rules, architecture, decisions, open items, ideas    (one file each)
  prompt/                the queue: README.md with the table and the model, one file per prompt
  <area>/prompt/         optional, one queue per area of a larger project, the same shape
  domain/                only where needed
locale/                  ignored by git: session data, reviews
```

## 1. The mode

- `adopt` in the argument, or a folder or repository that already has code or documents: adopt
  (section 3). If unsure, ask.
- Otherwise: new (section 2).

## 2. A new project

1. Ask (skill `decide`), with the reason of each answer: public or private; the language
   of the documents; how the code is verified (build, tests, screen); what is not touched.
2. Create the structure above with these answers: a `CLAUDE.md` of about 40 lines, the
   documents with their first line and no invented content, the queue (section 4),
   `locale/` in `.gitignore`. The open items file gets a section "to try by hand" (in the
   project's language): what only the user can check, one entry for each thing, with what to
   try, what is already verified and by whom, and since when. The skill `verify` writes it and
   `close` updates it.
3. `.claude/settings.json`: permissions for the read-only commands the project will use.
   Protected branches (`ZW_PROTECTED_BRANCHES`, default `main`): the guard does not let
   Claude write that line; if the project needs other branches, tell the user the line to
   add. The variable holds for every repository the session pushes from: if `locale/` is (or
   later becomes) a git repository of its own that Claude should push, tell the user to run
   `git -C locale config zw.protectedBranches ""` on each computer (the guard reads it first,
   and does not let Claude write it). In Windows PowerShell 5.1 the empty value is `'""'`:
   `""` is dropped and the line only reads; `git -C locale config --get zw.protectedBranches`
   exits 0 once it is set.
4. A public repository: say how to turn on the personal data check (`git-hooks/pre-push` of
   this plugin, with `git config core.hooksPath <folder>`), or the project's own, and let the
   user run it.

## 3. Adopt an existing project

Map first, propose second, change only what the user chooses. Never rename, move or rewrite
an existing document.

1. **Git first.** In the project folder run `git rev-parse --show-toplevel`. A repository: go
   on. Not a repository: before reading anything, the first question (skill `decide`, with the
   reason asked) is git, with these costs:
   - **local only** (`git init`): history and a way back, `locale/` can be ignored, `/zw:review`
     runs. Cost: no copy outside this computer; a cloud session or another machine does not see
     the project.
   - **with a remote:** the same, plus the copy and the other machines. Cost: a remote to create
     and keep; if it is public, the personal data check (section 2, step 4).
   - **no git:** nothing to set up. Cost: no history, so a closed prompt's file is gone for good
     (section 4 says it "stays in git"); `collect.py` stops with "not inside a git repository",
     so `/zw:review` cannot run; `locale/` has no `.gitignore` to protect it.
   Say before a `git init` in a folder above the one the sessions start from: Claude Code keys
   the project's automatic memory to the git root, so the memory folder changes, while
   `.claude/settings.json` is still read from the folder the session starts in, not from the root
   ([memory](https://code.claude.com/docs/en/memory), [settings](https://code.claude.com/docs/en/settings)).
   Never run `git init` or create a remote without the user's yes. With "no git", leave out the
   review step (step 10) and say in the queue README that a closed prompt is not recoverable.
2. **Read** `CLAUDE.md`, `.claude/` (skills, hooks, settings), the documents (`docs/`, the
   README, changelogs, lists of open items or manual tests). Not the code.
3. **Map** every document onto the types: a table with file, type, and one line on what it
   holds. One file can hold more than one type (a CLAUDE.md is often rules, architecture and
   next steps together). A type with no file is missing.
4. **Propose only what is missing**, usually the index, the decisions file and the queue (a
   project with area queues `docs/<area>/prompt/`, or with queues under another folder
   such as `app/docs/prompt/`, has its queue: do not propose `docs/prompt/`),
   and the list "to try by hand" (step 2 of the new mode) if the project keeps none, in the
   open items or in a file of its own. Show the map and ask which to create. A new file
   follows the project's existing style and language, and the name the project uses for the
   user.
5. **Skills that extend a zw skill.** A few zw skills are named by other zw skills: at 0.9.0
   `close` (by `fix`, `new-project`, `next`, `verify`), `decide` (by `new-project`, `next`,
   `release`, `verify`), `verify` and `review` (each by `new-project` and `release`). To check the
   list again, grep the other `SKILL.md` in `${CLAUDE_SKILL_DIR}/..` for ``skill `name` `` and
   `/zw:name`. When the map or `.claude/skills/` shows a project skill that does the job of one of
   these, propose to give it that name and rewrite it as an extension of the zw skill, in the
   project's language: in its first lines, "this skill extends `zw:<name>`: load `zw:<name>` and
   follow its steps, in its order; here is how they are done in this project, and all the steps
   of `zw:<name>` stay"; then, under each step of the zw skill that the project does in its own
   way, that way. An extension may add steps, never remove or reorder one: on how, the project
   wins; on which steps, the base. Say the cost: the extension works where the plugin is
   loaded, and a session without it has only the project's how. A project skill that overlaps a
   zw skill nobody names: propose nothing. Ask with a yes, one skill at a time; the references
   to a renamed skill are fixed in step 8.
6. **What the project repeats of the base.** In `CLAUDE.md` and in the skills, find the
   passages the base now carries: language with the user, evidence before proposals, decided
   and proposed, how to ask, commit only when asked, the session close, what the guard
   blocks (`--no-verify`, force pushes, pushes to protected branches, recursive deletes on a
   variable), the session skills. For each: file and line, what it says, where it is now.
   Keep what is the project's: language of its documents, branch names, how to verify,
   domain rules, rules more precise than the base, and the how written in an extension of a
   zw skill (step 5): it is the project's, so it is never proposed for removal.
7. **Ask before removing**, naming the passages (a yes to "all" is asked again by name).
   Say the cost: the base exists only where it is installed, so a session without it (a
   cloud session, another machine) loses what is removed.
8. **Remove and move.** A removed passage leaves nothing; a passage that moves to the index
   or the queue leaves a one-line pointer. The decision that removes them lists each passage
   and where it is now. Fix the other documents that pointed to a moved passage.
9. **Decisions** start with the decisions of this session. Older choices stay where they
   are; the index says where.
10. **The review** (`/zw:review`): a folder ignored by git for its data (`locale/` in
   `.gitignore`, or `--out` to a folder already ignored); `.claude/review.json` with the
   project's error categories, build command and process files, if it has them. If earlier
   review data exist elsewhere, copy the last `<cycle>-data.json` there, so the first review
   compares. A review skill of the project stays until this one has run on a real cycle.
   Run `collect.py` once on the last cycle to check the folder and the config. If `locale/`
   is a git repository of its own, check `git -C locale config --get zw.protectedBranches`:
   when it is not set and Claude should push there, say the line of section 2, step 3.

## 4. The queue

`docs/prompt/README.md` holds the queue table (prompt, state, after, in parallel with) and
the prompt model. Copy the model from `${CLAUDE_SKILL_DIR}/../brief/SKILL.md`
("The model"), translated into the project's language, with the states in that language
(draft, ready, in progress), and the rules: one prompt is one session, about 40 lines (about 60 when Execution names Sonnet); who
starts a prompt marks it in progress, who closes it removes its file (it stays in git) and
its row. Prompt files are named `NNN-name.md`. The fixed rules of the base are not written
in the model.

A larger project may keep one queue per area, `docs/<area>/prompt/` (one level under `docs/`,
the folder's name is the area), beside `docs/prompt/` or instead of it. Each has its own
README with its table; the model is written once, and the other READMEs point to it. Queues may
also live under any folder of the repository (`app/docs/prompt/`). Prompt numbers are unique
across the queues; a dependency in another queue is written with that queue's folders in front
of the number, `docs` and `prompt` left out (`z-f/101`, `app/023`).
`next`, `close`, `brief` and the guard read every queue.

## 5. Close

Point by point: the map, what was created, what was removed and where it went, what is
left (types still missing, choices put off). Then the skill `close`.

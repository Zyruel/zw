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
  domain/                only where needed
locale/                  ignored by git: session data, reviews
```

## 1. The mode

- `adopt` in the argument, or a repository that already has code or documents: adopt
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
   add.
4. A public repository: say how to turn on the personal data check (`git-hooks/pre-push` of
   this plugin, with `git config core.hooksPath <folder>`), or the project's own, and let the
   user run it.

## 3. Adopt an existing project

Map first, propose second, change only what the user chooses. Never rename, move or rewrite
an existing document.

1. **Read** `CLAUDE.md`, `.claude/` (skills, hooks, settings), the documents (`docs/`, the
   README, changelogs, lists of open items or manual tests). Not the code.
2. **Map** every document onto the types: a table with file, type, and one line on what it
   holds. One file can hold more than one type (a CLAUDE.md is often rules, architecture and
   next steps together). A type with no file is missing.
3. **Propose only what is missing**, usually the index, the decisions file and the queue,
   and the list "to try by hand" (step 2 of the new mode) if the project keeps none, in the
   open items or in a file of its own. Show the map and ask which to create. A new file
   follows the project's existing style and language, and the name the project uses for the
   user.
4. **What the project repeats of the base.** In `CLAUDE.md` and in the skills, find the
   passages the base now carries: language with the user, evidence before proposals, decided
   and proposed, how to ask, commit only when asked, the session close, what the guard
   blocks (`--no-verify`, force pushes, pushes to protected branches, recursive deletes on a
   variable), the session skills. For each: file and line, what it says, where it is now.
   Keep what is the project's: language of its documents, branch names, how to verify,
   domain rules, and rules more precise than the base.
5. **Ask before removing**, naming the passages (a yes to "all" is asked again by name).
   Say the cost: the base exists only where it is installed, so a session without it (a
   cloud session, another machine) loses what is removed.
6. **Remove and move.** A removed passage leaves nothing; a passage that moves to the index
   or the queue leaves a one-line pointer. The decision that removes them lists each passage
   and where it is now. Fix the other documents that pointed to a moved passage.
7. **Decisions** start with the decisions of this session. Older choices stay where they
   are; the index says where.
8. **The review** (`/zw:review`): a folder ignored by git for its data (`locale/` in
   `.gitignore`, or `--out` to a folder already ignored); `.claude/review.json` with the
   project's error categories, build command and process files, if it has them. If earlier
   review data exist elsewhere, copy the last `<cycle>-data.json` there, so the first review
   compares. A review skill of the project stays until this one has run on a real cycle.
   Run `collect.py` once on the last cycle to check the folder and the config.

## 4. The queue

`docs/prompt/README.md` holds the queue table (prompt, state, after, in parallel with) and
the prompt model. Copy the model from `${CLAUDE_SKILL_DIR}/../brief/SKILL.md`
("The model"), translated into the project's language, with the states in that language
(draft, ready, in progress), and the rules: one prompt is one session, about 40 lines; who
starts a prompt marks it in progress, who closes it removes its file (it stays in git) and
its row. Prompt files are named `NNN-name.md`. The fixed rules of the base are not written
in the model.

## 5. Close

Point by point: the map, what was created, what was removed and where it went, what is
left (types still missing, choices put off). Then the skill `close`.

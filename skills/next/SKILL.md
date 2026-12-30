---
name: next
description: Pick the next piece of work from the project's prompt queues (docs/prompt/ and docs/<area>/prompt/, under any folder) - show the ready prompts with their dependencies and the ones in progress, mark the chosen one "in progress" and start it. Use at the start of a session, when the user asks what is next, or names a prompt number to work on.
argument-hint: "[prompt number]"
allowed-tools: Bash(python -I -X utf8 ${CLAUDE_SKILL_DIR}/coda.py *) Bash(python3 -I -X utf8 ${CLAUDE_SKILL_DIR}/coda.py *)
---

# The next prompt

A prompt is one task for one session, in its own file in a queue of the project: a folder
with a `README.md` that holds the queue table and the prompt model. A queue is a
`docs/prompt/`, or one per area `docs/<area>/prompt/` (one level under `docs/`, the area is the
folder's name: `core`, `z-f`), under the project's root or any folder of it (`app/docs/prompt/`).
Each queue's README is the authority on its states and columns; use its words, in the
project's language. If the project has no queue, say so and stop.

The queues and the header line of each prompt, as they are now (`queue:` is a queue folder;
after a prompt's file, its name):

!`python -I -X utf8 ${CLAUDE_SKILL_DIR}/coda.py list || python3 -I -X utf8 ${CLAUDE_SKILL_DIR}/coda.py list`

Prompt numbers are unique across the project's queues. Name a prompt as the list does: the
number, with the folders that hold its queue in front, `docs` and `prompt` left out (`z-f/101`,
`app/023`; a prompt of the root's `docs/prompt/` is the number alone). A dependency is written
as a number or with that name; either finds it, in any queue.

## 1. Show the queue

The queues and the header line of each prompt are already above (the line run when the skill
loaded). Do not list them again with `ls`, in any form (`ls docs`, `ls docs/prompt`,
`ls docs/*/prompt`): the folders and file names are above, and a prompt's file is read only when you need more than its header line.

Then run `git remote`. If it prints nothing, there is no remote: do not run `git fetch` or
`git status -sb` for this, and write nothing about the remote in your answer (not "no remote",
not "nothing to fetch"); the answer starts with the queue. If it prints a remote, bring it up
to date: `git fetch -q`, then `git status -sb`. If the branch is behind its remote, say so
before the queue and offer to pull: another session (in the cloud, in another worktree) may
have closed prompts or changed the files of the one you are about to start. The session-start
line is not enough: it compares with the last fetched copy of the remote, so it can say "in
sync" when it is not.

Read each queue's table and each prompt's header line (state, after, in parallel with,
execution). A prompt that is closed has no file and no row in any queue: a dependency on it is
met. Show all the queues together, shortest first:

- **can start:** ready, every dependency closed, and not in conflict with a prompt in
  progress;
- **in progress:** with the branch or worktree written next to the state, if any;
- **waiting:** ready but with an open dependency (name it), or drafts.

Two prompts may run at the same time only if one lists the other under "in parallel with".
If a ready prompt has its dependencies met but a prompt in progress does not list it as
parallel, it waits, and you say why. If the table and a file disagree, the file wins: say so
and fix the table of that prompt's queue.

If the user gave a number, check it can start and go on; otherwise ask which one (one
question, the recommended one first: the one that unblocks the most others).

## 2. Check who runs it

The header's execution field (`Execution: model, effort`, in the project's words) says which
session runs the prompt. A prompt that changes code files is run by Sonnet at medium effort, by
a session other than the one that wrote it. This session is ${CLAUDE_EFFORT} effort, and you
know your model. A field written `—` means any session. This session matches the field when its
model is the field's and its effort is the field's or higher. If it does not match the
field, the prompt is not marked in progress and not worked on here: the right session runs it.

- **Open it yourself** when `start_session` is available (if it is only listed as a deferred
  tool, load it first with ToolSearch `select:mcp__ccd_session__start_session`, alone in its
  message), this session's effort is the field's or higher (`low`, `medium`, `high`, `xhigh`,
  `max`), and the model the
  field names is yours or a cheaper one: `start_session` can lower the model, never raise the
  effort or the model. Call it with `initiation` `user_asked` (the user named the prompt by
  running this skill, so there is no card to answer), `context` `fresh`, `use_worktree`
  `false` (the queue and the prompt file are in this folder), `model` the id of the model the
  field names (read it in this session: the list of current model ids in the environment, or
  the tool's description; never invent one), `effort` the field's effort, a `title` of the
  form `Prompt NNN: <title>`, a `prompt` that says: run `/<this skill's plugin>:next <number>`
  in this folder and work the prompt it opens, and a `background` (at least 80 characters)
  with the project, the prompt file, why this session was opened and that the check of who
  runs it was already done here. If its model or effort still do not match when it starts, it
  says so and stops: it does not open a third session. Then say in one line which session you
  opened (link it) and stop: marking the prompt in progress is the new session's step.
- **Say how to open it** when `start_session` is not there, refuses, this session's effort is
  below the field's, or the field names a higher model than yours: say so, and say how to
  start the right session (the queue README says how; in the desktop app, model and effort
  are picked under the message box before the first message; from a terminal
  `claude --model sonnet --effort medium`), then run this skill there with the number. Stop
  there.

A field that is **missing** (the project's prompt model has no such field, or the prompt is older
than it) does not mean any session. Read the prompt's steps and the files they name:

- they change code files (`.py`, `.sh`, `.ts`, `.cpp`, `.gd` and the like, not skills,
  documents or configuration): treat the prompt as `Sonnet, medium effort`, say so naming the file
  that decided it and that the field is missing, and check the session as above;
- they change only documents or skills: any session;
- you cannot tell: ask the user once, naming the files in doubt.

## 3. Is the prompt out of date?

A prompt is written at one moment and run at another; the files and decisions it rests on may
have changed in between. Only in the session that will work the prompt (step 2 did not stop),
and only if the project is a git repository:

1. The commit that last touched the prompt's file: `git log -1 --format=%H -- <prompt file>`.
   No output means the prompt is not committed yet: skip this whole step, without saying so.
2. The files the prompt names in "to read" and "to do" (the project's words for those
   sections) that exist. Leave out prompt files and queue READMEs: they change at every close.
   The commits since, on those files: `git log <commit>..HEAD --oneline -- <files>`.
3. What the prompt cites, with or without commits in item 2. Each section, entry or function
   it cites as existing (not what it asks to create): look for it in the file as it is now, by
   a distinctive part of its name (a prompt often shortens titles). An old version of the file
   proves nothing. If it is not there, look for where it moved; if it is gone, name it and the
   commit that removed it (`git log -S"<part>" --oneline -- <file>`): the prompt is out of
   date. If it is there and item 2 found commits on its file, `git diff <commit> HEAD --
   <file>` says whether it changed.
4. The project's register of decisions (the file its documents index names for decisions; if
   there is none, skip this item): what changed since, `git diff <commit> HEAD --unified=0 --
   <register>`, read for the entries added or changed (a hunk shows only the changed line: read
   the lines above it in the file for the entry's number). The commits say when an entry
   changed, not the date written inside it.

Ask only if a cited entry changed, moved or is gone, or the register has a new decision: say
which in a few lines (each entry with the commit that changed or removed it, each new decision
by its number) and ask one question: update the prompt first (recommended) or run it as
written. Mark nothing in progress before the answer. If the user says update, change the prompt
file to match, tell them what you changed, and go on to step 4 with the updated prompt.
Otherwise do not ask: if items 2 or 4 found changes, say so in one line and go on; if they
found none, say nothing about this step.

## 4. Mark it in progress

- In the prompt's header line and in its row of its own queue's table, set the state to
  that queue's word for "in progress", with the script, not by hand:
  `python -I -X utf8 ${CLAUDE_SKILL_DIR}/coda.py start <queue folder> <number> "<word>"`
  (for example `start docs/prompt 029 "in progress"`). It keeps the file's line endings.
- If the session works on a branch or in a worktree other than the main checkout, write it
  next to the state (`"in progress · branch feat/x"` as the word): a parallel session and the
  closing need to know where the work is, and they cannot see uncommitted files in another
  worktree.
- Do not commit for this alone, unless the project's rules say so.

## 5. Start the work

1. Read only what the prompt lists under "to read", then its steps.
2. If the prompt lists choices for the user, ask them first (skill `decide`).
3. Work the steps. The project's own documents say how to verify and what not to touch.
4. When the work is done, close with the skill `close`.

If the user wants a parallel prompt started too, it runs in its own session: tell them to
open one and run this skill there with the number.

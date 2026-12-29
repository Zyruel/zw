---
name: brief
description: Write a brief that hands work to a new session - either a new prompt for the project's queue, or a hand-over of the current task when the context is full or the subject changes. Same model as the project's prompts, only what the new session cannot find by itself. Use when the user asks to pass the work on, split off a task, or write a prompt for later.
argument-hint: "[what to hand over]"
---

# A brief for a new session

A new session knows only the brief and the repository. Write what it cannot find by itself;
point to the rest.

## The model

Use the prompt model of the queue the prompt goes in (in its `README.md`: `docs/prompt/` or
`docs/<area>/prompt/`, under any folder), in the project's language; if that README points to another queue's
model, use that one. If the project has none, use this one:

```text
# NNN · Title
State: draft | ready | in progress · After: NNN · In parallel with: NNN · Execution: model, effort

## Goal
One sentence: what is true at the end of the session that is not true now.

## Why
Where it comes from (open item, decision, review) and what it unblocks.

## To read
Only the files or items it needs.

## To do
Numbered steps, only those the skills do not already give.

## Out of scope
What is not touched; what is proposed without doing it.

## To ask the user
The choices that are the user's, if already known.

## Done when
Checks anyone can verify.
```

Execution is the model and effort of the session that will run the prompt: a prompt that
changes code files says `Sonnet, medium effort`, the others `—` (the model of whoever starts
it). Code means code files only, not skills or documents. A prompt for code is written by a
session with Opus at medium effort or more: this session is ${CLAUDE_EFFORT} effort, and you
know your model; if it is less, say so before writing. If the project's model has no such
field, add it to the header line anyway.

Rules, whatever the model: one prompt is one session (if it does not fit, two prompts with
their dependency; about 40 lines is the hint, about 60 when Execution names Sonnet, see the
next section). The fixed rules (language, how to ask, how to close) are not repeated: the base
and the project bring them.

## A prompt for Sonnet

When Execution names Sonnet, the session that runs the prompt did not write it and will search
for whatever the prompt leaves out: in the comparison of 20 such prompts it searched 40 times,
nearly all in the prompts that gave no code points or no test command. So write it more
complete (D-047), and put these four things in "To do" and "Done when":

- **Where in the code:** the files, the functions or the places to change, with their callers
  in other files.
- **How to build and test:** the exact command of the build and of the tests, and the
  project's own measuring or test tool if there is one (not only "run the tests").
- **When to stop:** what to do with the defects the project's own check finds (fix them, or
  stop and say), and a "Done when" that can be verified inside the session, so the session
  does not end with a question to the user.
- **Where it starts from:** the state of the work the prompt depends on: what is closed *and
  committed*. A header that says "056 closed" is wrong if 056 is not committed.

Before writing, read in this session every place in the code the prompt names: a function or
a file that is not there, or a place that cannot work (an include order, a folder), makes the
session build on a false fact. If you did not read it, write "not verified" next to it.

## Which brief

- **A new prompt for the queue:** if the project has more than one queue (`docs/prompt/`
  and `docs/<area>/prompt/`, under any folder) and the task does not say which area, ask. Take the next free
  number: numbers are unique across all the queues, so look in every queue and in git history
  (`git log --all --format= --name-only -- ':(glob)**/docs/prompt/*' ':(glob)**/docs/*/prompt/*'`). Write the file,
  add its row to that queue's table with the dependencies; a dependency in another queue is
  written with the queue's folders in front of the number, `docs` and `prompt` left out
  (`z-f/101`, `app/023`; `NNN` alone for the root's `docs/prompt/`). State "ready" only if every choice it
  needs is made or listed under "to ask"; otherwise "draft". Then the new file and its row
  are uncommitted: ask for their commit, naming the two (or commit them, if the project says
  Claude commits); do not leave them for the next session to find.
- **Hand-over of the current task:** if the task comes from a prompt, the brief names that
  prompt and adds only a "where it stands" part. Otherwise write the whole brief. In both
  cases give the new session:
  - what is done, with the files, and what is changed but not committed;
  - what was decided in chat, with the user's reason, and what is still only proposed;
  - what was tried and failed, so it is not tried again;
  - what is verified and what is not;
  - the next step.

  Give the brief as one fenced block the user can paste into the new session, and say which
  folder the session must start from.

## A brief for a child session

A session that another session starts (`start_session`, a hand-over, a phase of a plan) is a
child; the one that started it is the parent. Whatever the brief above, a child's brief says
these things, in a few lines:

- **`.claude/` of the main folder:** a child that only shares the folder may be refused edits
  to its `.claude/` (skills, hooks, settings). It writes the change exact (file, old text, new
  text) in its final report, and the parent applies it when the note arrives; it does not
  start another session for two lines.
- **Decisions:** a decision the child takes is written down and taken off the parent's list
  of questions in the plan, so the user is not asked twice.
- **Who commits:** say it. Either the child commits its own files by name (when the project's
  rules allow it, and never another phase's files), or it lists the files it leaves and the
  parent commits. Without a word in the brief, `close` applies: the parent commits, unless
  the user asked the child for work beyond the brief.
- **How it ends:** with the skill `close`, which also stops the test instances the child
  started, by PID. When the work is finished, committed and nothing is pending, the child
  archives itself, if the session has the app's tool for it and the user allows it; if
  something is left, it says what and where it is written, and does not archive.

## Check before giving it

- Every fact in it was read or measured in this session; anything else is marked as not
  verified.
- No step that the project's skills or documents already cover.
- "Done when" can be checked by someone who was not here.

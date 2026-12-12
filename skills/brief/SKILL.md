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
`docs/<area>/prompt/`), in the project's language; if that README points to another queue's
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
changes code files says `Sonnet, high effort`, the others `—` (the model of whoever starts
it). Code means code files only, not skills or documents. A prompt for code is written by a
session with Opus at medium effort or more: this session is ${CLAUDE_EFFORT} effort, and you
know your model; if it is less, say so before writing. If the project's model has no such
field, add it to the header line anyway.

Rules, whatever the model: one prompt is one session (if it does not fit, two prompts with
their dependency; about 40 lines is the hint). The fixed rules (language, how to ask, how to
close) are not repeated: the base and the project bring them.

## Which brief

- **A new prompt for the queue:** if the project has more than one queue (`docs/prompt/`
  and `docs/<area>/prompt/`) and the task does not say which area, ask. Take the next free
  number: numbers are unique across all the queues, so look in every queue and in git history
  (`git log --all --format= --name-only -- docs/prompt/ 'docs/*/prompt/'`). Write the file,
  add its row to that queue's table with the dependencies; a dependency in another queue is
  written `area/NNN` (`NNN` alone for `docs/prompt/`). State "ready" only if every choice it
  needs is made or listed under "to ask"; otherwise "draft".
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

## Check before giving it

- Every fact in it was read or measured in this session; anything else is marked as not
  verified.
- No step that the project's skills or documents already cover.
- "Done when" can be checked by someone who was not here.

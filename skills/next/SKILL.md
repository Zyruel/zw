---
name: next
description: Pick the next piece of work from the project's prompt queues (docs/prompt/ and docs/<area>/prompt/) - show the ready prompts with their dependencies and the ones in progress, mark the chosen one "in progress" and start it. Use at the start of a session, when the user asks what is next, or names a prompt number to work on.
argument-hint: "[prompt number]"
---

# The next prompt

A prompt is one task for one session, in its own file in a queue of the project: a folder
with a `README.md` that holds the queue table and the prompt model. A project has the queue
`docs/prompt/`, or one queue per area `docs/<area>/prompt/` (one level under `docs/`, the area
is the folder's name: `core`, `z-f`), or both. Each queue's README is the authority on its
states and columns; use its words, in the project's language. If the project has no queue,
say so and stop.

The header line of each prompt, as it is now:

!`head -n 2 docs/prompt/[0-9]*.md docs/*/prompt/[0-9]*.md 2>/dev/null || true`

Prompt numbers are unique across the project's queues. Name a prompt of an area queue with
the area in front (`z-f/101`), one of `docs/prompt/` with the number alone. A dependency is
written `NNN` or `area/NNN`; either finds it, in any queue.

## 1. Show the queue

First bring the remote up to date: `git fetch -q`, then `git status -sb`. If the branch is
behind its remote, say so before the queue and offer to pull: another session (in the cloud,
in another worktree) may have closed prompts or changed the files of the one you are about to
start. The session-start line is not enough: it compares with the last fetched copy of the
remote, so it can say "in sync" when it is not.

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
session runs the prompt. A prompt that changes code files is run by Sonnet at high effort, by
a session other than the one that wrote it. This session is ${CLAUDE_EFFORT} effort, and you
know your model. If they do not match the field, say so before marking it in progress, and
say how to start the right session (the queue README says how; in the desktop app, model and
effort are picked under the message box before the first message; from a terminal
`claude --model sonnet --effort high`), then run this skill there with the number. Go on
here only if the user says so. A field written `—` means any session.

A field that is **missing** (the project's prompt model has no such field, or the prompt is older
than it) does not mean any session. Read the prompt's steps and the files they name:

- they change code files (`.py`, `.sh`, `.ts`, `.cpp`, `.gd` and the like, not skills,
  documents or configuration): treat the prompt as `Sonnet, high effort`, say so naming the file
  that decided it and that the field is missing, and check the session as above;
- they change only documents or skills: any session;
- you cannot tell: ask the user once, naming the files in doubt.

## 3. Mark it in progress

- In the prompt's header line and in its row of its own queue's table, set the state to
  that queue's word for "in progress".
- If the session works on a branch or in a worktree other than the main checkout, write it
  next to the state (`in progress · branch feat/x`): a parallel session and the closing need
  to know where the work is, and they cannot see uncommitted files in another worktree.
- Do not commit for this alone, unless the project's rules say so.

## 4. Start the work

1. Read only what the prompt lists under "to read", then its steps.
2. If the prompt lists choices for the user, ask them first (skill `decide`).
3. Work the steps. The project's own documents say how to verify and what not to touch.
4. When the work is done, close with the skill `close`.

If the user wants a parallel prompt started too, it runs in its own session: tell them to
open one and run this skill there with the number.

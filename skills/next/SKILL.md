---
name: next
description: Pick the next piece of work from the project's prompt queue (docs/prompt/) - show the ready prompts with their dependencies and the ones in progress, mark the chosen one "in progress" and start it. Use at the start of a session, when the user asks what is next, or names a prompt number to work on.
argument-hint: "[prompt number]"
---

# The next prompt

A prompt is one task for one session, in its own file in the project's queue (usually
`docs/prompt/`, with a `README.md` that holds the queue table and the prompt model). The
queue README is the authority on its states and columns; use its words, in the project's
language. If the project has no queue, say so and stop.

The header line of each prompt, as it is now:

!`head -n 2 docs/prompt/[0-9]*.md 2>/dev/null || true`

## 1. Show the queue

First bring the remote up to date: `git fetch -q`, then `git status -sb` (or
`git rev-list --count HEAD..@{u}`). If the branch is behind its remote, say so before the
queue and offer to pull: another session (in the cloud, in another worktree) may have closed
prompts or changed the files of the one you are about to start. The session-start check is not
enough: it compares with the last fetched copy of the remote (in one project a session started
"in sync" while a pull request had already been merged on the remote).

Read the queue table and each prompt's header line (state, after, in parallel with). A
prompt that is closed has no file and no row: a dependency on it is met. Show, shortest
first:

- **can start:** ready, every dependency closed, and not in conflict with a prompt in
  progress;
- **in progress:** with the branch or worktree written next to the state, if any;
- **waiting:** ready but with an open dependency (name it), or drafts.

Two prompts may run at the same time only if one lists the other under "in parallel with".
If a ready prompt has its dependencies met but a prompt in progress does not list it as
parallel, it waits, and you say why. If the table and a file disagree, the file wins: say so
and fix the table.

If the user gave a number, check it can start and go on; otherwise ask which one (one
question, the recommended one first: the one that unblocks the most others).

## 2. Mark it in progress

- In the prompt's header line and in its row of the queue table, set the state to the
  queue's word for "in progress".
- If the session works on a branch or in a worktree other than the main checkout, write it
  next to the state (`in progress · branch feat/x`): a parallel session and the closing need
  to know where the work is, and they cannot see uncommitted files in another worktree.
- Do not commit for this alone, unless the project's rules say so.

## 3. Start the work

1. Read only what the prompt lists under "to read", then its steps.
2. If the prompt lists choices for the user, ask them first (skill `decide`).
3. Work the steps. The project's own documents say how to verify and what not to touch.
4. When the work is done, close with the skill `close`.

If the user wants a parallel prompt started too, it runs in its own session: tell them to
open one and run this skill there with the number.

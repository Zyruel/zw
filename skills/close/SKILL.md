---
name: close
description: Close a work session - run the project's checks, compare point by point what was asked with what is done and what is not verified, update the documents the session touched, close the prompt it came from, and a two-line retrospective. Use when the work of the session is finished, or when the user says to wrap up or close.
---

# Closing a session

The project's own documents say how to verify, how each document is updated and whether
Claude commits; this skill is the order of the steps. Follow the project where it says more.

## 1. Checks

- Run the project's checks (the "how to verify" of its `CLAUDE.md` or docs) on what the
  session changed. If code changed after the last check or review, run them again.
- Note what passed, what failed, and what could not run (no device, no login, needs the
  user's eyes).

## 2. Point by point

Take the request: the prompt's steps and its "done when", or the user's own words. For each
point, one line:

- **done**, with the evidence (file, test, command output);
- **not done**, and where it is now written (an open item, an idea, a prompt);
- **not verified**, and what would verify it. A thing only the user can check goes on the
  project's "to try by hand" list, if it has one.

Never mark a point done on an impression. Anything the session did beyond the request is
named too, so the user can see it.

## 3. Documents

- Update the documents the session touched, each in the way the project's docs index says
  (decisions are added, not rewritten; an open item that closed leaves the open items; an
  option not chosen goes to the ideas).
- A file born, renamed or removed: update the docs index.
- What is left is written somewhere: say where. A loose end with no home is a new open item
  or a new prompt.

## 4. The prompt

If the session came from a prompt of the queue:

- **every "done when" is met:** remove the prompt file (`git rm`: it stays in git history)
  and its row in the queue table. Prompts that waited only on it can now start: say which.
- **something is missing:** do not close it without the user's yes. Propose either keeping
  it in progress, or setting it back to ready with its steps rewritten to what is left.
- **parallel work:** if a prompt listed as "in parallel with" this one ran on another branch
  or worktree, the two have never been tested together. Say so, name both branches, and
  propose a step that merges them and runs the checks. Merge only on the user's yes.

## 5. Retrospective (two lines)

- A step done by hand twice in this session, or a script written on the fly: propose a tool
  or a skill, and write it down as an open item or a prompt.
- A step that went wrong for a reason that will come back: write the lesson in the skill
  that covers that step (one line), not in memory.

## 6. Hand over

- Commit only if the project's rules or the user say so; otherwise list the changed files
  and ask.
- **Work left uncommitted is written down, not only said.** If the session ends with changes
  not committed (its own, or another session's it found and left), add a row to the queue
  table, or to the open items if the project has no queue: "on hold: what, the files, what is
  missing (a test, the user's look, the commit)". The commit that takes those changes removes
  the row. A session that starts in that folder reads it there instead of rebuilding the state
  from git (in one project: 14 files left uncommitted for 13 hours, three sessions started on
  top of them, and the user had to ask where things stood).
- Tell the user in a few lines: what changed, the checks, what is left and where it is
  written, the commit if any.

---
name: close
description: Close a work session - run the project's checks, compare point by point what was asked with what is done and what is not verified, update the documents the session touched, close the prompt it came from, and a two-line retrospective. Use when the work of the session is finished, or when the user says to wrap up or close.
allowed-tools: Bash(python -I -X utf8 ${CLAUDE_SKILL_DIR}/../next/coda.py *)
---

# Closing a session

The project's own documents say how to verify, how each document is updated and whether
Claude commits; this skill is the order of the steps. Follow the project where it says more.

## 1. Checks

- Run the project's checks (the "how to verify" of its `CLAUDE.md` or docs) on what the
  session changed. If code changed after the last check or review, run them again.
- The commands in `"verify"` of `.claude/review.json`, if the project has it: run each as written
  there, in the foreground, alone or chained with `&&` (no pipe, no `;` after it): zw's cycle
  check counts only a run whose exit code it can see.
- Note what passed, what failed, and what could not run (no device, no login, needs the
  user's eyes).
- **Review of the code.** If the session changed code files (`.py`, `.sh`, `.ts`, `.cpp`,
  `.gd` and the like; not skills, documents or configuration: the same test as `next`, step 2),
  run `/code-review medium` on the session's diff, without `--fix`, before the commit is
  proposed. A new file git does not track yet is not in that diff: before the review, mark
  each new file of the session with `git add -N <file>` (its name goes in the index, not its
  content), so the review reads it. If the user already ran one after the last change to the
  code, skip it and say so.
  Fix what it confirms and run the checks again. Every finding ends in one of three places:
  fixed; shown wrong, with the line of code or the check that shows it; or written, before the
  commit, in the project's open items (the file its docs index names for them): the file, the
  failure scenario, and why it is not fixed. A finding that is minor (a nit) or that the
  review did not verify is written too, unless it is fixed or shown wrong: leaving it only in
  the hand over is not one of the three. Wrong means its failure scenario cannot happen; code
  that was there before, or the same line elsewhere in the project, does not make it wrong.
  If the project has no such
  file, say so and propose where. The hand over says where each one is written, without
  repeating it. A new mechanism is not built here: it becomes a prompt.
- **Second review, after a fix.** If a fix changed code, review each corrected function
  again in full, not only the fixed line, asking whether the same kind of problem is still
  in it: for a path, every form of it; for an input, every caller. `/code-review` cannot do
  this: a path target reviews only that path's diff, and outside `ultra` it takes no question
  ([code-review-local](https://code.claude.com/docs/en/code-review-local); the skill's own
  instructions read the diff). So read the functions yourself, then run `/code-review medium`
  again on the session's diff, which now holds the fix. Once only: what it finds is fixed and
  said, with no third review; what is not fixed is written as above.
- **Mark of the review.** A commit that holds code reviewed in this step ends its message with
  the line `Code-Review: <level>`, in the last paragraph with the other trailers (the fixes made
  after the second review are covered too: this step ends there). `release` reads it. No line
  when the review did not run, or the code changed again outside this step. If an independent
  agent reviewed the last version of the code in place of `/code-review`, the line is
  `Code-Review: agent`.

## 2. Point by point

Take the request: the prompt's steps and its "done when", or the user's own words. For each
point, one line:

- **done**, with the evidence (file, test, command output);
- **not done**, and where it is now written (an open item, an idea, a prompt);
- **not verified**, and what would verify it. A thing only the user can check goes on the
  project's "to try by hand" list, if it has one, in the form `verify`, step 4, gives.

Each finding of the code review (step 1) has its line too: **fixed**, with the file;
**wrong**, with what shows it; or **written in** the file of the open items.

Never mark a point done on an impression. Anything the session did beyond the request is
named too, so the user can see it.

## 3. Documents

- Update the documents the session touched, each in the way the project's docs index says
  (decisions are added, not rewritten; an open item that closed leaves the open items; an
  option not chosen goes to the ideas).
- A file born, renamed or removed: update the docs index.
- What is left is written somewhere: say where. A loose end with no home is a new open item
  or a new prompt.
- Changes left uncommitted (the session's own, or another session's it found and left) are
  written down too, as an open item: what, the files, what is missing (a test, the user's
  look, the commit). The commit that takes those changes removes the item. The next session
  reads the state there instead of rebuilding it from git.

## 4. The prompt

If the session came from a prompt of the queue:

- **every "done when" is met:** remove the prompt file and its row in the table of its own
  queue (`docs/prompt/` or `docs/<area>/prompt/`, under any folder) with the script, not by hand:
  `python -I -X utf8 ${CLAUDE_SKILL_DIR}/../next/coda.py close <queue folder> <number>`. It
  does `git rm -q -f` on the file (`-f` because marking it in progress modified it; it stays in
  git history), takes out the row, and prints the prompts of that queue that waited only on
  it and can now start. Say them; then look in the other queues for the prompt's name as `next`
  gives it (`z-f/101`, `app/023`) after After:, and say those too.
- **something is missing:** do not close it without the user's yes. Propose either keeping
  it in progress, or setting it back to ready with its steps rewritten to what is left.
- **parallel work:** if a prompt listed as "in parallel with" this one ran on another branch
  or worktree, the two have never been tested together. Say so, name both branches, and
  propose a step that merges them and runs the checks. Merge only on the user's yes.

## 5. Retrospective (two lines)

It is not skipped when Claude started `close` itself at the end of a prompt. With nothing to
propose, one line says so.

- A step done by hand twice in this session, or a script written on the fly: propose a tool
  or a skill, and write it down as an open item or a prompt.
- A step that went wrong for a reason that will come back: write the lesson in the skill
  that covers that step (one line), not in memory.

- The commit that closes the prompt, or takes it out of the queue, has a `Lesson:` line with
  the other trailers: `Lesson: none`, or the path of the skill file corrected.

## 6. Hand over

- Stop the test instances this session started (a server, a program, a window), by their PID
  or task id and no others: one left running can block the next build.
- Commit only if the project's rules or the user say so; otherwise list the changed files
  and ask. A "zw cycle check" warning at that commit says what is missing: do it, or say it to
  the user; `Skip-checks: <reason>` in the message records why it is skipped.
- **A child session** (started by another session; see `brief`): if the user asked it for
  work beyond its brief, it commits its own files by name, when the project's rules allow
  it; otherwise it lists the files it leaves and says that the parent commits. If the brief
  says the child archives itself, it does so only with the work committed and nothing
  pending.
- Tell the user in a few lines: what changed, the checks, what the code review found and
  what was fixed (or that there was none, or that the user's own was used), the second review
  and what it found (or that no fix needed one), what is left and
  where it is written, the commit if any.
- **Three fixed headings.** The message has them, in the user's language: *Point by point*
  (step 2), *Not verified* (the points not verified, with what would verify them),
  *Retrospective* (step 5). A part with nothing to say keeps its heading and one line that
  says so. This holds also when Claude started `close` itself at the end of a prompt. Before
  ending the message, check that the three headings are in it; add the one that is missing.
- **A new subject, a new session.** If the session closed a prompt and its work is committed,
  the message ends with one line: a request on another subject goes to a new session, which
  starts from far less context than this one rereads at each turn. "Closed a prompt" stands for
  "long": Claude cannot see how much context it uses, since the context usage goes to the
  status line script and to the user's `/context`, not to the model
  ([statusline](https://code.claude.com/docs/en/statusline),
  [context-window](https://code.claude.com/docs/en/context-window)). If the user then asks for
  something on another subject here, say it once and offer a new session (`brief`).

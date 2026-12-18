---
name: verify
description: Verify that the work runs - read the project's own "how to verify", run its checks, look at the result itself (screen, frames, log) and not only the exit code, keep the user's data safe during the test, put what Claude cannot check on the project's "to try by hand" list, and report passed, failed and not verified. Use after a change and before saying it works, before asking the user to test, or when the user asks whether something works.
argument-hint: "[what to verify]"
---

# Verifying the work

The project's own documents say how its code is verified (commands, test data, what shows on
screen). This skill is the method, the same in every project: it holds no command of any
project. A project may have a skill of its own for its checks (a build, a test window, a game
recorder): that is its "how to verify", and this skill uses it.

## 1. How the project verifies

- Read the project's "how to verify": its `CLAUDE.md`, its docs index, its skills for tests,
  builds or the screen. What to verify is the argument; without one, what the session changed
  (`git status`, `git diff`).
- If the project says nothing, ask the user once (skill `decide`): how is it built, tested,
  looked at? Propose where to write the answer (usually the project's `CLAUDE.md`) and write
  it only with their yes. Until then, say what you ran and what you guessed.
- Before running, list what these checks cannot show: a touch screen, a native file dialog, a
  held key, a device or a network that is not here, a login. Step 4 needs that list.

## 2. Run, then look

- Run the checks the project names, on what changed, and read their output: warnings, skipped
  tests, an exit code of 0 with an error in the text. A build that ends is not a program that
  works.
- Then look at the thing itself, the way the project allows: the screen, frames recorded from
  the running program, the log it writes, the file it produced. Say what you saw and where
  (the frame, the line, the file), not "it looks fine".
- A check you could not run (no device, no login, the user is working on the machine) is not
  skipped in silence: it goes to step 4.

## 3. The user's data

- Before a test that writes where the user's data live (settings, a save game, a profile, a
  database), find where the program keeps them. If the test can reach them, use a separate
  copy or the test data the project keeps for it; failing that, set the real ones aside with
  a checksum and put them back after the test, also when it fails or the program stops.
- After the test, check they are as before (checksum, diff) and say so in the report. If they
  are not, tell the user at once, with the path of the copy.
- No test on the real data "just once": if none of this is possible, the test does not run, and
  it goes to step 4.

## 4. What is left for the user

What Claude could not verify goes on the project's list "to try by hand" (in the project's
language), kept where the project keeps its open items; if there is no list, add a section for
it there. One entry for each thing:

- what to try: the steps in a line or two, so the user does not have to rebuild them;
- the starting state: what must be true before the first step (a key already set, a setting,
  a file that exists), checked by Claude now or asked of the user when only they can see it
  ("is the key already protected?"), never assumed: the state may have changed since the code
  was written;
- what must happen, and where that is known: the function in the code, the file and line, the
  page of the documentation. Not from memory: a message the code shows in another case, a
  program the README says opens instead. If no source says it, write "to verify" in place of a
  result;
- what is already verified, and by whom: by Claude, and how; by the user, and when;
- since when (the date), so that an entry left for weeks can be seen.

A value to check, by Claude or in the steps for the user (a registry key, a setting), is read
on its own, with a command that prints only that value: inside an output with other tables it
can look empty when it is not.

The entry leaves the list when the user has tried it; the result goes where the project keeps
such things (a fix, a decision, the changelog).

## 5. The report

Three groups, each line with its evidence, never "should work":

- **Passed:** what ran or was seen, and the output, frame, file or line that shows it.
- **Failed:** what, the message, and where it is now written (a fix, an open item).
- **Not verified:** what and why (no device, no login, the checks cannot show it) and the entry
  added to the list "to try by hand".

The skill `close` notes the same in its step 1 (passed, failed, could not run) and sends what
only the user can check to the same list in its step 2.

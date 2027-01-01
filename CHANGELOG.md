# Changelog

## 0.9.8

- Cycle check: closing a prompt with two commits (the code with `Code-Review:`, then the close
  without it) no longer warns. When the closing message has no such line and all code is
  committed, the line is read from the last commit of code since the prompt started. To change in
  your projects: nothing.

## 0.9.7

- `close`: every code review finding is fixed, minor ones too. Only a finding whose fix needs a
  new mechanism or a choice of yours is written in the open items. To change in your projects:
  nothing; a project rule that tells `close` to defer nits now says the opposite.
- `next` (zw#20): before marking a prompt in progress, it looks in today's files for each
  section, entry or function the prompt cites as existing, and names the ones that are gone with
  the commit that removed them. It now asks "update the prompt or run it as written?" only when
  a cited entry changed, moved or is gone, or there is a new decision; commits that touch
  nothing cited get one line. To change in your projects: nothing.
- `review`, `collect.py` (zw#19): a session whose file is in more than one transcript folder of
  the project (the main one and a worktree) was counted once per copy, and `--dialog` stopped
  with "2 sessions start with …". It now counts once, from the biggest copy, with the subagents of
  every folder. A cycle collected again can give lower numbers. To change in your projects:
  nothing.
- `next` and `close`, `coda.py`: a queue row with an empty cell (`| pronto | | |`) was not found,
  and the script stopped with "0 rows of NNN". It is now read. To change in your projects:
  nothing.

## 0.9.6

- A cycle check at the close of a prompt that changed code: a warning, nothing is blocked, when
  the project's verification commands did not pass after the last change, or the commit has no
  review or no `Lesson:` line. `Skip-checks: <reason>` skips it; `review` counts both. New hooks
  on `Bash`, `PowerShell`, `Skill` and `Agent` calls, which need Python. To change in your
  projects: add `"verify": [...]` to `.claude/review.json` with the commands that verify the
  project, or the warning says the tests are not checked.
- Prompt queues can sit under any folder of the repository (`app/docs/prompt/`,
  `trips/japan/docs/prompt/`), not only in the root's `docs/`. `/zw:next` lists them all (from
  git, so ignored folders are left out) with a new `coda.py list`, the guard sees a prompt in
  progress in any of them, `brief` takes the next number across all, and the review counts the
  prompts closed there. A prompt is named with the folders that hold its queue, `docs` and
  `prompt` left out (`app/023`). To change in your projects: nothing; a review of a past cycle
  may now count more closed prompts.
- `close` and `release`: a commit that holds code reviewed by `close` ends its message with a
  `Code-Review: <level>` line, and `release` reads from `git log` which code commits have no such
  line, instead of looking for past reviews in the session transcripts. Commits made before this
  version have no line, so the first release after it reviews them again. To change in your
  projects: a rule on the form of commit messages that does not allow that line.
- `release` and `review` write the command of the next step (`/zw:review <version>`,
  `/zw:next <number>`) and no longer propose a session for it: a session started from a card
  reports back, and the whole context of the first one is read again. To change in your
  projects: nothing.
- `review`, `collect.py --dialog`: after each of the user's messages (and answers to a question
  of Claude) a line says how many turns and how many tokens read from the cache the work that
  followed has cost, with the total at the end. To change in your projects: nothing.
- `review`: a message the user sends while Claude is working was not seen; it is now listed,
  counted among the user's messages and ends a stretch in `--dialog`. A review may count more
  messages than the one before. To change in your projects: nothing.
- `brief` and `next`: a prompt that changes code files is run by Sonnet at medium effort, not
  high; `next` works it in a Sonnet session at medium effort or more, and opens one itself from a
  session at medium or more. To change in your projects: the queue's README and the prompts not
  yet run that say `Sonnet, high effort`.

## 0.9.5

- `review`, data file: the messages that a button of the desktop app writes in the user's name
  (apply the findings of `/code-review`, commit, continue after an error) are no longer counted as
  the user's: the summary says "plus N from the app's buttons" and they are not listed. They are
  recognised by their text; for commit and continue only the Italian one is known. Commits and
  closed prompts are now counted up to the date of the tag, like the sessions: a prompt closed
  after the tagged commit and before the tag was left out. To compare with the cycle before: its
  count of user messages still holds the app's ones. To change in your projects: nothing.
- `review`: a chosen proposal that changes code (a script, a hook, a program, their tests) is now
  written as a prompt with `brief`, and no longer applied in the review session, which applies only
  text (skills, settings, `CLAUDE.md`, documents). In two reviews of this plugin's repository about
  three quarters of the tokens read were spent after the choice, mostly writing code in a long
  context. To change in your projects: a rule or skill of yours that expects the review to apply
  code.

## 0.9.4

- `decide` (zw#17): choice and reason are asked in one question. Each option says why to choose
  it, choosing it confirms that reason too, and a different one is written in "Other". Nothing of
  the decision is written or committed while its choice or reason is still open, and "reason
  proposed by Claude" stays for a reason the user has not seen. To change in your projects: a
  `CLAUDE.md`, rule or skill of yours that asks the reason after the choice, or that keeps every
  reason Claude suggested as Claude's until it is confirmed apart, needs the same exception.
- `next` and `close`, `coda.py`: a queue row whose link text holds the title,
  `| [150 · Title](150-name.md) | ...`, was not found (`0 rows of 150 ... expected one`), and the
  queue had to be edited by hand. The number is now read from the file the link points to, so the
  text may be the number alone or the number with the title, also with `[brackets]` inside it
  (zw#18). To change in your projects: nothing.
- `guard.sh`: `git -c <key=value> push`, with no branch named, was not stopped. The guard reads the
  options before the subcommand with `case`, and with `nocasematch` on `-c` (a config value) matched
  `-C` (a path): the value became the directory of the push, which does not exist, so the current
  branch was never read and a push of a protected branch went through (`git -c user.name=A push`
  on `main`). `-C` and `-c` are now told apart. Found by a new matrix in `prove/guardia.sh`: every
  command the guard stops with git (`commit --no-verify` and `-n`, `merge` and `push --no-verify`,
  a push to a protected branch with `-f`, `+ref`, `--force-with-lease` or no branch, `git config
  zw.protectedBranches`, `checkout|restore|rm|mv` of a settings file) is tried again behind 11 forms
  of the Bash command and 7 of PowerShell (`-C`, `-c`, `--git-dir`, `--work-tree`, `--namespace` with
  a quoted value with a space, the program from a quoted path with a space, with `&` in PowerShell,
  a `VAR="a b"` prefix, a command before), each with a twin that must pass. 654 new checks; the
  other forms found no defect. To change in your projects: nothing.
- `review`, `collect.py`: for each session that called `close`, the data file says whether the
  messages after the call have the three fixed headings of the closing message (*Point by point*,
  *Not verified*, *Retrospective*, zw#13), and which sessions called `close` more than once. The
  headings are looked for in English and in Italian; a project in another language gives three
  patterns as `close_titles` in `.claude/review.json`. It is a count of the messages, not a
  judgment of them. To change in your projects: nothing. Number to watch: "closings without
  «retrospective»" in the summary and in the comparison table (the first review after this
  version has no number to compare with).

## 0.9.3

- `review`, `collect.py`: Python written on the fly is now found when it is run as
  `python -I -X utf8 - <<'EOF'` or `python -X utf8 -c ...`, the form the base prescribes.
  `-X` and `-W` take a value, and the pattern stopped at it: the summary counted 7 inline
  Python commands in a cycle that had 78 (53 writing files), and the table of the commands
  said so. The "inline Python" number of every project reviewed before this version is too
  low: do not compare it with the next one. To change in your projects: nothing. Number to
  watch: "inline Python" in the summary equals the `python (inline code)` row of the commands.
- `next`, step 4, and `close`, step 4 (zw#10): marking a prompt "in progress" and closing it are done by
  one script, `coda.py` (`start <queue folder> <number> "<word>"`, `close <queue folder>
  <number>`), instead of two `sed -i` and a `git rm` typed by hand each time. `close` removes the
  file (`git rm -q -f`) and its row, keeps the line endings of the file, and prints the prompts
  of the queue that waited only on this one. The "After" cells of the other rows stay as they
  are: a dependency on a closed prompt counts as met. Both skills allow the script's command in
  `allowed-tools`. To change in your projects: nothing, the queue table is the one `new-project`
  writes. Number to watch in the next review: shell writes to `docs/prompt/README.md`
  (13 in the cycle before: 0).
- `guard.sh` (zw#9): the checks of `git commit -n` and `--no-verify` read the command as git
  does, with a quoted string as one word. Before, the command was cut on every space, so a
  word of the message that looked like an option (`-m "a -Ponte b"`, a PowerShell here-string
  with `-Ponte` in it) blocked the commit, and the way round was `git commit -F <file>`. `-n`,
  `-an`, `-m x -n`, `--no-verify` and the same two written whole in quotes (`"-n"`) still
  block. The subcommand, its arguments and the `-C` paths are read the same way, so a quoted
  global option with a space (`git -c "user.name=A B" config zw.protectedBranches x`) no
  longer hides `config` or `push` from their checks, and git started by a quoted path with a
  space (`"C:/Program Files/Git/cmd/git.exe" commit --no-verify`, or with `&` in PowerShell)
  is recognised as git. To change in your projects: nothing. Number to watch: commits blocked without a real
  `-n` (1 in the cycle before: 0).
- `verify`, step 4 (zw#11): an entry "to try by hand" says the starting state, checked by
  Claude or asked of the user, and what must happen with where that is known (the function,
  the file and line, the page of the documentation), or "to verify" when no source says it. A
  value to check, such as a registry key, is read on its own, not inside an output with other
  tables. `release` and `close` keep pointing at the list; the format stays in `verify`, and
  `close`, step 2, names it ("in the form `verify`, step 4, gives"). To
  change in your projects: nothing. Number to watch in the next review of the project of the
  Issue: messages of the user about a wrong expected result in the tests by hand (3 of 7 in
  one release: 0).
- `close`, step 1 (zw#12): when the code review of `close` leads to a fix, each corrected
  function is reviewed again in full, asking whether the same kind of problem is still in it
  (for a path every form of it, for an input every caller), and then `/code-review medium`
  runs again on the session's diff. Once only; the hand over says what it found, or that no
  fix needed it. `/code-review` cannot be limited to a function: a path target reviews only
  that path's diff and takes no question outside `ultra`. To change in your projects:
  nothing. Number to watch in the next review of the project of the Issue: defects found by
  the release review in code the review of `close` had already seen (1 per cycle: 0).
- `close`, steps 5 and 6 (zw#13): the closing message has three fixed headings in the user's
  language, *Point by point*, *Not verified*, *Retrospective*, each kept with one line when
  its part is empty, and checked before the message ends, also when Claude started `close`
  itself at the end of a prompt; the retrospective is never skipped. When the session closed a
  prompt and its work is committed, a last line says that a request on another subject goes
  to a new session. The 200k threshold of the Issue cannot be applied: the context usage goes
  to the status line script and to `/context`, not to the model, so "closed a prompt" stands
  for a long session. To change in your projects: nothing. Numbers to watch in the next review
  of the project of the Issue: closes without a retrospective (2 of 2 in the last cycle: 0),
  `/zw:close` typed again by the user (1: 0), tokens read in sessions resumed after the close
  (20% of the cycle: under 5%).
- `close`, steps 1 and 2 (zw#14): every finding of the code review of `close` is fixed, shown
  wrong (with the line or the check that shows it), or written, before the commit, in the
  project's open items (the file its docs index names), with the file, the failure scenario and
  why it is not fixed; a nit, a finding the review did not verify, or one about code that was
  there before or repeats the project's habit is written too, never left only in the hand
  over (wrong means the failure scenario cannot happen). If the project has no such file, `close` says so and proposes where.
  The hand over says where, without repeating it. The point by point has one line per finding:
  fixed (with the file), wrong (with what shows it) or written (in which file). Whether a nit
  is always fixed stays the project's choice. Before the review, `close` marks the session's
  new files with `git add -N`: a file git does not track is not in the diff the review reads
  (seen in two test runs of three). To change in your projects:
  nothing, if the docs index names a file of open items. Number to watch in the next review of
  the project of the Issue: messages of the user asking to fix or write down a finding the
  close had only mentioned (about 13 per cycle: under 3).
- `review`, `collect.py` (zw#15): the tag of a version is found also when the project puts the
  name of the app in front (`z-f-v1.0.0-beta.15` for `1.0.0-beta.15`). Before, the tag was not
  found and the script took the cycle "up to now" from the latest tag: 3 sessions collected
  instead of 44, and the two tags had to be given whole. With several tags that end with the
  same version it stops with their list and asks for the full tag. The tag before the version
  is now the one made before it by date, not by name (a name that changes between two versions,
  `z-f-v1.0` then `v1.1`, made the order by name stop with "no tag before"); a backport tag
  made later than a newer release counts as the latest, give `<previous>` in that case. The
  cycle is named by the version without the prefix (`z-f-v1.0` and `release/v1.0` give `1.0`),
  so the same cycle has one data file, with no `/` in its name; a number in the prefix
  (`app-2-v1.0`) is not taken for the version. To
  change in your projects: nothing. Number to watch: cycles collected for the wrong tag name
  (1: 0).

## 0.9.2

`brief` writes the brief of a child session (one that another session starts) with four
things: the changes to `.claude/` of the main folder are written exact in the final report and
the parent applies them, a decision taken is taken off the parent's list of questions, who
commits, and how it ends (`close`, then it archives itself if everything is committed and
nothing is pending). `close` stops the test instances the session started, by PID, and says
what a child commits. `brief` asks for the commit of a prompt it wrote for the queue. A prompt run by Sonnet is
written more complete (code points, exact commands, when to stop, starting state). To change
in your projects: nothing. Numbers of the review expected to move: refused edits to `.claude/`
from child sessions, commits asked twice or made by another session, test instances left
running, searches and questions of a Sonnet session for what its prompt did not say.

- `release` (prompt 033, zw#8): works for the destination the project's "how to release"
  names, not only a GitHub release: a shared folder, a server, a store. The last published
  version is read where the project publishes (the remote's tags, or the version file in the
  destination); the personal-data check covers a public repository or destination; the list
  and the one yes cover what leaves the machine wherever it goes, with no push when there is
  no remote; the annotated tag stays (local without a remote) and the pre-release flag applies
  only where the destination has one; the final read-back lists what the destination holds
  (names, sizes or hashes against the local files, the version file written last). A project
  on GitHub releases as before. To change in your projects: nothing. Number to watch in the
  next review of the project that opened the Issue: steps of the method repeated in its own
  release skill (4 → 0).
- `release` (prompt 034, zw#8, zw#3): a new step before the yes shows what the user has not
  seen: the entries "to try by hand" added or changed since the last tag (read from the
  `git log -p` of the project's list), with who tried each, and the decisions still proposed
  by Claude in the register, skipping those replaced or confirmed, one question each with
  `decide`. Both are asked apart from the yes; publishing with an untried entry is the user's
  choice. The steps after it are numbered 6 to 8. To change in your projects: nothing. Number
  to watch in the next review of the project that opened the Issue: decisions still proposed
  after a release, and entries to try by hand untried at release (counted, not a target).
- `review`, `collect.py` (prompt 032, zw#6): the data file and its JSON now say where the
  context went and what the shell wrote, so the review needs no script of its own. Per
  session and in total: Read results by file (calls, re-reads, whole reads with their size,
  characters), the images in results by tool, the 10 biggest results (tool, command or file,
  characters), and the writes from the shell to tracked files (`sed -i`, `perl -i`, `>`,
  `>>`, `tee`, PowerShell cmdlets; tracked = in `git ls-files` today or touched by a commit of
  the cycle). The comparison with the previous cycle adds tokens read per closed prompt
  (a removed `docs/prompt/NNN-*.md` or `docs/<area>/prompt/NNN-*.md`) beside tokens per commit,
  and the new counts; a measure the previous data file does not have shows `n/a`. Numbers to
  watch in the next review of the project that opened the Issue: review scripts written by
  hand to measure these things (5 → 0).
- `next`, step 2 (D-048): when this session does not match the prompt's Execution field,
  `next` no longer offers to work on it here. From a session at high effort or more it opens
  the right one with `start_session` (model of the field, effort of the field, fresh context,
  brief: run `next` with the number); otherwise, or without `start_session`, it says how to
  open it by hand and stops.
- `next`, step 1 (prompt 029, zw#2): the queues are already listed at the top of the skill, so
  `next` no longer lists the queues with `ls` in any form (`ls docs/*/prompt` exits 2 when
  there is no queue per area); and it skips `git fetch` and the comparison with the remote
  when `git remote` is empty, without saying so. The text was made stricter after five trial
  runs: two said "no remote" in the report and three listed the folders with `ls docs
  docs/prompt`; now it names the forbidden forms and the words not to write.
- `next`, new step 3 (prompt 031, zw#4): before marking a prompt in progress, `next` looks for
  commits since the prompt's last commit that touch the files it names, and for decisions
  added or changed since; if there are any it lists them and asks whether to update the
  prompt first. With nothing found, or a prompt not committed yet, it says nothing. Marking
  and starting are now steps 4 and 5. Number to watch in the next review of the project that
  opened the Issue: user messages pointing out an out-of-date prompt (2 → 0).
- `decide`, step 5 (prompt 030, zw#3): when a new decision confirms or replaces an older
  entry, only the older entry's state line changes ("confirmed by…" / "replaced by…"), so it
  no longer shows as proposed; a proposed entry that a more recent one already replaces or
  confirms is not asked again, and a stale state line is corrected and reported. Number to
  watch in the next review of the project that opened the Issue: decisions already taken asked
  again at release (2 → 0).
- `close`, step 1 (D-050): when the session changed code files, it runs `/code-review medium`
  on the session's diff before proposing the commit, fixes what the review confirms, and the
  hand over says what it found and fixed. `release`, step 2: its review is the last net, for
  what the reviews of `close` did not cover.
- `brief`: new section "A brief for a child session".
- `brief`: after a new prompt for the queue, the file and its row in the table are named for
  the commit.
- `close`, hand over: stop the test instances started by the session; the rule for a child
  session's commit.
- `brief`, new section "A prompt for Sonnet" (D-047): when Execution names Sonnet, the prompt
  gives the code points with their callers, the exact build and test commands, when to stop
  and a "Done when" that can be checked in the session, and the state it starts from; every
  code point it names is read in the session that writes it. The line hint for such a prompt
  is about 60 instead of about 40 (also in `new-project`'s copy of the rules).

## 0.9.1

`close` removes a closed prompt with `git rm -q -f`; the review data split errors by model and
effort, say when the cost is partial and judge compound commands piece by piece; the guard
takes the protected branches of the repository a push runs in, so a private `locale/` nested in
the project can push its `main`. To change in your projects: only where Claude should push a
nested repository, run `git -C <repo> config zw.protectedBranches ""` yourself (`'""'` in
Windows PowerShell 5.1, which drops an empty argument). Numbers of the
review expected to move: the failed `git rm` of a closed prompt ("the following file has local
modifications"), the `allowed` column of shell commands, which grows for compound commands, and
the guard's blocks "pushes to the protected branch main" in a nested repository.
A project can now keep one prompt queue per area, `docs/<area>/prompt/`, beside or instead of
`docs/prompt/`; a project with the single queue works as before.

- Guard: the protected branches of a push come from `zw.protectedBranches` in the git config
  of the repository the push runs in (`git config --local`, includes ignored), if it is set;
  otherwise from `ZW_PROTECTED_BRANCHES`, as before; otherwise `main`. The repository follows
  `git -C` and a `cd` before the push (`cd`, `Set-Location`, `pushd`); a `cd` in a subshell, a
  group, a pipe, after `||` or `&`, or one that may fail before a `;`, cannot be followed, and
  then every directory the command may run in counts, with a hint to use `git -C`. The guard
  stops `git config` that changes the key (or removes the section `zw`) and writes of a git
  config file (`.git/config`, `~/.gitconfig`) that name the key or that hold it, as it does
  for the variable in settings.
- Guard: a redirection after `git push` (`git push origin 2>&1`) was taken as the branch to
  push, so a push of the current protected branch passed. It is now skipped, and so is one
  written against the branch (`git push origin main>log` pushes `main`).
- Guard: a push of the current branch (`git push`, `HEAD`) from a repository the guard cannot
  find (`git -C $R`, `cd $X`, a `cd` to a directory that is not there) is stopped while some
  branch is protected: it may be a protected one. Write the path out, or name the branch.
- Guard: the path of a `cd` in quotes is taken whole (`cd "My Dir" && git push`).
- Guard: a command that names `zw.protectedBranches` and writes to a target it cannot know (a
  variable, a substitution) is stopped, and a relative target after a `cd` is seen from there
  (`cd .git && ... >> config` writes `.git/config`).
- Queues per area: `next`, `close`, `brief`, `new-project` and the guard's notice read
  `docs/prompt/` and every `docs/<area>/prompt/` (one level under `docs/`). `next` shows all
  the queues together, with the area before the number (`z-f/101`), and finds a dependency
  written `NNN` or `area/NNN` in any queue; `close` removes the row from the prompt's own
  queue and looks for the prompts waiting on it in all of them; `brief` asks the area when
  there is more than one queue, takes the next free number across all queues and their git
  history, and uses the model of the queue's README, or the one it points to; `new-project`
  in adopt mode does not propose `docs/prompt/` to a project with area queues. The guard's
  notice comes only when no prompt of any queue is in progress.

- `close` removes the file of a closed prompt with `git rm -q -f <file>`: `next` marked it in
  progress, so at the end of the session the file is always modified and a plain `git rm` fails.
  A project that wants it without a permission prompt allows `git rm -q -f` in its
  `.claude/settings.json`.
- `collect.py` (`/zw:review`): the summary has a table of tool calls, errors, errors per 100 calls
  and hook blocks by model and effort of the turn that made the call (`effort` of the `assistant`
  record), and the sessions table an `effort` column. In the 1.0.0-beta.13 of a project, Sonnet
  at high effort made 1.4 errors per 100 calls, Sonnet at medium 4.05, Opus at medium 0.83, Opus
  at high 1.1.
- `collect.py`: when some sessions have no cost record, the cost is written as partial, with
  the sessions it misses, instead of a sum that looks whole.
- `collect.py`: a compound command (`&&`, `||`, `;`, `|`, newlines) counts as allowed when every
  piece matches a rule or only reads, as Claude Code checks it
  ([permissions](https://code.claude.com/docs/en/permissions)). In the same cycle a test script
  run after other commands went from 8 to 22 allowed of 47. A piece that writes a file (a
  redirection to a file, `sort -o`) does not count as only reading.

## 0.9.0

Two changes for projects without git, `review` becomes visible to Claude, `next` reads a prompt
without an execution line by what it changes, and `new-project` in adopt mode offers to turn a
project skill into an extension of a zw skill. The base guard also stops fewer commands by
mistake, and the start of a session warns about a broken `core.hooksPath` or a stopped SSH agent.
No command changed and nothing has to change in your projects; the guard hook changes how
it reads a command, as described in the first item. A number of the review is expected to move:
the errors of the guard ("changes ZW_PROTECTED_BRANCHES in a settings file") on commands that
only read a settings file.

- The guard (`guard.sh`) no longer stops a command that only reads a settings file or writes
  somewhere else. A command changes a settings file, for the guard, when a write has a settings
  file as its target (a redirection, `tee`, `sed -i`, the destination of `cp` or `Copy-Item`, the
  files `mv`, `rm` or `git checkout` touch, `Set-Content` and the like), or when it runs code
  written in line (`python -c`, a heredoc to an interpreter, `node -e`) that names
  `ZW_PROTECTED_BRANCHES`, or names a settings file as a path and writes. Code in line cannot be
  told from a real write by where it writes, so that case still stops, and the message now says to
  read the file with Read or to put the script in a file. A command is split into simple commands
  with respect for quotes: nothing inside `'...'`, and inside `"..."` only `$( )` and backticks; a
  heredoc body is read line by line as before; if the quotes do not balance the whole command is
  split as before, so a push to a protected branch is never missed for that reason. The other
  rules (push, `--no-verify`, recursive `rm`) are unchanged. 66 new cases in the guard's tests (176
  in all).

- The session-start hook warns when the push would not be protected or would hang. After the
  three usual lines it adds a line when `core.hooksPath` points to a folder that does not exist
  or has no `pre-push` (git then runs no hook, so the check of personal data does not run), and
  when the repository's push remote is SSH (`ssh://` or `user@host:`) and the SSH agent is not
  running, has no keys or does not answer within 3 seconds (it runs `ssh-add -l`, taken from
  next to `core.sshCommand` or from the `PATH`). With every thing in order, or with an https
  remote and no `core.hooksPath`, the output is the same three lines. What it cannot tell: that
  `bash` is missing, since the hook is a `bash` script (without Git Bash the hook fails, and
  Claude Code does not stop for it).

- `new-project` in adopt mode, after the map, looks for a project skill that does the job of a zw
  skill that other zw skills name (at this version `close`, `decide`, `verify`, `review`) and
  offers to give it that name and rewrite it as an extension: "load `zw:<name>` and follow its
  steps, in its order; here is how they are done in this project, and all the steps of
  `zw:<name>` stay", then the project's way under each step. An extension may add steps, never
  remove or reorder one. It asks one skill at a time, says that the extension works only where the
  plugin is loaded, proposes nothing for a skill that no zw skill names, and never offers to remove
  from an extension the project's how (step 6, what the project repeats of the base). The adopt
  steps after the new one move down by one: the review is now step 10.

- `next` no longer reads a missing `Execution` field as "any session". A field written `—` still
  means any session; a field that is missing (a project whose prompt model has no such field, or
  an older prompt) is decided by the prompt's steps: if they change code files, the prompt is
  `Sonnet, high effort`, and `next` says so, names the file that decided it and checks the session
  as it does for a written field; if they change only documents or skills, any session; if it
  cannot tell, it asks once.

- `new-project` in adopt mode starts with git. In a folder that is not a repository, the first
  question is git: local only, with a remote, or none, with what each costs (history, the
  `/zw:review` run, the copy outside the computer, a closed prompt that cannot be recovered), and
  what a `git init` above the folder the sessions start from does to Claude Code's memory folder.
  Nothing is initialised without the user's yes.
- `review` no longer has `disable-model-invocation`, and its description is shorter (361
  characters, from 530) and says when to use it. Asked in words "what can we learn from the
  sessions of this project?", Claude now sees the skill and offers it, instead of writing scripts
  to read the transcripts. It says what the review does and starts only on the user's yes. Cost:
  its description is in every session. In a folder that is not a git repository `collect.py`
  still stops; the skill now says so and points to `new-project`.

## 0.8.0

A new skill, `release`. No hook and no command changed, nothing to change in your projects. A new
function, so no number of the review is expected to move.

- `/zw:release [version]` publishes a version of a project released on GitHub. It runs the
  project's own "how to release" (its release skill or its `CLAUDE.md`) and holds no command of
  any project. Around it: the checks with `verify`, a correctness review (`/code-review`) if code
  changed since the last one, the SemVer version (the move to beta, rc or stable is the user's),
  personal data in public repositories, the list of what goes out with the exact names of the
  attachments and one yes for the whole (a project may ask for more), an annotated tag, a
  pre-release when the version has a suffix, and a read-back of what was published. Then
  `/zw:review <version>` in a new session.
- It starts only when the user types it (`disable-model-invocation`): what it publishes cannot be
  taken back, and its description costs no session any token.

## 0.7.0

A rule for code: code files change only from a prompt of the queue, written by one session and
run by another one with the model and effort the prompt names. Nothing to change in your
projects; a project without `docs/prompt/` gets no notice.

- The base guard gives Claude a notice, once per session and without blocking, when a code file
  of the project is about to change by Edit or Write and no prompt of `docs/prompt/` is in
  progress: stop and offer to write the prompt, unless the user asked for that change now.
  Code means code files (`.py`, `.sh`, `.ts`, `.cpp`, `.gd` and the like), not skills or
  documents. A change made by a command or a script (`sed -i`, Python) gets no notice.
- `brief` writes `Execution: model, effort` in the prompt's header line: `Sonnet, high effort`
  for a prompt that changes code files, `—` for the others. A prompt for code is written by
  Opus at medium effort or more, and `brief` says so if the session is less.
- `next` reads that field before marking a prompt in progress. If the session's model or effort
  does not match, it says so, says how to start the right session, and goes on only if the user
  says so.
- `review` (`collect.py`) no longer counts twice the records that a side chat or a fork copies
  from another session; a session that is only such a copy is left out and named. The report
  says how much of the totals comes from sessions resumed from the cycle before, and counts
  Claude Code's built-in safety check among the permission errors.

## 0.6.0

A new skill, `verify`, and a change to `new-project`. No hook and no command changed, nothing
to change in your projects.

- `/zw:verify [what]` verifies the work in any project. It reads the project's own "how to
  verify" (and asks once where to write it, if there is none), runs the checks and looks at the
  result itself and not only at the exit code, keeps the user's data safe during a test that
  writes them (a copy, or a checksum and put back), and ends with a report in three groups:
  passed, failed, not verified. It holds no command of any project: a project's own skill for
  its checks is its "how to verify", and `verify` uses it.
- What Claude cannot verify goes on a list "to try by hand" in the project's open items: what to
  try, what is already verified and by whom, and since when. `new-project` creates the section in
  a new project and proposes it in `adopt` when the project keeps none; `close` already sent
  there what only the user can check.

## 0.5.2

Text of three skills and the README only: no hook, no command, nothing to change in your
projects.

- `close` writes the work left uncommitted as an open item, in step 3 ("Documents"). 0.5.1
  asked for a row in the prompt queue, but the queue holds only prompts that have a file, and
  `next` removes a row without one.
- `close`, `fix` and `next` say the rule and why, like the other skills. The account of one
  project's session that ended each of the three additions of 0.5.1 is gone, and so is a line in
  `fix` that said the `review` skill lists the cases (it does not).
- The README says the skill names are English (it said Italian since 0.5.0) and lists what
  `next`, `close` and `fix` do now.

## 0.5.1

Text of three skills only: no hook, no command, nothing to change in your projects.

- `fix` lists the cases before the code. When a fix touches state that several paths reach, the
  skill now asks for every caller and every state written down first (a new step 3), and the
  check at the end covers that list, not only the case that failed.
- `next` brings the remote up to date first (`git fetch -q`, then the status) and says so if the
  branch is behind, before it shows the queue. The session-start check compares with the last
  fetched copy of the remote, so it can say "in sync" when it is not.
- `close` writes down work left uncommitted. A session that ends with changes not committed adds
  an "on hold" row to the queue table (or to the open items), and the commit that takes those
  changes removes it, so the next session reads the state there instead of rebuilding it from git.

## 0.5.0

- The skills have English names. The old names no longer work: Claude Code has no alias for a
  renamed skill.

  | Before | Now |
  | --- | --- |
  | `/zw:bilancio` | `/zw:review` |
  | `/zw:brief-sessione` | `/zw:brief` |
  | `/zw:chiudi-sessione` | `/zw:close` |
  | `/zw:correzione` | `/zw:fix` |
  | `/zw:decisione` | `/zw:decide` |
  | `/zw:nuovo-progetto [adotta]` | `/zw:new-project [adopt]` |
  | `/zw:prossimo` | `/zw:next` |

- `review` reads its settings from `.claude/review.json` (was `.claude/bilancio.json`) and
  writes to `locale/reviews/` (was `locale/bilanci/`). Rename the file and move the folder in
  your projects: the previous report is read from there.
- The context band's hand-over button now writes `/zw:brief ...`.

## 0.4.1

- The repository holds only the plugin: the tests of the context band and of the guard, and
  the `git-hooks/pre-push` check for public repositories, are no longer part of it. Skills,
  hooks and the context band are the same as in 0.4.0.

## 0.4.0

- `nuovo-progetto`: sets up a project for the base (documents index, seven document types,
  prompt queue with the model copied in the project's language, `locale/` ignored by git,
  `.claude/bilancio.json`). Mode `adotta` for an existing project: maps its documents, proposes
  only what is missing, rewrites nothing, and lists what its CLAUDE.md and skills repeat of the
  base, removed only with the user's yes.

## 0.3.0

- Context band (the plugin's first mod, `hooks/register.tsx`): the session's context above the
  prompt after every turn, a warning past `context_warn_k` (200 thousand tokens), and past
  `context_handoff_k` (300) a "Prepare hand-over" button that puts the `/zw:brief-sessione`
  request in the prompt box. No model calls. Tests: `claude plugin test .`.

## 0.2.0

- Session skills: `prossimo` (pick and start the next prompt of the queue), `chiudi-sessione`
  (checks, point-by-point comparison, documents, prompt closed, retrospective),
  `brief-sessione` (a new prompt or a hand-over to a new session), `decisione` (asking the
  user to decide, and recording it), `correzione` (a fix that starts from a failing check).
- `bilancio`: review of a work cycle (between two tags or from a date). `collect.py` reads the
  project's transcripts and git and writes the data to `locale/bilanci/` (refused when git does
  not ignore it), with a comparison against the previous cycle; the skill checks the previous
  proposals, writes numbered proposals and applies only the chosen ones. Project error
  categories in `.claude/bilancio.json`.

## 0.1.0

- Session start hook: branch, last commit and pending files, in three lines.
- Base guard: `--no-verify`, force pushes (`--force-with-lease` only on protected branches), pushes to protected branches (`ZW_PROTECTED_BRANCHES`,
  default `main`), recursive deletes on a variable, changes to `ZW_PROTECTED_BRANCHES` in settings.
- `git-hooks/pre-push`: personal data check for public repositories.

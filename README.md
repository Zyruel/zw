# zw

`zw` (zyruel-workflow) is a Claude Code plugin with a personal way of working: the pieces that
should be the same in every project. It is young: today it has the base hooks, the session skills,
the review of a work cycle and the context band.

## Install

```shell
claude plugin marketplace add Zyruel/marketplace
claude plugin install zw@zyruel
```

The hooks are bash scripts: on Windows they need Git Bash (which Claude Code uses for its Bash
tool), on Linux and macOS bash and GNU sed.

## What it does

### Session start

At the start of every session Claude gets three lines about the repository it works in:

```text
Branch: main, 1 ahead and 0 behind origin/main
Last commit: 6c2cd33 Fix the session summary (2 hours ago)
Pending: 2 files (M README.md, ?? notes.txt)
```

### Base guard

Before every Bash or PowerShell command, and every edit, the guard stops what should never
happen in any project:

- skipping git hooks (`--no-verify`, `git commit -n`);
- force pushes (`--force`, `-f`, `+branch`); `--force-with-lease` is stopped only on protected
  branches;
- pushes to a protected branch, also a bare `git push` while on it;
- recursive deletes on a path built from a variable (`rm -rf "$DIR"`, `Remove-Item -Recurse $p`);
- changes to `ZW_PROTECTED_BRANCHES` in a settings file, or to `zw.protectedBranches` in a git
  config file.

Claude gets the reason and can rephrase or ask you. The guard sees only the text of the
command Claude runs: a push made by a script passes. Real branch protection belongs in a git
`pre-push` hook or on the server.

**Protected branches** come from the `ZW_PROTECTED_BRANCHES` environment variable, a list
separated by spaces or commas. Unset, it is `main`. Set it in your project's
`.claude/settings.json`:

```json
{ "env": { "ZW_PROTECTED_BRANCHES": "main nightly" } }
```

An empty string protects no branch, for a repository where pushing `main` is the normal flow.
Write this line yourself: the guard does not let Claude add, change or remove it.

The variable holds for every repository the session pushes from. A repository can have its own
list in its git config, which comes first: for a private repository nested in the project (such
as `locale/`) that Claude should push to,

```sh
git -C locale config zw.protectedBranches ""
```

In Windows PowerShell 5.1 write `'""'` instead of `""`: it drops an empty argument, and the line
becomes a read that prints nothing. Check with `git -C locale config --get zw.protectedBranches`
(exit code 0 when set, even if empty).

Same format; it stays on this computer (git config is not cloned), and the guard does not let
Claude write it either. The guard follows `git -C` and a `cd` before the push; when a `cd` sits in
a subshell, a pipe or after `||` and it cannot tell where the push runs, every directory counts.

**Code from a prompt:** when a code file of the project (`.py`, `.sh`, `.ts`, `.cpp`, `.gd`
and the like; not Markdown) is about to change by Edit or Write and no prompt of the queues
(`docs/prompt/`, `docs/<area>/prompt/`, under any folder) is in progress, the guard gives Claude a notice, once per
session, without blocking: code changes only from a prompt, run by another session, unless you
asked for that change now. A project without a queue gets no notice, and neither does a change
made by a command.

**Cycle check:** when a commit takes a prompt out of its queue and code changed since the prompt
started, zw looks for: every verification command passed after the last change to the code; a
review (`Code-Review: <level>` in the message after a `/code-review`, or `Code-Review: agent`
after an agent ran; if the closing message has no such line and no code is left to commit, it is
read from the last commit of code since the prompt started); a `Lesson:` line. What is missing is
told to Claude as a warning; nothing is blocked. `Skip-checks: <reason>` in the message skips it.
The verification commands are those of `.claude/review.json`, each run in the foreground, alone or
chained with `&&`:

```json
{ "verify": ["npm test", "npm run lint"] }
```

A command run in the background does not count: its exit code never reaches a hook. The check
sees that a step was done, not that it was done well. What it sees is recorded in the plugin's
data folder, outside git. A project without a prompt queue is not checked. It needs Python.

**Project rules:** a project adds its own checks with its own `PreToolUse` hook in
`.claude/settings.json`. Claude Code runs every matching hook, and a block from any of them wins.

### Session skills

They give the order of the steps that come back in every session; each project's own
documents say what changes (how to verify, what not to touch, the language of its docs). The
skill names and their text are English.

| Skill | What it does |
| --- | --- |
| `/zw:next [n]` | Brings the remote up to date and says if the branch is behind. Shows the prompt queues (`docs/prompt/` and `docs/<area>/prompt/`, under any folder) together: what can start, what is in progress, what waits and on what. Checks that the session's model and effort match the prompt's `Execution` field, marks it in progress and starts it. |
| `/zw:close` | Runs the checks, compares point by point the request with what is done and not verified, updates the documents, writes down the changes left uncommitted, closes the prompt (removes its file and its row), two-line retrospective. |
| `/zw:brief` | Writes a new prompt for the queue, with the model and effort that run it (`Sonnet, medium effort` for code), or hands the current task over to a new session. |
| `/zw:decide` | Asks the user one choice per question, at most four, asks the reason, writes the decision and keeps the options not chosen. |
| `/zw:fix` | A fix: first a check that fails, then the list of the cases the change touches, then the fix, the same fact in one place, all the checks run again. |
| `/zw:verify [what]` | Verifies the work: reads the project's own "how to verify", runs its checks and looks at the result itself (screen, frames, log), keeps the user's data safe during the test, puts what only the user can check on the project's "to try by hand" list, and reports passed, failed and not verified. |
| `/zw:release [version]` | Publishes a version of a project, on GitHub or elsewhere (a shared folder, a server, a store), only when you type it: runs the project's own "how to release" with the checks, a correctness review if code changed since the last one, the SemVer version (the move to beta, rc or stable is yours), personal data in a public repository or destination, the entries to try by hand since the last tag and the decisions still proposed (each asked apart), the list of what goes out and one yes for it, an annotated tag, a pre-release where the destination has one, and a read-back of what the destination holds. |
| `/zw:new-project [adopt]` | Sets up a project: the documents index, the seven document types, the prompt queue, `locale/` ignored by git, the review config. With `adopt`, for a project that exists: maps its documents onto the types, proposes only what is missing, rewrites nothing, and lists what its CLAUDE.md and skills repeat of the base, to remove with your yes. |

**The prompt queue** is a folder `docs/prompt/` with one file per prompt (a task for one
session) and a `README.md` with the queue table and the prompt model. Each prompt starts
with a header line: state (draft, ready, in progress), the prompts it comes after, the
prompts it can run in parallel with. A closed prompt leaves the folder and stays in git.
A larger project can keep one queue per area, `docs/<area>/prompt/` (one level under `docs/`,
the area is the folder's name), beside `docs/prompt/` or instead of it. A queue may also sit
under any folder of the repository (`app/docs/prompt/`; ignored folders are not read). Prompt
numbers are unique across the queues, so `NNN` alone finds a prompt; `/zw:next` shows it with
the folders that hold the queue in front, `docs` and `prompt` left out (`z-f/101`, `app/023`),
and a dependency in another queue can be written that way.

### Review of a work cycle

`/zw:review [version [previous]]` or `/zw:review --since YYYY-MM-DD`, at the end of a
cycle, in a new session. A script reads the Claude Code transcripts of the project and its git
history, read only, and measures sessions, errors by category, repeated commands and
sequences, inline Python, context (mean, first turn, peak, share over 400k tokens), skills,
files edited and commits, with a comparison against the previous cycle. Claude then checks
whether the proposals of the previous review moved the numbers they named, judges process,
decisions, skills, scripts, permissions and hooks, and writes numbered proposals. Only the ones
you choose are applied.

The data and the report hold your messages and paths of your machine: they go to
`locale/reviews/`, and the script refuses to write there until git ignores that folder. Words
in `.git/info/private-words.txt` are masked, and your home folder becomes `~`.

A project adds its own error categories, a build command to count and the paths of its
process files in `.claude/review.json`:

```json
{
  "categories": [["Blocked by .claude/hooks/rules.sh: ([^.]*)", "project hook: {0}"]],
  "build": {"command": "build\\.bat", "warning": "warning C\\d{4}"},
  "process_files": "^(\\.claude/|CLAUDE\\.md|docs/)"
}
```

To look into one session without reading its transcript: `collect.py --dialog <session id>`.

### Context band

Above the prompt box a row shows how much of the context window the session uses, read after
every turn (`Context 143k of 1M`). Long sessions cost more on every call, so the row turns to a
warning past 200 thousand tokens, and past 300 thousand it offers **Prepare hand-over**: the
button puts `/zw:brief hand-over of the current task to a new session` in the prompt
box, ahead of anything you had typed, and you send it. The band makes no model calls.

The two thresholds are plugin options, in thousands of tokens: `context_warn_k` and
`context_handoff_k`, set in `/config` or under `pluginConfigs` in your `settings.json`. For
the plugin loaded from a folder (`--plugin-dir`, `CLAUDE_CODE_PLUGIN_DIRS`) the key is `zw`:

```json
{ "pluginConfigs": { "zw": { "options": { "context_warn_k": 150, "context_handoff_k": 250 } } } }
```

The band is a mod (a hooks module, `hooks/register.tsx`): it needs a Claude Code that loads
mods, and an organization can turn them off (`allowManagedModsOnly`).

## License

MIT

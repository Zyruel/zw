# zw

`zw` (zyruel-workflow) is a Claude Code plugin with a personal way of working: the pieces that
should be the same in every project. It is young: today it has the base hooks, the session skills
and the context band.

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
- changes to `ZW_PROTECTED_BRANCHES` in a settings file.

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

**Project rules:** a project adds its own checks with its own `PreToolUse` hook in
`.claude/settings.json`. Claude Code runs every matching hook, and a block from any of them wins.

Self-test: `bash hooks/guard.sh --test`.

### Session skills

They give the order of the steps that come back in every session; each project's own
documents say what changes (how to verify, what not to touch, the language of its docs). The
skill names are Italian, the text is English.

| Skill | What it does |
| --- | --- |
| `/zw:prossimo [n]` | Shows the prompt queue (`docs/prompt/`): what can start, what is in progress, what waits and on what. Marks the chosen prompt in progress and starts it. |
| `/zw:chiudi-sessione` | Runs the checks, compares point by point the request with what is done and not verified, updates the documents, closes the prompt (removes its file and its row), two-line retrospective. |
| `/zw:brief-sessione` | Writes a new prompt for the queue, or hands the current task over to a new session. |
| `/zw:decisione` | Asks the user one choice per question, at most four, asks the reason, writes the decision and keeps the options not chosen. |
| `/zw:correzione` | A fix: first a check that fails, then the fix, the same fact in one place, all the checks run again. |
| `/zw:nuovo-progetto [adotta]` | Sets up a project: the documents index, the seven document types, the prompt queue, `locale/` ignored by git, the review config. With `adotta`, for a project that exists: maps its documents onto the types, proposes only what is missing, rewrites nothing, and lists what its CLAUDE.md and skills repeat of the base, to remove with your yes. |

**The prompt queue** is a folder `docs/prompt/` with one file per prompt (a task for one
session) and a `README.md` with the queue table and the prompt model. Each prompt starts
with a header line: state (draft, ready, in progress), the prompts it comes after, the
prompts it can run in parallel with. A closed prompt leaves the folder and stays in git.

### Review of a work cycle

`/zw:bilancio [version [previous]]` or `/zw:bilancio --since YYYY-MM-DD`, at the end of a
cycle, in a new session. A script reads the Claude Code transcripts of the project and its git
history, read only, and measures sessions, errors by category, repeated commands and
sequences, inline Python, context (mean, first turn, peak, share over 400k tokens), skills,
files edited and commits, with a comparison against the previous cycle. Claude then checks
whether the proposals of the previous review moved the numbers they named, judges process,
decisions, skills, scripts, permissions and hooks, and writes numbered proposals. Only the ones
you choose are applied.

The data and the report hold your messages and paths of your machine: they go to
`locale/bilanci/`, and the script refuses to write there until git ignores that folder. Words
in `.git/info/private-words.txt` are masked, and your home folder becomes `~`.

A project adds its own error categories, a build command to count and the paths of its
process files in `.claude/bilancio.json`:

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
button puts `/zw:brief-sessione hand-over of the current task to a new session` in the prompt
box, ahead of anything you had typed, and you send it. The band makes no model calls.

The two thresholds are plugin options, in thousands of tokens: `context_warn_k` and
`context_handoff_k`, set in `/config` or under `pluginConfigs` in your `settings.json`. For
the plugin loaded from a folder (`--plugin-dir`, `CLAUDE_CODE_PLUGIN_DIRS`) the key is `zw`:

```json
{ "pluginConfigs": { "zw": { "options": { "context_warn_k": 150, "context_handoff_k": 250 } } } }
```

The band is a mod (a hooks module, `hooks/register.tsx`): it needs a Claude Code that loads
mods, and an organization can turn them off (`allowManagedModsOnly`). Tests:
`claude plugin test .`.

### Personal data check for public repositories

`git-hooks/pre-push` checks the commits that are about to leave: GitHub noreply emails only, no
paths into a user folder (`C:\Users\<name>`, `/home/<name>`), none of your private words, no
executables or keys. Private words go one per line in `.git/info/private-words.txt`, which is
never pushed. Enable it once per clone:

```shell
git config core.hooksPath <path to zw>/git-hooks
```

Self-test: `sh git-hooks/pre-push --test`.

## Develop

Load the plugin from a local clone instead of the installed copy: `claude --plugin-dir <path>`,
or the absolute path in `CLAUDE_CODE_PLUGIN_DIRS`. Check it with
`claude plugin validate <path>`. A skill added to the clone during a session is not seen by
that session: to try it at once, run `claude -p "/zw:<skill>"` in a copy of a project.

## License

MIT

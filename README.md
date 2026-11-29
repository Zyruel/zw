# zw

`zw` (zyruel-workflow) is a Claude Code plugin with a personal way of working: the pieces that
should be the same in every project. It is young: today it has the base hooks; skills come next.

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
`claude plugin validate <path>`.

## License

MIT

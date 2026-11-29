# Changelog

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

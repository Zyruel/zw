# Changelog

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

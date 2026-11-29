# Changelog

## 0.2.0

- Session skills: `prossimo` (pick and start the next prompt of the queue), `chiudi-sessione`
  (checks, point-by-point comparison, documents, prompt closed, retrospective),
  `brief-sessione` (a new prompt or a hand-over to a new session), `decisione` (asking the
  user to decide, and recording it), `correzione` (a fix that starts from a failing check).

## 0.1.0

- Session start hook: branch, last commit and pending files, in three lines.
- Base guard: `--no-verify`, force pushes (`--force-with-lease` only on protected branches), pushes to protected branches (`ZW_PROTECTED_BRANCHES`,
  default `main`), recursive deletes on a variable, changes to `ZW_PROTECTED_BRANCHES` in settings.
- `git-hooks/pre-push`: personal data check for public repositories.

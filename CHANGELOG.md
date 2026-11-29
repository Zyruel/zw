# Changelog

## 0.1.0

- Session start hook: branch, last commit and pending files, in three lines.
- Base guard: `--no-verify`, force pushes (`--force-with-lease` only on protected branches), pushes to protected branches (`ZW_PROTECTED_BRANCHES`,
  default `main`), recursive deletes on a variable, changes to `ZW_PROTECTED_BRANCHES` in settings.
- `git-hooks/pre-push`: personal data check for public repositories.

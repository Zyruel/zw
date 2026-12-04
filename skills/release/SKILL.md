---
name: release
description: Publish a version of a project released on GitHub - run the project's own "how to release", with the common method around it - checks, a correctness review if code changed since the last one, the SemVer version, personal data in public repositories, the list of what goes out and one yes for it, an annotated tag, a pre-release for a suffixed version, and a final check of what went out. Starts only when the user types it.
argument-hint: "[version]"
disable-model-invocation: true
---

# Releasing a version

The project's own documents say how it releases (build, signing, export, branch, the `gh`
commands). This skill is the method, the same in every project: it holds no command of any
project. It starts only from the user, because what it publishes cannot be taken back.
Every step has its check: if one fails, stop and say so, never work around it.

## 1. How the project releases

- Read the project's "how to release": its release skill, or its `CLAUDE.md` and docs index.
  That is the list of commands; this skill puts the steps below around it.
- If the project says nothing, ask the user once (skill `decide`): how is it built, where does
  it go, what is attached? Propose where to write the answer and write it only with their yes.

## 2. Checks and review

- Run the project's checks with the skill `verify`, on what goes out.
- If code commits came after the last correctness review, run `/code-review` (default level,
  no `--fix`) on them; if the user already ran one after the last code commit, skip it and say so.
- Show the checks and the review findings together, numbered, so the user picks in one go what
  to fix. A small fix is made here; a new mechanism becomes a prompt to do before releasing,
  and the release starts again in a new session.

## 3. The version

- Semantic Versioning (semver.org). With the argument, check it; without, propose the next one:
  inside a pre-release cycle the next number of the suffix (`-beta.3` to `-beta.4`).
- The move to beta, rc or stable is the user's to decide, never proposed as the default.
- Check: higher than the last published version, and its tag does not exist yet on the remote.

## 4. Personal data

In a public repository nothing personal goes out: names, machine paths, messages, keys.
The pre-push hook of the project checks the files; read yourself the commit messages, the
release note and the names of the attachments, which it may not see. Never `--no-verify`.

## 5. One yes for what goes out

Show the list before anything leaves the machine: the version, the commits or the number of
files, each attachment with its exact name (an updater may look for that name), and the note
as it will be published. Then ask **one yes** for the whole: push, tag and release. A project
that wants a yes per step says so in its "how to release", and that wins. A yes covers this
list only: if something changes after it, show it again.

## 6. Tag and release

- An annotated tag `v<version>` on the commit that goes out (not a lightweight one: it keeps
  who and when).
- The release is a pre-release when the version has a suffix (`-alpha`, `-beta`, `-rc`), a
  normal release otherwise; never a draft unless the project asks for one.

## 7. What went out

- Read back what is published, not the exit code: the tag is annotated and on the remote; the
  release has the right name, pre-release flag and attachments, with the exact names and the
  sizes (or checksums) of the local files.
- Report in three groups, as `verify` does: passed, failed, not verified.
- Tell the user to run `/zw:review <version>` in a new session, to review the cycle that ends here.

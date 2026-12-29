---
name: release
description: Publish a version of a project, on GitHub or elsewhere (a shared folder, a server, a store) - run the project's own "how to release", with the common method around it - checks, a correctness review if code changed since the last one, the SemVer version, personal data in a public repository or destination, what the user has not seen yet (entries to try by hand since the last tag, decisions still proposed), the list of what goes out and one yes for it, an annotated tag, a pre-release where the destination has one, and a final check of what the destination holds. Starts only when the user types it.
argument-hint: "[version]"
disable-model-invocation: true
---

# Releasing a version

The project's own documents say how it releases (build, signing, export, branch, the `gh`
commands, or the copy to a folder, a server or a store). This skill is the method, the same in every project: it holds no command of any
project. It starts only from the user, because what it publishes cannot be taken back.
Every step has its check: if one fails, stop and say so, never work around it.

## 1. How the project releases

- Read the project's "how to release": its release skill, or its `CLAUDE.md` and docs index.
  That is the list of commands; this skill puts the steps below around it.
- Note the destination the project names: a GitHub release, a folder, a server, a store. Steps
  3 to 8 read it from there; a part that belongs only to GitHub or to a remote applies only
  when the destination has it.
- If the project says nothing, ask the user once (skill `decide`): how is it built, where does
  it go, what is attached? Propose where to write the answer and write it only with their yes.

## 2. Checks and review

- Run the project's checks with the skill `verify`, on what goes out.
- Code not reviewed yet: in `git log <last tag>..HEAD`, the commits that change code files and
  whose message has no `Code-Review:` line, a level or `agent` (`close`, step 1, writes it). Read it from git, not
  from the transcripts of past sessions, which another computer or a cloud session does not
  have. If there are such commits, run `/code-review` (default level, no `--fix`) on them; if
  the user says they reviewed them after the last one, skip it and say so.
  This review is the last net: it looks at what the reviews of `close` did not cover.
- Show the checks and the review findings together, numbered, so the user picks in one go what
  to fix. A small fix is made here; a new mechanism becomes a prompt to do before releasing,
  and the release starts again in a new session.

## 3. The version

- Semantic Versioning (semver.org). With the argument, check it; without, propose the next one:
  inside a pre-release cycle the next number of the suffix (`-beta.3` to `-beta.4`).
- The move to beta, rc or stable is the user's to decide, never proposed as the default.
- Check: higher than the last published version, read where the project publishes (the tags
  of the remote, or the version file in the destination), and its tag does not exist yet
  (on the remote, or locally when there is no remote).

## 4. Personal data

In a public repository, or a destination anyone can read, nothing personal goes out: names,
machine paths, messages, keys. The pre-push hook of the project checks the files; read yourself
the commit messages, the release note and the names of the attachments, which it may not see.
Never `--no-verify`. A private destination (a shared folder of the user's own machines) skips
the check; say that it did.

## 5. What the user has not seen yet

Before the list and the yes, show two things the user may not have seen. Each is asked on its
own, never inside the question of the yes: "publish anyway" does not answer both.

- **Entries to try by hand.** In the file where the project keeps its list "to try by hand"
  (`verify`, step 4), read `git log -p <last tag>..HEAD` and take the entries added or changed
  since the last published version. For each: what to try, and who tried it (Claude, and how;
  the user, and when). Say plainly the ones nobody tried. Then ask: try them first, or publish
  with them open? Publishing is the user's choice; the entries stay on the list either way.
  If the project has no such list, say so in one line.
- **Decisions still proposed.** In the project's register of decisions, take the entries whose
  state is still proposed by Claude (the project's word), skipping those a later entry names as
  replaced or confirmed (`decide`, step 5). One question for each, with `decide`; a decision
  changes state only with an explicit yes, and without an answer it stays proposed and goes
  out as such. Do not write a state change yourself.

## 6. One yes for what goes out

Show the list before anything leaves the machine, wherever it goes: the version, the commits
or the number of files, each attachment or file with its exact name (an updater may look for
that name) and the place it is written to, and the note as it will be published. Then ask
**one yes** for the whole: copy or upload, and where there is a remote, push, tag and release.
Without a remote there is no push. A project
that wants a yes per step says so in its "how to release", and that wins. A yes covers this
list only: if something changes after it, show it again.

## 7. Tag and release

- An annotated tag `v<version>` on the commit that goes out (not a lightweight one: it keeps
  who and when); local only when there is no remote.
- Where the destination has releases, it is a pre-release when the version has a suffix
  (`-alpha`, `-beta`, `-rc`), a normal release otherwise; never a draft unless the project asks
  for one. A destination without that flag (a folder, a server) has nothing to set: the suffix
  stays in the version.

## 8. What went out

- Read back what is published, not the exit code: the tag is annotated (and on the remote, if
  there is one); on GitHub the release has the right name, pre-release flag and attachments;
  in a folder, a server or a store, list what the destination holds and compare each file's
  name with the exact one and its size or hash with the local file's, and the version file, if
  it is written last, with the version. In both, the exact names and the sizes (or checksums)
  of the local files.
- Report in three groups, as `verify` does: passed, failed, not verified.
- Tell the user to run `/zw:review <version>` in a new session, to review the cycle that ends here.
  Write the command; do not propose or start that session yourself: a session started from here
  reports back, and the whole context of the release is read again.

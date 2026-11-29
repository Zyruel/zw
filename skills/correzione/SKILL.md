---
name: correzione
description: Fix an error in code, data or documents - first a check that fails, then the fix, respecting what is decided, with the same formula or fact kept in one place, and all the checks of the area run again. Use for a bug, a number that does not add up, a wrong text or fact, or a mismatch between documents and code.
---

# A fix

The project's documents say where its tests live and how to run them; this skill is the
order.

## 1. Reproduce

Before touching the code, write the check that fails: a test, a test case, a command whose
output is wrong. Run it and see it fail. If no check is possible, say why and how the fix
will be verified instead.

## 2. Find the rule

Search the documents for what governs the broken thing (a rule, a decision, a spec) and read
its state and reasons.

- The code is wrong against the rule: fix the code.
- The rule itself is wrong, or conflicts with another:
  - decided: do not change it; tell the user why it looks wrong and ask;
  - proposed: propose the correction;
  - either way, say it.
- A fact is wrong: check it against a source, fix it where the project keeps its facts, and
  tell the user. If a decided rule rests on it, tell the user and leave the rule alone.

## 3. Fix it once

- If the same number, formula or text lives in several places, part of the fix is bringing
  it to one place, or adding a check that compares them.
- A change across many files uses the project's tool for it, if it has one, not a script
  written on the fly.
- Code that was moved is compared line by line with the previous commit, strings included.

## 4. Check

Run all the checks of the area, not only the new one. The failing check now passes.

## 5. Record

At the close of the session (skill `chiudi-sessione`), say what was wrong, since when (the
commit, if found), what fixed it and which check now finds it.

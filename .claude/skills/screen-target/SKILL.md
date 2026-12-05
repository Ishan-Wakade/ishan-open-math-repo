---
name: screen-target
description: Screen a candidate open problem and, if eligible, set it up as a sealed target (prior-art search, significance case, Lean statement, sanity lemmas, independent statement audit, seal). Use when asked to add, adopt, or find a new problem to work on.
---

A target is adopted only after all of the following. Stop at the first one that fails and report why.

1. **Exact statement and source.** Quote the statement from the primary source with its statement
   number. If given only a topic, propose three candidate statements and compare them first. Good
   places to find well-posed open statements: erdosproblems.com, Google DeepMind's
   formal-conjectures repository (already formalized, Apache-2.0), recent survey papers' problem
   sections, the Open Problem Garden.
2. **Prior art.** Run the `prior-art-scout` agent on the exact statement. RESOLVED means stop.
   CLAIMED means read the claim and record it.
3. **Significance and tractability.** Write, in `problem.json`, why a resolution would matter and at
   least one plausible line of attack. Prefer statements that need only definitions already in
   Mathlib, that have a rich supply of checkable small cases, and where a counterexample would be a
   finite object. Reject targets chosen only because they look easy or obscure.
4. **Scaffold.** `python3 -m omh new <slug> --lean-name <CamelCase> --title "..." --source "..."`.
5. **Formal statement.** Write `Statement.lean` as a single `def Statement : Prop`. Import only
   Mathlib. Use Mathlib's own definitions wherever they exist. Write `Sanity.lean`: known small
   cases, a known-false neighbor refuted, and lemmas that pin down each coercion and junk value.
6. **Independent audit.** Run the `statement-auditor` agent in a fresh context. It writes
   `problems/<slug>/statement-audit.md`. You must not write the verdict yourself for a statement you
   wrote. Resolve every finding by changing the statement and auditing again.
7. **Seal.** `python3 -m omh seal <slug> --auditor "<who audited>"`. Sealing compiles the statement and
   sanity file from a clean copy and runs the triviality tripwire: twenty one-line tactic attempts on
   the statement and its negation. If any succeeds, the formalization is wrong. Fix it, do not
   bypass it.
8. **Seed tasks.** Add three to six initial tasks with `python3 -m omh task add`: at least one
   `falsify`, one `literature` (collect known partial results and failed approaches into
   `problems/<slug>/notes/`), and one `compute`.

Sealing is a decision the repository owner should confirm for real targets. Present the audit
verdict and the prior-art record and ask before sealing unless told to proceed.

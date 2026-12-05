---
name: research-session
description: Run one bounded research session on a sealed open problem in this repository, from briefing to recorded handoff. Use when asked to work on, make progress on, or attempt a problem by slug.
---

Run exactly one session on the problem slug given in the arguments, following `autoresearch.md`.

1. `python3 -m omh brief <slug>` and `python3 -m omh check <slug>`. Read the sealed statement and every
   recorded dead end before planning.
2. `python3 -m omh task pick <slug> --claim`. If there is no suitable open task, add one with
   `python3 -m omh task add` (exact question, first experiment, stop condition, what it changes) and
   claim it. Run `python3 -m omh ledger check` on your intended approach.
3. Work in the order: write the exact claim, try to refute it (use the `falsifier` agent for an
   independent attempt), sketch, have the sketch attacked (`proof-skeptic` agent, given the sketch
   only), then formalize (the `formalize` skill; `lean-prover` agents for independent leaves).
4. Keep the last quarter of the session for `python3 -m omh check`, the ledger entry, closing or
   releasing the task, updating `problems/<slug>/STATE.md` with the single best next task, and a commit.
5. Run `python3 -m omh gate <slug>` only when `Solution.lean` contains a complete `resolution` theorem.
   If it passes, stop and report the receipt path to the owner. Do not push or announce.

Report at the end: the task, what was established and at which level (Lean-checked lemma, refuted,
dead end, sketch), the evidence files, what was not checked, and the next task you queued.

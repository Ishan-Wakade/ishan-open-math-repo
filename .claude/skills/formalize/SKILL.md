---
name: formalize
description: Turn a surviving proof sketch into a Lean 4 proof that can pass the gate, skeleton first. Use when formalizing a lemma or the final resolution for a problem in this repository.
---

Goal: `lean/OpenMath/<Problem>/Solution.lean` ends with `theorem resolution : Statement` (or
`: ¬ Statement`) and `python3 -m omh gate <slug>` passes.

1. **Skeleton first.** Create `Solution/` files that state every lemma of the sketch with a `sorry`
   body, and a `Solution.lean` whose `resolution` is assembled from them. Get this to compile
   (`python3 -m omh check <slug>` lists the `sorry`s). Do not fill any proof until the whole
   skeleton type-checks: this is where wrong statements, missing hypotheses and coercion mistakes
   surface, at almost no cost.
2. **Order the leaves by risk, not by ease.** Fill first the lemma most likely to be false or to hide
   the real difficulty. Proving ten easy lemmas around one impossible one is the classic waste.
3. **Fill leaves.** One lemma at a time; compile the single file with
   `cd lean && lake env lean OpenMath/<Problem>/Solution/<File>.lean`. Independent leaves can go to
   `lean-prover` agents in parallel, one file each, so they do not edit the same file.
4. **Never change a statement to make a proof go through** without re-checking every lemma that uses
   it and recording the change. A weakened lemma that no longer implies the next step is not progress.
5. **Computation.** Finite facts go through `decide` (small) or a certificate checked in Lean: find
   the witness with any script, then have Lean verify the witness. `native_decide` is rejected.
6. **Finish.** No `sorry`, then `python3 -m omh gate <slug>`. Read every error: the gate reports which
   layer failed (scan, build, checker, kernel replay).

Keep files under about 300 lines and lemmas short; long tactic blocks are slow to compile and
fragile. Record each lemma that compiles in the ledger as `lean-checked` with its file as evidence.

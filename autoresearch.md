# One session, one independently checkable contribution

This is the procedure for a single research session on a sealed problem. The rules it relies on are
in [CLAUDE.md](CLAUDE.md). A session ends with exactly one of: a Lean-checked lemma, a refuted lemma
with its counterexample, a documented dead end, a sharper task list, or a gate pass. All five are
useful. A session that ends with an unrecorded "almost works" is the only kind that is wasted.

Budget a session as **20% orient and choose, 55% work, 25% verify and hand off**. Protect the last
quarter: unverified work that is not written down does not exist for the next session.

## 1. Orient (first fifth)

```sh
python3 -m omh brief <slug>          # statement, tasks, dead ends, state
python3 -m omh check <slug>          # current Lean progress: errors and remaining sorries
```

Read the sealed statement itself, not a paraphrase. Read every recorded dead end. Then read
`problems/<slug>/STATE.md` and the notes it links for the route you expect to work on.

## 2. Choose one task

```sh
python3 -m omh task pick <slug> --claim            # weighted draw among free, unblocked tasks
```

The claim is a lease that expires after two hours and can be renewed by claiming again. If nothing
suitable is open, create a task. You must supply all four fields, and each must be specific:

```sh
python3 -m omh task add <slug> <task-id> --kind prove|falsify|formalize|audit|literature|compute \
  --title "..." \
  --question "The exact lemma or question, with all hypotheses and quantifiers." \
  --first-experiment "The first concrete thing to run or derive, doable in minutes." \
  --stop-condition "What result ends this task, in either direction." \
  --changes "What a yes would unlock and what a no would rule out."
```

Good tasks are small enough to finish. "Prove the conjecture" is not a task. "Show the residue
classes n ≡ 1 mod 24 with n < 10^4 all admit a decomposition of type II, exactly" is.

Before starting, check the approach against the ledger:

```sh
python3 -m omh ledger check <slug> --task <task-id> --approach "one sentence describing the approach"
```

## 3. Work (middle half)

Follow this order. Each step is cheaper than the next, and each can kill the idea early.

1. **Write the claim down exactly**, in `problems/<slug>/notes/<task-id>.md`: statement, hypotheses,
   how it connects to the sealed target, and what observation would refute it.
2. **Attack it.** Small cases by exact computation, boundary and degenerate parameters, known
   near-counterexamples. Delegate to the `falsifier` agent for an independent attempt. Put scripts
   in `problems/<slug>/experiments/` with the exact command and output recorded next to them.
3. **Sketch the proof** only once the claim has survived. Number the steps. Mark each step as
   standard (cite Mathlib or a reference), computed, or new.
4. **Have the sketch attacked.** Give the numbered sketch to the `proof-skeptic` agent, without your
   opinion of it. Fix or abandon what it breaks.
5. **Formalize.** State the lemmas in Lean with `sorry`, get the skeleton to type-check, then fill
   the leaves (see the `formalize` skill, or delegate leaves to the `lean-prover` agent). The
   skeleton often shows that a "standard" step is not standard or a hypothesis is missing. That is
   the process working.

Change direction at most once per session, and only because of evidence. If the first experiment
contradicts the claim, that is a result: record it and stop or re-scope. Do not drift through five
half-explored variants.

Stop early when: the claim is refuted; the same obstruction appears a second time; or you are about
to depend on a result you cannot prove or find in Mathlib.

## 4. Verify and hand off (last quarter)

```sh
python3 -m omh check <slug>                        # what compiles, what is still sorry
python3 -m omh gate <slug>                         # only if you believe the resolution is complete
```

Then record the outcome, whatever it is:

```sh
python3 -m omh ledger add <slug> --task <task-id> \
  --approach "what was tried, in one sentence" \
  --outcome progress|lean-checked|dead-end|refuted|inconclusive \
  --summary "what is now known that was not known before, and the exact obstruction if it failed" \
  --evidence lean/OpenMath/<Problem>/Solution/Lemma.lean        # required for lean-checked
python3 -m omh task close <slug> <task-id> --outcome done|dead --note "..."   # if the task is finished
python3 -m omh task release <slug> <task-id> --owner <you>                    # if it is not
```

Update `problems/<slug>/STATE.md`: what is Lean-checked (with file names), which routes are live,
which are dead and why, and the single most useful next task. Add that next task to the catalogue.
Commit. Do not push.

If the gate passed: stop. Do not start another task, do not announce anything. Tell the repository
owner, pointing to the receipt file.

## Outcome vocabulary for the ledger

| Outcome | Meaning |
|---|---|
| `lean-checked` | A stated lemma compiles with no `sorry`. Evidence file required. |
| `progress` | A reduction, a sketch that survived attack, or a skeleton that type-checks. Not a result. |
| `refuted` | The lemma or approach is false. The summary gives the counterexample. |
| `dead-end` | Not false, but this approach cannot work, for a stated structural reason. |
| `inconclusive` | Time ran out with nothing decided. Say what the next session should do first. |

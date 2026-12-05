# ishan-open-math-repo

A harness for pointing Claude Code at open mathematical problems, built from the best public
autoresearch harnesses and tightened around one rule: **a problem counts as solved only when a Lean 4
proof of a sealed statement passes the gate.** No agent, reviewer or script can declare a result.

It contains:

- `omh/`: a small standard-library Python tool (problem registry, task picker with leases, dead-end
  ledger, Lean gate, campaign runner).
- `CLAUDE.md`, `autoresearch.md`, `.claude/`: the rules, the one-session procedure, five subagents
  (falsifier, proof-skeptic, statement-auditor, lean-prover, prior-art-scout) and four skills
  (`/research-session`, `/screen-target`, `/formalize`, `/campaign`).
- `lean/`: a Lake project pinned to Lean 4.36.0 and Mathlib v4.36.0.
- `problems/`: one folder per problem. `erdos-straus` is a real open target; `demo-primes` is a
  fixture that exercises the whole pipeline.
- `upstream/`: reference copies of the harnesses this was built from, with their licenses.
- [docs/SURVEY.md](docs/SURVEY.md): the harnesses surveyed, and what was taken from or changed in each.

## Setup

```bash
brew install elan-init
```

```bash
cd lean && lake exe cache get
```

The second command downloads prebuilt Mathlib (about 5 GB). Python 3.10 or newer is needed; there
are no Python dependencies.

## Daily use

Inside Claude Code, in this folder:

- `/research-session erdos-straus` runs one bounded session: brief, draw a task, try to refute,
  sketch, formalize, record the outcome.
- `/screen-target <problem>` vets and sets up a new problem (prior-art search, Lean statement,
  independent statement audit, seal).
- `/campaign erdos-straus` coordinates parallel subagents on distinct tasks.

From a terminal:

```bash
python3 -m omh status
```

```bash
python3 -m omh brief erdos-straus
```

```bash
python3 -m omh gate demo-primes
```

Unattended campaign, each session in its own git worktree and branch (this spends model usage per
session; headless sessions also need a permission mode that lets them edit files, passed with
`--claude-arg`):

```bash
python3 -m omh loop erdos-straus --sessions 4 --parallel 2 --dry-run
```

## What the gate checks

`python3 -m omh gate <slug>` does the following, in a fresh staging project so that stale or edited
build products cannot affect the result:

1. The statement file is byte-identical to the one that was sealed, and the toolchain and Mathlib
   pin are unchanged.
2. The solution sources contain no `sorry`, new axioms, `native_decide`, `unsafe`, elaboration-time
   code or module-system headers, and import only Mathlib, Lean core and the problem's own files.
3. Everything compiles from source.
4. A checker that never imports the solution (so the solution cannot alter how it is parsed) loads
   the compiled environment and requires a `theorem resolution` whose type is literally `Statement`
   or `¬ Statement`, whose transitive axioms are within `propext`, `Classical.choice`, `Quot.sound`,
   and requires that no project file declares any axiom.
5. `leanchecker` replays each project module through Lean's kernel.
6. `nanoda`, an independent kernel written in Rust, re-checks the theorem and its whole dependency
   cone (Mathlib included), admitting only the three axioms.

A pass writes a receipt bound to the hashes of the seal, the solution files and the gate itself.
`python3 -m omh status` recomputes status from those receipts each time, so editing a solution
after a pass returns the problem to `open`. The CI workflow reruns the gate from a clean checkout;
a status line says whether a pass is local only or confirmed on CI.

Sealing a statement (`python3 -m omh seal`) requires a prior-art record, an audit by someone who did
not write the statement, a clean compile of the statement and its sanity lemmas, and the triviality
tripwire: twenty one-line tactic attempts on the statement and on its negation must all fail. An
open problem that falls to `simp` is a formalization error.

## Limits you should know about

- **The gate proves the Lean statement, not the conjecture in the paper.** If the sealed statement
  is a wrong translation, a valid proof of it means nothing. The audit, sanity lemmas and tripwire
  reduce this risk; they do not remove it. Have a mathematician read the statement before believing
  or announcing any result.
- **Local runs are not a sandbox.** An agent with shell access could in principle tamper with
  trusted files. The hook, the hash-bound receipts, the pull-request guard and the clean CI rerun
  make tampering visible; they do not make it impossible. The upstream verifier's Linux sandbox
  (bubblewrap, landrun, Comparator) is the model for a hardened runner and is not ported here.
- **A tool crash is never a pass.** `leanchecker` was seen to crash intermittently when given
  several modules at once on macOS, so the gate replays one module per process and retries. If it
  keeps crashing, the gate fails.
- **Nothing here makes an open problem easy.** Erdős–Straus has resisted 75 years of work. Expect
  sessions to produce Lean-checked partial lemmas, refuted ideas and documented dead ends.

## Tests

```bash
cd tests && PYTHONPATH=.. python3 -m unittest test_harness
```

```bash
cd tests && PYTHONPATH=.. python3 -m unittest test_lean_gate
```

The second suite needs Lean and takes about four minutes. It runs the real gate against valid
proofs and disproofs and against cheating attempts (hidden `sorry`, custom axiom, unused axiom,
`native_decide`, proving a different or shadowed statement), with the source scan disabled so the
deeper layers are shown to catch each one on their own.

## License

Apache-2.0 for this repository's own code. Material under `upstream/` keeps its original licenses.
See [NOTICE](NOTICE).

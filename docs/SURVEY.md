# Survey of open-math harnesses (5 December 2026)

What was looked at, what was copied, and what this repository does differently. Star counts and
licenses were read from GitHub on the date above. Claims about results come from the projects
themselves or from press coverage and were not verified here.

## Copied and adapted (autoresearch loops, licensed)

| Project | What it is | License | Used here |
|---|---|---|---|
| [1337isnot1337/erdos-99](https://github.com/1337isnot1337/erdos-99) (Cinna Davis) | Collaborative agent research on Erdős problem 99: `AGENTS.md`, an `autoresearch.md` playbook for one bounded session, weighted task picker, overlap search, research packages, review policy | Apache-2.0 | Copied to `upstream/erdos-99`. Source of the session shape, task cards and the no-repeat rule |
| [bigospeedrun/verifier](https://github.com/bigospeedrun/verifier) (copied from Davis's fork) | Isolated Lean reruns of submitted proofs against verifier-owned statements, with Comparator, nanoda, an axiom audit and receipts | Apache-2.0 | Copied to `upstream/bigospeedrun-verifier`. Source of the gate design |
| [1337isnot1337/solved-conjectures](https://github.com/1337isnot1337/solved-conjectures) (Cinna Davis) | Catalogue of claimed resolutions with a long `AGENTS.md` (eligibility gate, significance policy, publication procedure) and Lean verification scripts | MIT | Harness files copied to `upstream/solved-conjectures`. Source of the eligibility and prior-art rules |

Press coverage describes Davis's main harness as a private, internally refined system paired with
a frontier model. That harness is not public. What is public, and copied here, are the repositories
above, which show its conventions: the agent instructions, playbooks, pickers and verifiers.

## Surveyed, not copied

| Project | Why not copied |
|---|---|
| [project-numina/numina-lean-agent](https://github.com/project-numina/numina-lean-agent) | Claude Code plus a Lean MCP tool layer; strong reported results. No license, so no code was taken. Its skeleton-first formalization practice is common knowledge and is reflected in the `formalize` skill |
| [Kripner/openprover](https://github.com/Kripner/openprover) | Planner and parallel workers with Lean verification, MIT. A proving agent, outside the chosen scope (autoresearch loops). A good candidate to add as a `lean-prover` backend |
| [algorithmicsuperintelligence/openevolve](https://github.com/algorithmicsuperintelligence/openevolve), [SakanaAI/ShinkaEvolve](https://github.com/SakanaAI/ShinkaEvolve) | AlphaEvolve-style program evolution for constructions and bounds, Apache-2.0. Outside the chosen scope. Useful for `compute` and `falsify` tasks that search for extremal objects |
| [google-deepmind/formal-conjectures](https://github.com/google-deepmind/formal-conjectures) | Not a harness: about 2,600 Lean statements of conjectures, Apache-2.0. The best source of pre-formalized targets; recommended in the `screen-target` skill |
| [openai/math](https://github.com/openai/math) | Results, Lean proofs and reasoning traces rather than a reusable harness |
| [teorth/erdosproblems](https://github.com/teorth/erdosproblems) | Community database of problem status; a prior-art venue |
| 1337isnot1337/sextics | Autoresearch repository with no license; not copied |

## What this repository changes

1. **One acceptance rule.** Upstream catalogues mix levels (fully Lean-verified, partially verified,
   written proof only) and let a single agent review promote a theorem. Here only the Lean gate
   changes status, and status is recomputed from hash-bound receipts instead of being written into
   a README table or manifest by an agent.
2. **No standing assumptions.** One upstream instructs agents to assume a specific unverified
   external proof is correct and build on it. Here an unformalized result can only appear as an
   explicit hypothesis, which makes the result conditional and unable to pass the gate.
3. **Statement integrity is a first-class step.** Sealing requires an independent audit, sanity
   lemmas, and a triviality tripwire that tries one-line tactics on the statement and its negation.
   Upstream relies on maintainers reviewing statements by hand.
4. **A checker the solution cannot influence.** The axiom and type check runs in a file that
   imports only `Lean` and inspects the compiled environment, so macros, notations or options
   defined by the solution cannot change what is checked. The type must be exactly the sealed
   statement or its negation.
5. **Mechanized memory of failures.** Upstream asks agents not to repeat a failed approach without
   naming the changed hypothesis. Here a ledger enforces it: a similar approach on the same task is
   refused until a changed hypothesis is supplied.
6. **Leases instead of advisory claims.** Parallel sessions draw tasks under expiring leases shared
   across git worktrees, so two agents do not take the same task and a crashed one does not block it.
7. **Falsify before proving.** The procedure and a dedicated subagent put exact-arithmetic
   refutation attempts ahead of proof effort.
8. **Built for Claude Code.** Subagents with fresh contexts for independent review, skills for the
   recurring procedures, a hook that blocks edits to trusted files, and a headless runner that puts
   each session in its own worktree and runs the gate itself.
9. **Small and tested.** About fifteen hundred lines of dependency-free Python, problem-agnostic, with
   tests that include attempts to cheat the gate. Runs on macOS; upstream verification needs Linux.

## What upstream does better

- The Big O Speedrun verifier runs proofs in a real sandbox (bubblewrap and landrun, no network, no
  secrets) and compares statements with Comparator. The gate here runs both kernels (Lean's and
  nanoda) but has none of that isolation. Porting it to the CI job is the most valuable hardening step.
- erdos-99 has a large corpus of worked tasks, route maps and audits for one problem. This
  repository starts each problem empty.

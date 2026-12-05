---
name: campaign
description: Coordinate several parallel agents on one sealed problem with distinct tasks and an independent reviewer, then integrate the results. Use when asked to run a campaign, swarm, or batch on a problem.
---

You are the controller. Workers get distinct tasks; nobody redraws inside a worker.

1. `python3 -m omh brief <slug>`. Make sure the catalogue has enough open tasks; add missing ones.
2. Draw the batch once: `python3 -m omh task pick <slug> --count N --claim --owner controller`.
   Include at least one `falsify` task in any batch that contains `prove` tasks on the same claim.
3. Launch one subagent per task in a single message so they run concurrently. Each brief contains:
   the slug, its task id and full task record, the instruction to follow CLAUDE.md and
   autoresearch.md, the files it owns (workers must not edit the same Lean file), and the required
   report format (established level, evidence files, what was not checked). Give workers the task,
   not your expectations about the answer.
4. When workers return, do not accept their summaries. Read the artifacts. For every claimed lemma
   run `python3 -m omh check <slug>`; for every claimed sketch run a `proof-skeptic` agent that has not
   seen the worker's reasoning.
5. Record one ledger entry per task, close or release each task, update `STATE.md`, queue the next
   tasks, commit.

For unattended runs in separate worktrees use the headless runner instead:
`python3 -m omh loop <slug> --sessions 8 --parallel 2`. It gives each session a fresh context, its
own branch and one leased task, runs the gate after each session, and stops starting new sessions
once the gate passes. It never pushes. Each session spends model usage; ask the owner for the
session count before starting.

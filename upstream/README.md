# Upstream harnesses (reference copies)

Verbatim copies of the harness parts of three public projects, kept so the originals can be read
and compared offline. They are not used at run time and nothing here is an instruction to agents
working in this repository. Each folder keeps its own license; see [../NOTICE](../NOTICE) for
sources, commits and what was adapted.

| Folder | Source | License | What was copied |
|---|---|---|---|
| `erdos-99/` | 1337isnot1337/erdos-99 @ e5ca7c8 | Apache-2.0 | AGENTS.md, autoresearch playbook, review and coordination policy, picker/overlap/package scripts, CI tools, the full-solution prompt |
| `bigospeedrun-verifier/` | bigospeedrun/verifier via 1337isnot1337/verifier @ 1e009d7 | Apache-2.0 | Verifier controller, profiles, trusted challenges, tests, workflows, auto-research instructions |
| `solved-conjectures/` | 1337isnot1337/solved-conjectures @ f80374b | MIT | AGENTS.md, Lean verify/replay/audit scripts, ProofAudit.lean, prior-art venues list |

Not copied: the research corpora (hundreds of megabytes of problem-specific notes and proofs),
and projects without a license that permits copying.

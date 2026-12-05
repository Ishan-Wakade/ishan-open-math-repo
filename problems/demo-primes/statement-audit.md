# Statement audit: demo-primes

This is the harness fixture, audited by the harness author; it is not an open problem.

- Source read: Euclid IX.20, in the standard modern form.
- Quantifiers: for all n, there exists p. Matches.
- Domains: n and p are natural numbers; `Nat.Prime` excludes 0 and 1.
- Hypotheses: none in the source, none in the statement.
- Not vacuous: the universal ranges over all naturals.
- Degenerate cases: n = 0 is satisfied by p = 2, as it should be.
- Sanity lemmas: 2 is prime; the witness 5 works for the bound 4.
- Known results: consistent with Mathlib's `Nat.exists_infinite_primes`.

Verdict: FAITHFUL (fixture)

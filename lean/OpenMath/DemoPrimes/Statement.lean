import Mathlib.Data.Nat.Prime.Basic

/-!
DEMO (not an open problem): there are arbitrarily large primes.
This problem exists only to exercise the harness end to end.
-/

namespace OpenMath.DemoPrimes

/-- For every bound there is a prime at least that large. -/
def Statement : Prop := ∀ n : ℕ, ∃ p : ℕ, n ≤ p ∧ p.Prime

end OpenMath.DemoPrimes

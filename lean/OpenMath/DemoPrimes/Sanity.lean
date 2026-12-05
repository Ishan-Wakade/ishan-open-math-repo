import Mathlib.Tactic
import OpenMath.DemoPrimes.Statement

/-! Sanity lemmas for the demo statement. -/

namespace OpenMath.DemoPrimes

example : ∃ p : ℕ, 4 ≤ p ∧ p.Prime := ⟨5, by norm_num, by norm_num⟩

example : ¬ (0 : ℕ).Prime := by norm_num

end OpenMath.DemoPrimes

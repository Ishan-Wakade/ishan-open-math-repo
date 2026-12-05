import Mathlib

/-!
Erdős–Straus conjecture (1948; Erdős problem #242).

For every integer n ≥ 2 the fraction 4/n is a sum of three unit fractions:
there are positive integers x, y, z with 4/n = 1/x + 1/y + 1/z.
The integers x, y, z need not be distinct.

This file is TRUSTED and sealed. It must not change.
-/

namespace OpenMath.ErdosStraus

/-- For every natural number `n ≥ 2` there are positive naturals `x, y, z`
with `4/n = 1/x + 1/y + 1/z`, the arithmetic being done in `ℚ`. -/
def Statement : Prop :=
  ∀ n : ℕ, 2 ≤ n → ∃ x y z : ℕ, 0 < x ∧ 0 < y ∧ 0 < z ∧
    (4 : ℚ) / (n : ℚ) = 1 / (x : ℚ) + 1 / (y : ℚ) + 1 / (z : ℚ)

end OpenMath.ErdosStraus

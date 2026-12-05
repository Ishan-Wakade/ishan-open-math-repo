import OpenMath.ErdosStraus.Statement

/-!
Sanity lemmas for the Erdős–Straus statement: known small cases hold with the
classical decompositions, the division is genuine rational division, and the
positivity hypotheses are what block the junk value `1 / 0 = 0`.
-/

namespace OpenMath.ErdosStraus

/-- 4/2 = 1/1 + 1/2 + 1/2. -/
example : (4 : ℚ) / ((2 : ℕ) : ℚ) = 1 / ((1 : ℕ) : ℚ) + 1 / ((2 : ℕ) : ℚ) + 1 / ((2 : ℕ) : ℚ) := by
  norm_num

/-- 4/5 = 1/2 + 1/4 + 1/20. -/
example : (4 : ℚ) / ((5 : ℕ) : ℚ) = 1 / ((2 : ℕ) : ℚ) + 1 / ((4 : ℕ) : ℚ) + 1 / ((20 : ℕ) : ℚ) := by
  norm_num

/-- 4/7 = 1/2 + 1/15 + 1/210. -/
example : (4 : ℚ) / ((7 : ℕ) : ℚ) = 1 / ((2 : ℕ) : ℚ) + 1 / ((15 : ℕ) : ℚ) + 1 / ((210 : ℕ) : ℚ) := by
  norm_num

/-- The division is not truncating natural-number division: 4/3 is not 1. -/
example : (4 : ℚ) / ((3 : ℕ) : ℚ) ≠ 1 := by norm_num

/-- Without positivity the statement would be polluted by `1 / 0 = 0` in `ℚ`:
4/4 = 1/1 + 1/0 + 1/0 "holds". The hypotheses `0 < x`, `0 < y`, `0 < z` exclude this. -/
example : (4 : ℚ) / ((4 : ℕ) : ℚ) = 1 / ((1 : ℕ) : ℚ) + 1 / ((0 : ℕ) : ℚ) + 1 / ((0 : ℕ) : ℚ) := by
  norm_num

/-- The bound `2 ≤ n` is needed: for n = 1 there is no solution, since three
unit fractions sum to at most 3 < 4. -/
example : ¬ ∃ x y z : ℕ, 0 < x ∧ 0 < y ∧ 0 < z ∧
    (4 : ℚ) / ((1 : ℕ) : ℚ) = 1 / (x : ℚ) + 1 / (y : ℚ) + 1 / (z : ℚ) := by
  rintro ⟨x, y, z, hx, hy, hz, h⟩
  have hx' : (1 : ℚ) ≤ x := by exact_mod_cast hx
  have hy' : (1 : ℚ) ≤ y := by exact_mod_cast hy
  have hz' : (1 : ℚ) ≤ z := by exact_mod_cast hz
  have h1 : 1 / (x : ℚ) ≤ 1 := by rw [div_le_one (by linarith)]; exact hx'
  have h2 : 1 / (y : ℚ) ≤ 1 := by rw [div_le_one (by linarith)]; exact hy'
  have h3 : 1 / (z : ℚ) ≤ 1 := by rw [div_le_one (by linarith)]; exact hz'
  simp only [one_div] at h1 h2 h3
  norm_num at h
  linarith

end OpenMath.ErdosStraus

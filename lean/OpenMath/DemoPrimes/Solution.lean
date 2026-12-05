import Mathlib.Data.Nat.Prime.Infinite
import OpenMath.DemoPrimes.Statement

namespace OpenMath.DemoPrimes

theorem resolution : Statement := fun n => Nat.exists_infinite_primes n

end OpenMath.DemoPrimes

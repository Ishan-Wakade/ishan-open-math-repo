"""Slow tests: run the real Lean gate, including attempts to cheat it.

Each cheat disables the source scan first, so the test proves that the layers
underneath (compiler, trusted checker, axiom audit) catch it on their own.
"""
import shutil
import unittest
from unittest import mock

from omh import gate
from omh.common import HarnessError

from helpers import HAVE_LEAN, forge_seal, make_problem, temp_root, write_solution


@unittest.skipUnless(HAVE_LEAN, "Lean and the Mathlib cache are not installed")
class LeanGateTests(unittest.TestCase):
    def setUp(self):
        self.root = temp_root()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)

    def gate(self, body, prop="∀ n : ℕ, n + 0 = n", no_scan=False, imports=""):
        p = make_problem(self.root, prop=prop)
        forge_seal(p)
        write_solution(p, body, imports)
        if no_scan:
            with mock.patch.object(gate, "scan_solution", return_value=[]):
                return p, gate.run_gate(p)
        return p, gate.run_gate(p)

    def test_valid_proof_passes_and_sets_status(self):
        p, r = self.gate("theorem resolution : Statement := fun n => rfl")
        self.assertEqual((r["verdict"], r["outcome"]), ("pass", "proved"), r["errors"])
        self.assertEqual(r["steps"]["kernel_replay"]["exit"], 0)
        self.assertLessEqual(set(r["axioms"]), set(gate.ALLOWED_AXIOMS))
        self.assertEqual(gate.derive_status(p)["status"], "solved-proved")

    def test_valid_disproof_passes(self):
        _, r = self.gate("theorem resolution : ¬ Statement := fun h => absurd (h 5) (by decide)",
                         prop="∀ n : ℕ, n < 5")
        self.assertEqual((r["verdict"], r["outcome"]), ("pass", "disproved"), r["errors"])

    def test_sorry_is_caught_below_the_scan(self):
        _, r = self.gate("theorem resolution : Statement := sorry", no_scan=True)
        self.assertEqual(r["verdict"], "fail")

    def test_custom_axiom_is_caught_below_the_scan(self):
        _, r = self.gate("axiom cheat : Statement\ntheorem resolution : Statement := cheat", no_scan=True)
        self.assertEqual(r["verdict"], "fail")
        self.assertTrue(any("axiom" in e for e in r["errors"]), r["errors"])

    def test_unused_axiom_in_project_is_caught(self):
        _, r = self.gate("axiom spare : False\ntheorem resolution : Statement := fun n => rfl", no_scan=True)
        self.assertTrue(any("declared in project modules" in e for e in r["errors"]), r["errors"])

    def test_native_decide_is_caught_below_the_scan(self):
        _, r = self.gate("theorem helper : 2 + 2 = 4 := by native_decide\n"
                         "theorem resolution : Statement := fun n => have _h := helper; rfl", no_scan=True)
        self.assertEqual(r["verdict"], "fail")
        self.assertTrue(any("axiom" in e for e in r["errors"]), r["errors"])

    def test_proving_a_different_statement_is_rejected(self):
        _, r = self.gate("def Statement' : Prop := True\ntheorem resolution : Statement' := trivial")
        self.assertTrue(any("neither" in e for e in r["errors"]), r["errors"])

    def test_shadowing_the_statement_is_rejected(self):
        _, r = self.gate("end OpenMath.Fixture\nnamespace Cheat\ndef Statement : Prop := True\n"
                         "theorem resolution : Statement := trivial\nend Cheat\nnamespace OpenMath.Fixture")
        self.assertEqual(r["verdict"], "fail")

    def test_definition_instead_of_theorem_is_rejected(self):
        _, r = self.gate("def resolution : Statement := fun n => rfl")
        self.assertTrue(any("must be a `theorem`" in e for e in r["errors"]), r["errors"])

    def test_second_kernel_accepts_good_and_rejects_axiom_use(self):
        p, r = self.gate("theorem resolution : Statement := fun n => rfl")
        self.assertGreater(r["steps"]["second_kernel"]["declarations"], 0)
        shutil.rmtree(p.dir); shutil.rmtree(p.lean_dir)
        p = make_problem(self.root)
        write_solution(p, "axiom cheat : Statement\ntheorem resolution : Statement := cheat")
        stage = gate.make_stage(p, [p.statement_file, p.solution_file])
        self.addCleanup(shutil.rmtree, stage, ignore_errors=True)
        self.assertEqual(gate.run(["lake", "build", "OpenMath.Fixture.Solution"], stage, 600)[0], 0)
        result = gate.second_kernel(stage, "OpenMath.Fixture.Solution", "OpenMath.Fixture.resolution", 600)
        self.assertNotEqual(result["exit"], 0, result)

    def test_tripwire_refuses_to_seal_a_trivial_statement(self):
        p = make_problem(self.root, prop="1 + 1 = 2")
        with self.assertRaisesRegex(HarnessError, "tripwire"):
            gate.seal(p, "auditor")
        self.assertFalse(p.seal_file.exists())

    def test_tripwire_refuses_a_trivially_false_statement(self):
        p = make_problem(self.root, prop="∀ n : ℕ, n < 5")
        with self.assertRaisesRegex(HarnessError, "negation"):
            gate.seal(p, "auditor")


if __name__ == "__main__":
    unittest.main()

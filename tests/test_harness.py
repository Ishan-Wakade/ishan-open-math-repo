"""Fast tests: no Lean required."""
import io
import json
import shutil
import sys
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from omh import gate, guard, ledger, loop, tasks
from omh.cli import main
from omh.common import HarnessError
from omh.problems import create, load

from helpers import forge_seal, make_problem, temp_root, write_solution


class Base(unittest.TestCase):
    def setUp(self):
        self.root = temp_root()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.p = make_problem(self.root)


class ScanTests(Base):
    def violations(self, body, imports=""):
        write_solution(self.p, body, imports)
        return gate.scan_solution(self.p)

    def test_clean_solution_passes(self):
        self.assertEqual(self.violations("theorem resolution : Statement := fun n => rfl"), [])

    def test_each_escape_hatch_is_caught(self):
        cases = {
            "theorem resolution : Statement := sorry": "sorry",
            "axiom cheat : Statement": "axiom",
            "theorem resolution : Statement := by native_decide": "native_decide",
            "unsafe def f : Nat := 0": "unsafe",
            "run_cmd Lean.logInfo \"x\"": "elaboration time",
            "#eval 1": "elaboration time",
            "elab \"foo\" : tactic => pure ()": "elaborator",
            "set_option debug.skipKernelTC true in\ntheorem x : True := trivial": "kernel",
            "@[implemented_by foo] def g : Nat := 0": "compiled behavior",
            "initialize foo : Nat ← pure 0": "import time",
        }
        for body, expect in cases.items():
            with self.subTest(body=body):
                found = self.violations(body)
                self.assertTrue(any(expect in v for v in found), found)

    def test_comments_and_strings_do_not_trigger(self):
        body = ('/- sorry axiom /- nested native_decide -/ -/\n-- sorry\n'
                'def s : String := "sorry axiom"\ntheorem resolution : Statement := fun n => rfl')
        self.assertEqual(self.violations(body), [])

    def test_identifiers_containing_keywords_are_fine(self):
        self.assertEqual(self.violations("theorem axiom_free_sorryless : True := trivial"), [])

    def test_imports_are_restricted(self):
        self.assertTrue(any("outside the allowed set" in v
                            for v in self.violations("theorem x : True := trivial", "import OpenMath.Other.Solution\n")))
        self.assertEqual(self.violations("theorem x : True := trivial", "import Mathlib.Tactic\n"), [])

    def test_module_system_header_is_rejected(self):
        self.p.solution_file.write_text("module\nimport Mathlib\n", encoding="utf-8")
        self.assertTrue(any("module" in v for v in gate.scan_solution(self.p)))

    def test_unclosed_comment_is_a_violation(self):
        self.assertTrue(self.violations("/- never closed"))


class SealAndStatusTests(Base):
    def test_draft_until_sealed(self):
        self.assertEqual(gate.derive_status(self.p)["status"], "draft")

    def test_seal_requires_a_faithful_audit(self):
        (self.p.dir / "statement-audit.md").write_text("Verdict: UNFAITHFUL\n")
        with self.assertRaisesRegex(HarnessError, "FAITHFUL"):
            gate.seal(self.p, "someone")
        (self.p.dir / "statement-audit.md").write_text("TODO check\n\nVerdict: FAITHFUL\n")
        with self.assertRaisesRegex(HarnessError, "TODO"):
            gate.seal(self.p, "someone")

    def test_open_problem_needs_prior_art_record(self):
        p = make_problem(self.root, "real", "Real", kind="open")
        with self.assertRaisesRegex(HarnessError, "prior_art"):
            gate.seal(p, "someone")

    def test_statement_with_sorry_cannot_be_sealed(self):
        p = create(self.root, "raw", "Raw", "t", "s", "demo")
        (p.dir / "statement-audit.md").write_text("Verdict: FAITHFUL\n")
        with self.assertRaisesRegex(HarnessError, "sorry"):
            gate.seal(p, "someone")

    def test_tampered_statement_breaks_the_seal(self):
        forge_seal(self.p)
        self.assertEqual(gate.derive_status(self.p)["status"], "open")
        self.p.statement_file.write_text(self.p.statement_file.read_text() + "\n-- weakened\n")
        self.assertEqual(gate.derive_status(self.p)["status"], "seal-broken")
        self.assertEqual(gate.run_gate(self.p)["verdict"], "fail")

    def test_receipt_is_bound_to_the_exact_solution(self):
        forge_seal(self.p)
        write_solution(self.p, "theorem resolution : Statement := fun n => rfl")
        receipt = {"schema": 1, "verdict": "pass", "errors": [], "outcome": "proved",
                   "seal_sha256": gate.sha256_file(self.p.seal_file),
                   "solution": gate.solution_tree(self.p), "host": {"ci": False},
                   "gate_sha256": gate.sha256_text(gate.sha256_file(gate.gate_checker(self.root))
                                                   + gate.sha256_file(Path(gate.__file__)))}
        (self.p.dir / "receipts").mkdir()
        (self.p.dir / "receipts/20260101T000000Z-pass.json").write_text(json.dumps(receipt))
        self.assertEqual(gate.derive_status(self.p)["status"], "solved-proved")
        write_solution(self.p, "theorem resolution : Statement := fun n => by rfl")
        status = gate.derive_status(self.p)
        self.assertEqual(status["status"], "open")
        self.assertIn("stale", status["detail"])

    def test_gate_rejects_scan_violations_without_lean(self):
        forge_seal(self.p)
        write_solution(self.p, "theorem resolution : Statement := sorry")
        receipt = gate.run_gate(self.p)
        self.assertEqual(receipt["verdict"], "fail")
        self.assertFalse((self.p.dir / "receipts").exists())


class TaskTests(Base):
    def add(self, tid, **kw):
        return tasks.add(self.p, tid, kw.pop("kind", "prove"), "title", "Is the bound sharp for n = 7?",
                         "Enumerate all cases for n = 7 exactly.", "Stop after the enumeration ends.",
                         "Yes closes route A; no gives a counterexample.", **kw)

    def test_vague_tasks_are_refused(self):
        with self.assertRaisesRegex(HarnessError, "vague"):
            tasks.add(self.p, "t", "prove", "t", "why?", "x", "y", "z")

    def test_pick_respects_dependencies_and_leases(self):
        self.add("a"); self.add("b", depends_on=["a"])
        self.assertEqual([t["id"] for t in tasks.pick(self.p, 5, seed=1)], ["a"])
        tasks.claim(self.p, "a", "s1")
        self.assertEqual(tasks.pick(self.p, 5, seed=1), [])
        with self.assertRaisesRegex(HarnessError, "leased"):
            tasks.claim(self.p, "a", "s2")
        tasks.claim(self.p, "a", "s1")  # renewal by the owner is fine
        tasks.claim(self.p, "a", "rev", role="reviewer")  # a deliberate audit may overlap
        tasks.close(self.p, "a", "done", "Enumeration finished; bound is sharp.")
        self.assertEqual([t["id"] for t in tasks.pick(self.p, 5, seed=1)], ["b"])

    def test_expired_lease_is_released(self):
        self.add("a")
        tasks.claim(self.p, "a", "s1", ttl=-1)
        self.assertIsNone(tasks.lease(self.p, "a"))
        tasks.claim(self.p, "a", "s2")

    def test_batch_pick_is_distinct_and_seeded(self):
        for t in "abcd":
            self.add(t)
        first = [t["id"] for t in tasks.pick(self.p, 3, seed=7)]
        self.assertEqual(len(set(first)), 3)
        self.assertEqual(first, [t["id"] for t in tasks.pick(self.p, 3, seed=7)])


class LedgerTests(Base):
    def test_repeat_of_a_dead_end_needs_a_changed_hypothesis(self):
        ledger.add(self.p, "a", "Induct on n using the strong form of the lemma", "dead-end",
                   "The inductive step needs the bound it is trying to prove.")
        with self.assertRaisesRegex(HarnessError, "resembles a recorded failure"):
            ledger.add(self.p, "a", "Use strong induction on n with the lemma", "progress",
                       "Trying the induction again from scratch.")
        ledger.add(self.p, "a", "Use strong induction on n with the lemma", "progress",
                   "Induction now closes for even n.",
                   changed_hypothesis="Restrict to even n, where the bound is known.")
        ledger.add(self.p, "b", "Induct on n using the strong form of the lemma", "progress",
                   "Same idea on a different task is allowed.")
        self.assertEqual(len(ledger.entries(self.p)), 3)

    def test_lean_checked_needs_real_evidence(self):
        with self.assertRaisesRegex(HarnessError, "evidence"):
            ledger.add(self.p, "a", "Formalized the key lemma in Lean", "lean-checked", "Lemma compiles cleanly.")
        with self.assertRaisesRegex(HarnessError, "does not exist"):
            ledger.add(self.p, "a", "Formalized the key lemma in Lean", "lean-checked",
                       "Lemma compiles cleanly.", evidence=["lean/Nope.lean"])


class GuardTests(Base):
    def test_trusted_paths(self):
        r = self.root
        self.assertIsNotNone(guard.protected_reason(r, "omh/lean/Gate.lean"))
        self.assertIsNotNone(guard.protected_reason(r, "problems/fixture/receipts/x.json"))
        self.assertIsNotNone(guard.protected_reason(r, "upstream/erdos-99/AGENTS.md"))
        stmt = "lean/OpenMath/Fixture/Statement.lean"
        self.assertIsNone(guard.protected_reason(r, stmt))  # editable while drafting
        forge_seal(self.p)
        self.assertIsNotNone(guard.protected_reason(r, stmt))
        self.assertIsNone(guard.protected_reason(r, "lean/OpenMath/Fixture/Solution.lean"))

    def test_hook_blocks_with_exit_2(self):
        forge_seal(self.p)
        event = {"tool_name": "Edit", "tool_input": {"file_path": str(self.p.statement_file)}}
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(guard.hook(self.root), 2)
        self.assertIn("sealed statement", err.getvalue())
        event["tool_input"]["file_path"] = str(self.p.solution_file)
        with mock.patch.object(sys, "stdin", io.StringIO(json.dumps(event))):
            self.assertEqual(guard.hook(self.root), 0)


class CliTests(Base):
    def test_brief_and_status_run(self):
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out):
            self.assertEqual(main(["--root", str(self.root), "brief", "fixture"]), 0)
            self.assertEqual(main(["--root", str(self.root), "status"]), 0)
        self.assertIn("def Statement", out.getvalue())
        self.assertIn("draft", out.getvalue())

    def test_errors_are_reported_not_raised(self):
        with redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["--root", str(self.root), "status", "missing"]), 2)
        self.assertIn("no problem", err.getvalue())

    def test_loop_refuses_unsealed_problem(self):
        with self.assertRaisesRegex(HarnessError, "seal the statement"):
            loop.run(self.root, "fixture", 1, 1, dry_run=True)


class LoopTests(Base):
    """The campaign runner, driven by a stand-in for the `claude` binary."""

    def setUp(self):
        super().setUp()
        import subprocess
        forge_seal(self.p)
        (self.root / ".gitignore").write_text(".lake/\n.omh-session.log\n")
        for args in (["init", "-q", "-b", "main"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", "init"]):
            subprocess.run(["git", "-C", str(self.root), *args], check=True)
        self.fake = self.root / "fake-claude"
        self.fake.write_text("#!/bin/sh\necho \"session ran in $PWD with $OMH_SESSION\"\n"
                             "echo note > note.txt && git add note.txt && "
                             "git -c user.name=t -c user.email=t@example.com commit -qm work\n")
        self.fake.chmod(0o755)
        self.addCleanup(shutil.rmtree, self.root.parent / f".{self.root.name}-worktrees", ignore_errors=True)

    def test_dry_run_starts_nothing(self):
        plan = loop.run(self.root, "fixture", 3, 2, dry_run=True)
        self.assertEqual(len(plan), 3)
        self.assertFalse((self.root.parent / f".{self.root.name}-worktrees").exists())

    def test_sessions_get_their_own_worktree_and_branch(self):
        results = loop.run(self.root, "fixture", 2, 2, claude_bin=str(self.fake))
        self.assertEqual(len(results), 2)
        self.assertEqual({r["exit"] for r in results}, {0})
        self.assertEqual({r["commits"] for r in results}, {1})
        self.assertEqual(len({r["worktree"] for r in results}), 2)
        for r in results:
            self.assertIn("session ran", (Path(r["worktree"]) / ".omh-session.log").read_text())
            self.assertNotIn("gate", r)  # no Solution.lean, so the gate was not run
        self.assertFalse((self.root / "note.txt").exists())  # the main checkout is untouched

    def test_missing_binary_is_reported(self):
        with self.assertRaisesRegex(HarnessError, "not found"):
            loop.run(self.root, "fixture", 1, 1, claude_bin="definitely-not-a-binary")


if __name__ == "__main__":
    unittest.main()

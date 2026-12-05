"""Test fixtures: a throwaway repository root that reuses the real Mathlib cache."""
from __future__ import annotations

import shutil
import tempfile
from pathlib import Path

from omh import gate
from omh.common import now, sha256_file, write_json
from omh.problems import create

REPO = Path(__file__).resolve().parents[1]
HAVE_LEAN = shutil.which("lake") is not None and (REPO / "lean/.lake/packages/mathlib").is_dir()

AUDIT_OK = "# audit\n\nAll items checked against the source.\n\nVerdict: FAITHFUL\n"


def temp_root() -> Path:
    root = Path(tempfile.mkdtemp(prefix="omh-test-"))
    (root / "omh/lean").mkdir(parents=True)
    shutil.copy(REPO / "omh/lean/Gate.lean", root / "omh/lean/Gate.lean")
    (root / "lean").mkdir()
    for name in ("lean-toolchain", "lake-manifest.json", "lakefile.toml"):
        shutil.copy(REPO / "lean" / name, root / "lean" / name)
    if HAVE_LEAN:
        (root / "lean/.lake").mkdir()
        (root / "lean/.lake/packages").symlink_to(REPO / "lean/.lake/packages", target_is_directory=True)
    return root


def make_problem(root: Path, slug: str = "fixture", lean: str = "Fixture",
                 prop: str = "∀ n : ℕ, n + 0 = n", kind: str = "demo"):
    p = create(root, slug, lean, "fixture", "none", kind)
    p.statement_file.write_text(
        f"import Mathlib.Data.Nat.Notation\n\nnamespace OpenMath.{lean}\n\n"
        f"def Statement : Prop := {prop}\n\nend OpenMath.{lean}\n", encoding="utf-8")
    p.sanity_file.unlink()
    (p.dir / "statement-audit.md").write_text(AUDIT_OK, encoding="utf-8")
    return p


def forge_seal(p) -> None:
    """Seal without running Lean. Tests only: skips the audit, build and tripwire."""
    write_json(p.seal_file, {
        "schema": 1, "slug": p.slug, "sealed_at": now(), "auditor": "test",
        "statement_sha256": sha256_file(p.statement_file),
        "sanity_sha256": sha256_file(p.sanity_file) if p.sanity_file.is_file() else None,
        "audit_sha256": "", "toolchain": gate.toolchain(p.root),
        "mathlib_rev": gate.mathlib_rev(p.root), "tripwire": {"status": "skipped"}})


def write_solution(p, body: str, imports: str = "") -> None:
    p.solution_file.write_text(
        f"{imports}import OpenMath.{p.lean_name}.Statement\n\nnamespace OpenMath.{p.lean_name}\n\n"
        f"{body}\n\nend OpenMath.{p.lean_name}\n", encoding="utf-8")

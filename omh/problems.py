"""Problem registry: one folder per problem, one trusted Lean statement each."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .common import HarnessError, LEAN_NAME, check_slug, now, read_json, write_json

KINDS = ("open", "demo")


@dataclass(frozen=True)
class Problem:
    root: Path
    slug: str
    meta: dict

    @property
    def dir(self) -> Path:
        return self.root / "problems" / self.slug

    @property
    def lean_name(self) -> str:
        return self.meta["lean_name"]

    @property
    def lean_dir(self) -> Path:
        return self.root / "lean" / "OpenMath" / self.lean_name

    @property
    def module(self) -> str:
        return f"OpenMath.{self.lean_name}"

    @property
    def statement_file(self) -> Path:
        return self.lean_dir / "Statement.lean"

    @property
    def sanity_file(self) -> Path:
        return self.lean_dir / "Sanity.lean"

    @property
    def solution_file(self) -> Path:
        return self.lean_dir / "Solution.lean"

    def solution_files(self) -> list[Path]:
        """Solution.lean plus everything under Solution/, in a stable order."""
        files = [self.solution_file] if self.solution_file.is_file() else []
        sub = self.lean_dir / "Solution"
        if sub.is_dir():
            files += sorted(p for p in sub.rglob("*.lean") if p.is_file())
        return files

    @property
    def seal_file(self) -> Path:
        return self.dir / "SEAL.json"

    def seal(self) -> dict | None:
        return read_json(self.seal_file) if self.seal_file.is_file() else None


def load(root: Path, slug: str) -> Problem:
    check_slug(slug)
    path = root / "problems" / slug / "problem.json"
    if not path.is_file():
        raise HarnessError(f"no problem '{slug}' (expected {path.relative_to(root)})")
    meta = read_json(path)
    if meta.get("slug") != slug:
        raise HarnessError(f"{path}: slug field does not match its folder")
    if not LEAN_NAME.fullmatch(meta.get("lean_name", "")):
        raise HarnessError(f"{path}: lean_name must be CamelCase")
    if meta.get("kind") not in KINDS:
        raise HarnessError(f"{path}: kind must be one of {KINDS}")
    return Problem(root, slug, meta)


def all_slugs(root: Path) -> list[str]:
    base = root / "problems"
    if not base.is_dir():
        return []
    return sorted(p.parent.name for p in base.glob("*/problem.json"))


STATEMENT_TEMPLATE = """import Mathlib

/-!
{title}

Source: {source}

This file is TRUSTED. Once sealed it must not change. It may import only
Mathlib and must define exactly one target, `Statement : Prop`.
-/

namespace OpenMath.{lean}

/-- TODO: the exact statement, with every quantifier and hypothesis of the source. -/
def Statement : Prop := sorry

end OpenMath.{lean}
"""

SANITY_TEMPLATE = """import OpenMath.{lean}.Statement

/-!
Sanity lemmas for the definitions used by `Statement`. These are TRUSTED and
sealed together with the statement. Prove small known cases and non-vacuity
facts here, so a wrong formalization fails before anyone spends a week on it.
-/

namespace OpenMath.{lean}

end OpenMath.{lean}
"""

AUDIT_TEMPLATE = """# Statement audit: {slug}

Written by an auditor who did not write `Statement.lean`.

- Source read (exact paper/version/statement number): TODO
- Quantifiers and their order match the source: TODO
- Domains and coercions (naturals vs integers vs reals, 0 vs 1 indexing, subtraction and division on naturals): TODO
- Hypotheses neither dropped nor added: TODO
- Not vacuous (no empty domain, no contradictory hypotheses): TODO
- Not trivially true or false through a degenerate case (n = 0, empty set, junk values such as x / 0 = 0): TODO
- Sanity lemmas cover: TODO
- Known partial results are consistent with this statement: TODO

Verdict: TODO (write FAITHFUL or UNFAITHFUL, with the reason)
"""

STATE_TEMPLATE = """# State: {slug}

Status is never written here by hand. Run `python3 -m omh status {slug}`.

## Current best understanding

Nothing yet.

## Live routes

None yet. Add tasks with `python3 -m omh task add {slug} ...`.

## Proved intermediate results (Lean-checked only)

None.
"""


def create(root: Path, slug: str, lean_name: str, title: str, source: str, kind: str = "open") -> Problem:
    check_slug(slug)
    if not LEAN_NAME.fullmatch(lean_name):
        raise HarnessError("lean name must be CamelCase, for example Erdos123")
    if kind not in KINDS:
        raise HarnessError(f"kind must be one of {KINDS}")
    pdir = root / "problems" / slug
    ldir = root / "lean" / "OpenMath" / lean_name
    if pdir.exists() or ldir.exists():
        raise HarnessError(f"problem '{slug}' or Lean folder '{lean_name}' already exists")
    for other in all_slugs(root):
        if load(root, other).lean_name == lean_name:
            raise HarnessError(f"lean name already used by '{other}'")
    pdir.mkdir(parents=True)
    ldir.mkdir(parents=True)
    write_json(pdir / "problem.json", {
        "schema": 1, "slug": slug, "lean_name": lean_name, "title": title, "kind": kind,
        "created": now(),
        "source": {"citation": source, "url": "", "statement_ref": ""},
        "informal_statement": "TODO",
        "prior_art": {"checked_at": "", "venues": [], "notes": ""},
        "significance": "TODO",
    })
    write_json(pdir / "tasks.json", {"schema": 1, "tasks": []})
    (pdir / "attempts.jsonl").write_text("", encoding="utf-8")
    (pdir / "STATE.md").write_text(STATE_TEMPLATE.format(slug=slug), encoding="utf-8")
    (pdir / "statement-audit.md").write_text(AUDIT_TEMPLATE.format(slug=slug), encoding="utf-8")
    (ldir / "Statement.lean").write_text(
        STATEMENT_TEMPLATE.format(title=title, source=source, lean=lean_name), encoding="utf-8")
    (ldir / "Sanity.lean").write_text(SANITY_TEMPLATE.format(lean=lean_name), encoding="utf-8")
    return load(root, slug)

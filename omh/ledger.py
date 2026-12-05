"""Attempt ledger: an append-only memory of what was tried and how it ended.

Its main job is to stop agents from re-walking a dead end. A new attempt that
resembles a recorded failure on the same task is refused unless it names the
hypothesis that changed.
"""
from __future__ import annotations

import json
import re
from difflib import SequenceMatcher
from pathlib import Path

from .common import HarnessError, now
from .problems import Problem

OUTCOMES = ("progress", "lean-checked", "dead-end", "refuted", "inconclusive")
FAILED = ("dead-end", "refuted")
SIMILAR = 0.72


def _path(problem: Problem) -> Path:
    return problem.dir / "attempts.jsonl"


def entries(problem: Problem) -> list[dict]:
    path = _path(problem)
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def _norm(text: str) -> str:
    return " ".join(sorted(set(re.findall(r"[a-z0-9]+", text.lower()))))


def similar_failures(problem: Problem, task: str, approach: str) -> list[dict]:
    target = _norm(approach)
    return [e for e in entries(problem)
            if e["task"] == task and e["outcome"] in FAILED
            and SequenceMatcher(None, target, _norm(e["approach"])).ratio() >= SIMILAR]


def check_new(problem: Problem, task: str, approach: str, changed_hypothesis: str = "") -> None:
    """Refuse a repeat of a failed approach that does not say what is different."""
    hits = similar_failures(problem, task, approach)
    if hits and len(changed_hypothesis.strip()) < 15:
        prior = hits[-1]
        raise HarnessError(
            "this resembles a recorded failure on the same task:\n"
            f"  [{prior['ts']}] {prior['approach']}\n  -> {prior['outcome']}: {prior['summary']}\n"
            "Name what is different with --changed-hypothesis, or pick another approach.")


def add(problem: Problem, task: str, approach: str, outcome: str, summary: str,
        evidence: list[str] | None = None, changed_hypothesis: str = "", session: str = "") -> dict:
    if outcome not in OUTCOMES:
        raise HarnessError(f"outcome must be one of {OUTCOMES}")
    if len(approach.strip()) < 15 or len(summary.strip()) < 15:
        raise HarnessError("approach and summary must each be a full sentence")
    if outcome == "lean-checked" and not evidence:
        raise HarnessError("a lean-checked entry must cite the Lean file or receipt as --evidence")
    for item in evidence or []:
        if not (problem.root / item).exists():
            raise HarnessError(f"evidence path does not exist: {item}")
    check_new(problem, task, approach, changed_hypothesis)
    entry = {"ts": now(), "task": task, "approach": approach, "outcome": outcome, "summary": summary,
             "evidence": evidence or [], "changed_hypothesis": changed_hypothesis, "session": session}
    with _path(problem).open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")
    return entry

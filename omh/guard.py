"""Trusted-file protection.

`hook` is a Claude Code PreToolUse hook: it blocks file-editing tools from
touching the files a verdict depends on. `ci_guard` is the same rule applied
to a diff, for pull requests. Neither is a sandbox; the hash-bound receipts
and the clean CI rerun are what make tampering visible.
"""
from __future__ import annotations

import fnmatch
import json
import sys
from pathlib import Path

from .common import git
from .problems import all_slugs, load

ALWAYS = ["upstream/*", "omh/lean/Gate.lean", "omh/gate.py", "omh/guard.py",
          "problems/*/SEAL.json", "problems/*/receipts/*",
          "lean/lean-toolchain", "lean/lake-manifest.json", "lean/lakefile.toml",
          ".claude/settings.json", ".github/workflows/*"]


def protected_reason(root: Path, rel: str) -> str | None:
    """Why this repository-relative path must not be edited by an agent, if it must not."""
    for pattern in ALWAYS:
        if fnmatch.fnmatch(rel, pattern):
            return f"{rel} is a trusted file ({pattern})"
    for slug in all_slugs(root):
        try:
            problem = load(root, slug)
        except Exception:
            continue
        if problem.seal() is None:
            continue
        for path in (problem.statement_file, problem.sanity_file, problem.dir / "statement-audit.md"):
            if rel == str(path.relative_to(root)):
                return f"{rel} belongs to the sealed statement of '{slug}'"
    return None


def hook(root: Path) -> int:
    """Exit 2 (block, message to the agent) when a tool call targets a protected file."""
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    target = (event.get("tool_input") or {}).get("file_path") or (event.get("tool_input") or {}).get("notebook_path")
    if not target:
        return 0
    path = Path(target)
    if not path.is_absolute():
        path = Path(event.get("cwd") or root) / path
    try:
        rel = str(path.resolve().relative_to(root.resolve()))
    except ValueError:
        return 0
    reason = protected_reason(root, rel)
    if reason:
        print(f"Blocked: {reason}. Agents do not edit trusted files. If the statement is wrong, "
              "stop and report it to the repository owner; a corrected statement is a new problem.",
              file=sys.stderr)
        return 2
    return 0


def ci_guard(root: Path, base: str) -> list[str]:
    """Protected files changed relative to `base`."""
    diff = git(root, "diff", "--name-only", f"{base}...HEAD")
    if diff is None:
        return [f"cannot diff against {base}"]
    return [f"{rel}: {reason}" for rel in diff.splitlines()
            if (reason := protected_reason(root, rel))]

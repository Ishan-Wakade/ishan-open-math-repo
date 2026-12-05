"""Shared helpers. Standard library only."""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
LEAN_NAME = re.compile(r"[A-Z][A-Za-z0-9]*\Z")


class HarnessError(Exception):
    """A user-facing failure: bad input, a violated rule, or a failed check."""


def repo_root() -> Path:
    env = os.environ.get("OMH_ROOT")
    return Path(env).resolve() if env else Path(__file__).resolve().parents[1]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value) -> None:
    """Atomic write, so a crash never leaves a half-written record."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    tmp.replace(path)


def check_slug(slug: str) -> str:
    if not SLUG.fullmatch(slug):
        raise HarnessError(f"'{slug}' is not a lowercase hyphenated slug")
    return slug


def git(root: Path, *args: str) -> str | None:
    """Output of a git command, or None when git or the repository is unavailable."""
    try:
        return subprocess.check_output(["git", "-C", str(root), *args], text=True,
                                       stderr=subprocess.DEVNULL, timeout=30).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def shared_dir(root: Path) -> Path:
    """State shared by every worktree of this repository (claims live here)."""
    common = git(root, "rev-parse", "--git-common-dir")
    if common:
        base = Path(common)
        if not base.is_absolute():
            base = root / base
        return base.resolve() / "omh"
    return root / ".omh"

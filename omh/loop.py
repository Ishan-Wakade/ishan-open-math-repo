"""Headless campaign runner: repeated Claude Code sessions on one problem.

Each session gets a fresh context, its own git worktree and one leased task.
The runner, not the agent, runs the gate after every session and stops the
moment a resolution passes. It never pushes and never merges.
"""
from __future__ import annotations

import concurrent.futures
import os
import shutil
import subprocess
import time
from pathlib import Path

from .common import HarnessError, git, stamp
from .problems import Problem, load
from . import gate

SESSION_PROMPT = """You are one session of an autonomous research campaign on the problem `{slug}`.
Follow CLAUDE.md and autoresearch.md in this repository exactly. Your session id is `{session}`.
Start with: python3 -m omh brief {slug}
Then draw one task with: python3 -m omh task pick {slug} --claim --owner {session}
Work that single task for one bounded session, keep the last quarter for verification and
the handoff, record the outcome in the ledger, commit on this branch, and stop.
Do not push, merge, or edit trusted files."""


def _worktree(root: Path, slug: str, session: str) -> Path:
    base = root.parent / f".{root.name}-worktrees"
    path = base / session
    branch = f"research/{slug}/{session}"
    base.mkdir(exist_ok=True)
    out = subprocess.run(["git", "-C", str(root), "worktree", "add", "-q", "-b", branch, str(path)],
                         capture_output=True, text=True)
    if out.returncode:
        raise HarnessError(f"could not create worktree: {out.stderr.strip()}")
    packages = root / "lean" / ".lake" / "packages"
    if packages.is_dir():  # share the multi-gigabyte Mathlib cache instead of re-downloading it
        (path / "lean" / ".lake").mkdir(parents=True, exist_ok=True)
        link = path / "lean" / ".lake" / "packages"
        if not link.exists():
            link.symlink_to(packages, target_is_directory=True)
    return path


def run_session(root: Path, slug: str, session: str, claude_bin: str, model: str | None,
                max_turns: int, timeout: int, extra: list[str]) -> dict:
    tree = _worktree(root, slug, session)
    args = [claude_bin, "-p", SESSION_PROMPT.format(slug=slug, session=session),
            "--max-turns", str(max_turns), *extra]
    if model:
        args += ["--model", model]
    log = tree / ".omh-session.log"
    start = time.monotonic()
    env = dict(os.environ, OMH_ROOT=str(tree), OMH_SESSION=session)
    with log.open("w") as out:
        try:
            rc = subprocess.run(args, cwd=tree, env=env, stdout=out, stderr=subprocess.STDOUT,
                                timeout=timeout).returncode
        except subprocess.TimeoutExpired:
            rc = 124
    result = {"session": session, "worktree": str(tree), "exit": rc,
              "seconds": round(time.monotonic() - start), "branch": f"research/{slug}/{session}",
              "commits": int(git(tree, "rev-list", "--count", f"{git(root, 'rev-parse', 'HEAD')}..HEAD") or 0)}
    problem = load(tree, slug)
    if problem.solution_file.is_file() and problem.seal() is not None:
        receipt = gate.run_gate(problem)
        result["gate"] = {"verdict": receipt["verdict"], "outcome": receipt["outcome"],
                          "errors": receipt["errors"][:3], "receipt": receipt.get("receipt_file")}
    return result


def run(root: Path, slug: str, sessions: int, parallel: int, claude_bin: str = "claude",
        model: str | None = None, max_turns: int = 200, timeout: int = 4 * 3600,
        extra: list[str] | None = None, dry_run: bool = False) -> list[dict]:
    problem: Problem = load(root, slug)
    if problem.seal() is None:
        raise HarnessError("seal the statement before starting a campaign")
    if gate.seal_problems(problem):
        raise HarnessError("seal is broken: " + "; ".join(gate.seal_problems(problem)))
    if git(root, "rev-parse", "HEAD") is None:
        raise HarnessError("campaigns need a git repository with at least one commit")
    if not dry_run and shutil.which(claude_bin) is None:
        raise HarnessError(f"'{claude_bin}' not found on PATH")
    names = [f"{stamp().lower()}-{i:02d}" for i in range(sessions)]
    if dry_run:
        return [{"session": n, "would_run": [claude_bin, "-p", "<session prompt>", "--max-turns",
                                              str(max_turns)] + (extra or [])} for n in names]
    results: list[dict] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, parallel)) as pool:
        pending = iter(names)
        live: set[concurrent.futures.Future] = set()
        solved = False
        while True:
            while not solved and len(live) < max(1, parallel):
                name = next(pending, None)
                if name is None:
                    break
                live.add(pool.submit(run_session, root, slug, name, claude_bin, model,
                                     max_turns, timeout, extra or []))
            if not live:
                break
            finished, live = concurrent.futures.wait(live, return_when=concurrent.futures.FIRST_COMPLETED)
            for f in finished:
                r = f.result()
                results.append(r)
                print(f"session {r['session']}: exit {r['exit']}, {r['commits']} commit(s), "
                      f"gate {r.get('gate', {}).get('verdict', 'not run')}", flush=True)
                if r.get("gate", {}).get("verdict") == "pass":
                    solved = True  # let running sessions finish; start no new ones
    return results

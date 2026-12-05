"""Bounded research tasks: catalogue, weighted picker and leases.

A task is one question small enough for one session. Leases (not advisory
comments) stop two parallel agents from drawing the same task; they expire, so
a crashed session never blocks work forever.
"""
from __future__ import annotations

import json
import os
import random
import time
from pathlib import Path

from .common import HarnessError, check_slug, now, read_json, shared_dir, write_json
from .problems import Problem

KINDS = ("prove", "falsify", "formalize", "audit", "literature", "compute")
OUTCOMES = ("done", "dead")
DEFAULT_TTL = 2 * 3600


def _path(problem: Problem) -> Path:
    return problem.dir / "tasks.json"


def load_tasks(problem: Problem) -> list[dict]:
    return read_json(_path(problem))["tasks"]


def _save(problem: Problem, tasks: list[dict]) -> None:
    write_json(_path(problem), {"schema": 1, "tasks": tasks})


def _find(tasks: list[dict], task_id: str) -> dict:
    for t in tasks:
        if t["id"] == task_id:
            return t
    raise HarnessError(f"unknown task '{task_id}'")


def add(problem: Problem, task_id: str, kind: str, title: str, question: str,
        first_experiment: str, stop_condition: str, changes: str, weight: float = 1.0,
        depends_on: list[str] | None = None) -> dict:
    check_slug(task_id)
    if kind not in KINDS:
        raise HarnessError(f"kind must be one of {KINDS}")
    for label, value in (("question", question), ("first experiment", first_experiment),
                         ("stop condition", stop_condition), ("what either outcome changes", changes)):
        if len(value.strip()) < 15:
            raise HarnessError(f"{label} is too vague; write a full sentence")
    if weight <= 0:
        raise HarnessError("weight must be positive")
    tasks = load_tasks(problem)
    if any(t["id"] == task_id for t in tasks):
        raise HarnessError(f"task '{task_id}' already exists")
    for dep in depends_on or []:
        _find(tasks, dep)
    task = {"id": task_id, "kind": kind, "title": title, "question": question,
            "first_experiment": first_experiment, "stop_condition": stop_condition,
            "changes": changes, "weight": weight, "depends_on": depends_on or [],
            "status": "open", "created": now()}
    tasks.append(task)
    _save(problem, tasks)
    return task


def close(problem: Problem, task_id: str, outcome: str, note: str) -> dict:
    if outcome not in OUTCOMES:
        raise HarnessError(f"outcome must be one of {OUTCOMES}")
    if len(note.strip()) < 15:
        raise HarnessError("closing note is too short; say what was established")
    tasks = load_tasks(problem)
    task = _find(tasks, task_id)
    task.update(status=outcome, closed=now(), closing_note=note)
    _save(problem, tasks)
    release(problem, task_id, force=True)
    return task


# --------------------------------------------------------------------------- leases

def _lease_path(problem: Problem, task_id: str) -> Path:
    return shared_dir(problem.root) / "claims" / problem.slug / f"{task_id}.json"


def lease(problem: Problem, task_id: str) -> dict | None:
    """The live lease on a task, or None. Expired leases are removed."""
    path = _lease_path(problem, task_id)
    try:
        record = read_json(path)
    except (OSError, json.JSONDecodeError):
        return None
    if record.get("expires", 0) <= time.time():
        path.unlink(missing_ok=True)
        return None
    return record


def claim(problem: Problem, task_id: str, owner: str, role: str = "producer",
          ttl: int = DEFAULT_TTL) -> dict:
    task = _find(load_tasks(problem), task_id)
    if task["status"] != "open":
        raise HarnessError(f"task '{task_id}' is {task['status']}")
    current = lease(problem, task_id)
    if current and current["owner"] != owner and role != "reviewer":
        raise HarnessError(f"task '{task_id}' is leased by {current['owner']} until "
                           f"{time.strftime('%H:%M:%S', time.localtime(current['expires']))}")
    path = _lease_path(problem, task_id if role != "reviewer" else f"{task_id}.review")
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {"task": task_id, "owner": owner, "role": role, "claimed": now(),
              "expires": time.time() + ttl}
    if current and current["owner"] == owner:
        write_json(path, record)  # renewal
        return record
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        other = lease(problem, path.stem)
        if other and other["owner"] != owner:
            raise HarnessError(f"task '{task_id}' was just leased by {other['owner']}") from None
        write_json(path, record)
        return record
    with os.fdopen(fd, "w") as f:
        json.dump(record, f)
    return record


def release(problem: Problem, task_id: str, owner: str | None = None, force: bool = False) -> bool:
    released = False
    for name in (task_id, f"{task_id}.review"):
        path = _lease_path(problem, name)
        try:
            record = read_json(path)
        except (OSError, json.JSONDecodeError):
            continue
        if force or record.get("owner") == owner:
            path.unlink(missing_ok=True)
            released = True
    return released


# --------------------------------------------------------------------------- picker

def available(problem: Problem) -> list[dict]:
    tasks = load_tasks(problem)
    done = {t["id"] for t in tasks if t["status"] == "done"}
    return [t for t in tasks if t["status"] == "open" and set(t["depends_on"]) <= done
            and lease(problem, t["id"]) is None]


def pick(problem: Problem, count: int = 1, seed: int | None = None) -> list[dict]:
    """Weighted draw without replacement among unleased, unblocked open tasks.

    Weights allocate attention; they are not success probabilities.
    """
    rng = random.Random(seed)
    pool = available(problem)
    chosen = []
    while pool and len(chosen) < count:
        t = rng.choices(pool, weights=[t["weight"] for t in pool])[0]
        pool.remove(t)
        chosen.append(t)
    return chosen

"""Command line: python3 -m omh <command>."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import gate, guard, ledger, loop, tasks
from .common import HarnessError, repo_root
from .problems import all_slugs, create, load


def _print(value) -> None:
    print(json.dumps(value, indent=2, sort_keys=True))


def cmd_new(a, root):
    p = create(root, a.slug, a.lean_name, a.title, a.source, a.kind)
    print(f"created problems/{p.slug}/ and lean/OpenMath/{p.lean_name}/")
    print("next: write Statement.lean and Sanity.lean, fill problem.json, get an independent "
          f"statement audit, then: python3 -m omh seal {p.slug} --auditor <who>")


def cmd_seal(a, root):
    record = gate.seal(load(root, a.slug), a.auditor, timeout=a.timeout, reseal=a.reseal)
    print(f"sealed {a.slug}: statement {record['statement_sha256'][:12]}, "
          f"tripwire clear ({record['tripwire']['checked']} one-tactic attempts failed, as they should)")


def cmd_status(a, root):
    slugs = [a.slug] if a.slug else all_slugs(root)
    rows = {s: gate.derive_status(load(root, s)) for s in slugs}
    if a.json:
        _print(rows)
        return
    for slug, row in rows.items():
        print(f"{slug:32} {row['status']:18} {row['detail']}")


def cmd_gate(a, root):
    receipt = gate.run_gate(load(root, a.slug), timeout=a.timeout, keep_failures=a.keep_failures)
    if a.json:
        _print(receipt)
    elif receipt["verdict"] == "pass":
        print(f"PASS: {a.slug} {receipt['outcome']}; axioms {receipt['axioms']}; "
              f"receipt {receipt['receipt_file']}")
    else:
        print(f"FAIL: {a.slug}")
        for e in receipt["errors"]:
            print("  - " + e)
    return 0 if receipt["verdict"] == "pass" else 1


def cmd_check(a, root):
    progress = gate.lean_progress(load(root, a.slug), timeout=a.timeout)
    _print(progress)
    return 0 if progress.get("built") and not progress.get("sorries") and not progress.get("scan") else 1


def cmd_brief(a, root):
    """Everything a fresh session needs, in one screen."""
    p = load(root, a.slug)
    status = gate.derive_status(p)
    print(f"# {p.meta['title']}  [{p.slug}]  status: {status['status']} ({status['detail']})")
    print(f"\nSource: {p.meta['source'].get('citation', '')}")
    print(f"Informal: {p.meta.get('informal_statement', '')}")
    print(f"\n## Sealed statement ({p.statement_file.relative_to(root)})\n")
    print(p.statement_file.read_text(encoding="utf-8").strip() if p.statement_file.is_file() else "(missing)")
    print("\n## Open tasks (weight, id, kind, title)")
    open_tasks = [t for t in tasks.load_tasks(p) if t["status"] == "open"]
    for t in sorted(open_tasks, key=lambda t: -t["weight"]):
        held = tasks.lease(p, t["id"])
        blocked = [d for d in t["depends_on"]
                   if d not in {x["id"] for x in tasks.load_tasks(p) if x["status"] == "done"}]
        flag = f" [leased by {held['owner']}]" if held else (f" [blocked by {blocked}]" if blocked else "")
        print(f"  {t['weight']:>4}  {t['id']}  ({t['kind']})  {t['title']}{flag}")
    if not open_tasks:
        print("  none. Propose tasks with `python3 -m omh task add` before working.")
    log = ledger.entries(p)
    failed = [e for e in log if e["outcome"] in ledger.FAILED]
    print(f"\n## Dead ends and refutations ({len(failed)}): do not repeat without a changed hypothesis")
    for e in failed[-a.history:]:
        print(f"  [{e['task']}] {e['approach']}\n      -> {e['outcome']}: {e['summary']}")
    print(f"\n## Recent attempts ({len(log)} total)")
    for e in log[-a.history:]:
        print(f"  {e['ts']} [{e['task']}] {e['outcome']}: {e['summary']}")
    state = p.dir / "STATE.md"
    if state.is_file():
        print(f"\n## {state.relative_to(root)}\n")
        print(state.read_text(encoding="utf-8").strip())


def cmd_task(a, root):
    p = load(root, a.slug)
    if a.action == "add":
        t = tasks.add(p, a.id, a.kind, a.title, a.question, a.first_experiment, a.stop_condition,
                      a.changes, a.weight, a.depends_on)
        print(f"added task {t['id']}")
    elif a.action == "list":
        _print(tasks.load_tasks(p))
    elif a.action == "pick":
        chosen = tasks.pick(p, a.count, a.seed)
        if a.claim:
            owner = a.owner or os.environ.get("OMH_SESSION") or "local"
            for t in chosen:
                tasks.claim(p, t["id"], owner, ttl=a.ttl)
        _print(chosen)
        return 0 if chosen else 1
    elif a.action == "claim":
        _print(tasks.claim(p, a.id, a.owner, a.role, a.ttl))
    elif a.action == "release":
        print("released" if tasks.release(p, a.id, a.owner, a.force) else "nothing to release")
    elif a.action == "close":
        t = tasks.close(p, a.id, a.outcome, a.note)
        print(f"task {t['id']} closed as {t['status']}")


def cmd_ledger(a, root):
    p = load(root, a.slug)
    if a.action == "add":
        e = ledger.add(p, a.task, a.approach, a.outcome, a.summary, a.evidence,
                       a.changed_hypothesis, a.session or os.environ.get("OMH_SESSION", ""))
        print(f"recorded {e['outcome']} for {e['task']}")
    elif a.action == "check":
        ledger.check_new(p, a.task, a.approach, a.changed_hypothesis)
        print("no recorded failure resembles this approach")
    elif a.action == "list":
        _print(ledger.entries(p))


def cmd_loop(a, root):
    results = loop.run(root, a.slug, a.sessions, a.parallel, a.claude_bin, a.model, a.max_turns,
                       a.timeout, a.claude_arg, a.dry_run)
    _print(results)


def cmd_hook(a, root):
    return guard.hook(root)


def cmd_ci_guard(a, root):
    changed = guard.ci_guard(root, a.base)
    for line in changed:
        print("trusted file changed: " + line)
    return 1 if changed else 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="omh", description="Open-math harness")
    ap.add_argument("--root", type=Path, default=None, help="repository root (default: this checkout)")
    sub = ap.add_subparsers(dest="command", required=True)

    s = sub.add_parser("new", help="scaffold a problem")
    s.add_argument("slug"); s.add_argument("--lean-name", required=True); s.add_argument("--title", required=True)
    s.add_argument("--source", required=True); s.add_argument("--kind", default="open", choices=["open", "demo"])
    s.set_defaults(fn=cmd_new)

    s = sub.add_parser("seal", help="freeze an audited statement")
    s.add_argument("slug"); s.add_argument("--auditor", required=True)
    s.add_argument("--reseal", action="store_true"); s.add_argument("--timeout", type=int, default=1800)
    s.set_defaults(fn=cmd_seal)

    s = sub.add_parser("status", help="status derived from receipts")
    s.add_argument("slug", nargs="?"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_status)

    s = sub.add_parser("gate", help="run the full Lean gate and write a receipt")
    s.add_argument("slug"); s.add_argument("--timeout", type=int, default=7200)
    s.add_argument("--keep-failures", action="store_true"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_gate)

    s = sub.add_parser("check", help="quick in-place build: errors and remaining sorries")
    s.add_argument("slug"); s.add_argument("--timeout", type=int, default=3600)
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("brief", help="session briefing: statement, tasks, dead ends, state")
    s.add_argument("slug"); s.add_argument("--history", type=int, default=12)
    s.set_defaults(fn=cmd_brief)

    s = sub.add_parser("task", help="task catalogue, picker and leases")
    t = s.add_subparsers(dest="action", required=True)
    x = t.add_parser("add"); x.add_argument("slug"); x.add_argument("id")
    x.add_argument("--kind", required=True, choices=tasks.KINDS); x.add_argument("--title", required=True)
    x.add_argument("--question", required=True); x.add_argument("--first-experiment", required=True)
    x.add_argument("--stop-condition", required=True)
    x.add_argument("--changes", required=True, help="what a yes and a no would each change downstream")
    x.add_argument("--weight", type=float, default=1.0); x.add_argument("--depends-on", action="append", default=[])
    x = t.add_parser("list"); x.add_argument("slug")
    x = t.add_parser("pick"); x.add_argument("slug"); x.add_argument("--count", type=int, default=1)
    x.add_argument("--seed", type=int); x.add_argument("--claim", action="store_true")
    x.add_argument("--owner"); x.add_argument("--ttl", type=int, default=tasks.DEFAULT_TTL)
    x = t.add_parser("claim"); x.add_argument("slug"); x.add_argument("id"); x.add_argument("--owner", required=True)
    x.add_argument("--role", default="producer", choices=["producer", "reviewer"])
    x.add_argument("--ttl", type=int, default=tasks.DEFAULT_TTL)
    x = t.add_parser("release"); x.add_argument("slug"); x.add_argument("id"); x.add_argument("--owner")
    x.add_argument("--force", action="store_true")
    x = t.add_parser("close"); x.add_argument("slug"); x.add_argument("id")
    x.add_argument("--outcome", required=True, choices=tasks.OUTCOMES); x.add_argument("--note", required=True)
    s.set_defaults(fn=cmd_task)

    s = sub.add_parser("ledger", help="attempt ledger")
    t = s.add_subparsers(dest="action", required=True)
    x = t.add_parser("add"); x.add_argument("slug"); x.add_argument("--task", required=True)
    x.add_argument("--approach", required=True); x.add_argument("--outcome", required=True, choices=ledger.OUTCOMES)
    x.add_argument("--summary", required=True); x.add_argument("--evidence", action="append", default=[])
    x.add_argument("--changed-hypothesis", default=""); x.add_argument("--session", default="")
    x = t.add_parser("check"); x.add_argument("slug"); x.add_argument("--task", required=True)
    x.add_argument("--approach", required=True); x.add_argument("--changed-hypothesis", default="")
    x = t.add_parser("list"); x.add_argument("slug")
    s.set_defaults(fn=cmd_ledger)

    s = sub.add_parser("loop", help="run a headless Claude Code campaign")
    s.add_argument("slug"); s.add_argument("--sessions", type=int, default=1)
    s.add_argument("--parallel", type=int, default=1); s.add_argument("--claude-bin", default="claude")
    s.add_argument("--model"); s.add_argument("--max-turns", type=int, default=200)
    s.add_argument("--timeout", type=int, default=4 * 3600)
    s.add_argument("--claude-arg", action="append", default=[], help="extra argument passed to claude")
    s.add_argument("--dry-run", action="store_true")
    s.set_defaults(fn=cmd_loop)

    s = sub.add_parser("hook-guard", help="Claude Code PreToolUse hook (reads the event on stdin)")
    s.set_defaults(fn=cmd_hook)
    s = sub.add_parser("ci-guard", help="fail when a diff touches trusted files")
    s.add_argument("--base", default="origin/main")
    s.set_defaults(fn=cmd_ci_guard)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = (args.root or repo_root()).resolve()
    try:
        return int(args.fn(args, root) or 0)
    except HarnessError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

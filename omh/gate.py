"""The Lean gate: the only thing in this repository that can call a problem solved.

A resolution counts when, in a fresh staging project built from source:

1. the sealed statement file is byte-identical to what was sealed;
2. the solution sources pass a source scan (no `sorry`, no new axioms, no
   compiler-trusting or environment-editing escape hatches, restricted imports);
3. everything compiles under the pinned toolchain and pinned Mathlib;
4. the trusted checker (`omh/lean/Gate.lean`, which never imports the solution)
   finds a theorem whose type is literally `Statement` or `¬ Statement`, and
   whose transitive axioms are only propext, Classical.choice and Quot.sound;
5. `leanchecker` replays every project module through Lean's kernel;
6. `nanoda`, an independent kernel, re-checks the theorem and its whole
   dependency cone, Mathlib included, admitting only the three axioms.

The receipt binds the verdict to the exact hashes of all of those inputs, so
status is derived from receipts and can never be asserted by hand.
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from .common import (HarnessError, git, now, read_json, sha256_file, sha256_text, stamp,
                     write_json)
from .problems import Problem

ALLOWED_AXIOMS = ["Classical.choice", "Quot.sound", "propext"]
LIBRARY_IMPORTS = ("Mathlib", "Lean", "Std", "Batteries", "Aesop", "Init", "Qq", "Plausible")
MARKER = "OMH-GATE-JSON "

# Each entry: (regex on comment- and string-stripped source, reason).
FORBIDDEN = [
    (r"\bsorry\b", "sorry"),
    (r"\badmit\b", "admit"),
    (r"\baxiom\b", "declares an axiom"),
    (r"\bnative_decide\b", "native_decide trusts the compiler"),
    (r"ofReduceBool|reduceBool|trustCompiler", "compiler-trusting axiom"),
    (r"\bunsafe\b", "unsafe code"),
    (r"implemented_by|\bextern\b|\bcsimp\b", "replaces compiled behavior"),
    (r"\brun_cmd\b|\brun_elab\b|\brun_meta\b|#eval\b", "runs code at elaboration time"),
    (r"\b(?:builtin_)?initialize\b", "runs code at import time"),
    (r"\belab(?:_rules)?\b", "custom elaborator"),
    (r"debug\.skipKernelTC", "disables kernel checking"),
]


def strip_lean(text: str) -> str:
    """Blank out comments and string literals, keeping line structure."""
    out: list[str] = []
    i, depth, n = 0, 0, len(text)
    while i < n:
        if text.startswith("/-", i):
            depth += 1
            out.append("  ")
            i += 2
        elif depth and text.startswith("-/", i):
            depth -= 1
            out.append("  ")
            i += 2
        elif depth:
            out.append("\n" if text[i] == "\n" else " ")
            i += 1
        elif text.startswith("--", i):
            end = text.find("\n", i)
            i = n if end < 0 else end
        elif text[i] == '"':
            out.append('"')
            i += 1
            while i < n and text[i] != '"':
                out.append("\n" if text[i] == "\n" else " ")
                i += 2 if text[i] == "\\" and i + 1 < n else 1
            out.append('"')
            i += 1
        else:
            out.append(text[i])
            i += 1
    if depth:
        raise HarnessError("unclosed block comment")
    return "".join(out)


def header_imports(stripped: str) -> tuple[list[str], list[str]]:
    """Imports of a Lean file and any header problems (module system, modifiers)."""
    imports, problems = [], []
    tokens = stripped.split()
    i = 0
    if tokens[:1] == ["module"]:
        problems.append("`module` header (module-system files can hide proof bodies)")
        i = 1
    if tokens[i:i + 1] == ["prelude"]:
        problems.append("`prelude` header")
        i += 1
    while i < len(tokens):
        if tokens[i] in ("public", "meta", "private"):
            problems.append(f"`{tokens[i]} import`")
            i += 1
            continue
        if tokens[i] != "import":
            break
        if tokens[i + 1:i + 2] == ["all"]:
            problems.append("`import all`")
            i += 1
        if i + 1 >= len(tokens):
            problems.append("dangling import")
            break
        imports.append(tokens[i + 1])
        i += 2
    return imports, problems


def scan_source(path: Path, allowed_modules: tuple[str, ...], allowed_exact: set[str]) -> list[str]:
    """Rule violations in one Lean source file, as readable strings."""
    try:
        stripped = strip_lean(path.read_text(encoding="utf-8"))
    except (HarnessError, UnicodeDecodeError) as exc:
        return [f"{path.name}: {exc}"]
    found = []
    imports, problems = header_imports(stripped)
    found += [f"{path.name}: {p}" for p in problems]
    for mod in imports:
        top = mod.split(".", 1)[0]
        if mod in allowed_exact or top in allowed_modules:
            continue
        found.append(f"{path.name}: import {mod} is outside the allowed set")
    for lineno, line in enumerate(stripped.splitlines(), 1):
        for pattern, reason in FORBIDDEN:
            if re.search(pattern, line):
                found.append(f"{path.name}:{lineno}: {reason}")
    return found


def module_of(problem: Problem, path: Path) -> str:
    rel = path.relative_to(problem.root / "lean").with_suffix("")
    return ".".join(rel.parts)


def solution_tree(problem: Problem) -> dict:
    files = {str(p.relative_to(problem.root / "lean")): sha256_file(p) for p in problem.solution_files()}
    return {"files": files, "tree_sha256": sha256_text(json.dumps(files, sort_keys=True))}


def scan_solution(problem: Problem) -> list[str]:
    own = {module_of(problem, p) for p in problem.solution_files()}
    own.add(problem.module + ".Statement")
    found = []
    for path in problem.solution_files():
        if path.is_symlink():
            found.append(f"{path.name}: symlinks are not allowed")
            continue
        found += scan_source(path, LIBRARY_IMPORTS, own)
    return found


def scan_trusted(problem: Problem) -> list[str]:
    found = scan_source(problem.statement_file, LIBRARY_IMPORTS, set())
    if problem.sanity_file.is_file():
        found += scan_source(problem.sanity_file, LIBRARY_IMPORTS, {problem.module + ".Statement"})
    return found


# --------------------------------------------------------------------------- staging

def toolchain(root: Path) -> str:
    return (root / "lean" / "lean-toolchain").read_text(encoding="utf-8").strip()


def _mathlib(root: Path) -> dict:
    manifest = read_json(root / "lean" / "lake-manifest.json")
    for pkg in manifest["packages"]:
        if pkg["name"] == "mathlib":
            return pkg
    raise HarnessError("lake-manifest.json does not pin mathlib")


def mathlib_rev(root: Path) -> str:
    """The exact Mathlib commit the manifest pins."""
    return _mathlib(root)["rev"]


def clean_env() -> dict:
    keep = ("PATH", "HOME", "ELAN_HOME", "TMPDIR", "LANG", "LC_ALL", "USER", "SSL_CERT_FILE")
    env = {k: v for k, v in os.environ.items() if k in keep}
    env.setdefault("LANG", "C.UTF-8")
    return env


def run(args: list[str], cwd: Path, timeout: int) -> tuple[int, str, float]:
    start = time.monotonic()
    try:
        p = subprocess.run(args, cwd=cwd, env=clean_env(), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=timeout, errors="replace")
        return p.returncode, p.stdout, round(time.monotonic() - start, 1)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode(errors="replace") if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        return 124, out + f"\n[timeout after {timeout}s]", round(time.monotonic() - start, 1)
    except FileNotFoundError:
        return 127, f"{args[0]}: not installed (install Lean with `brew install elan-init` or see README)", 0.0


def build_errors(out: str, limit: int = 3000) -> str:
    """The compiler's error lines (and what follows them), without Lake's command echo."""
    keep, on = [], False
    for line in out.splitlines():
        if line.startswith(("error:", "[timeout")):
            on = not line.startswith("error: Lean exited") and len(line) < 2000
            if on:
                keep.append(line)
        elif line.startswith(("warning:", "info:", "trace:", "✖", "⚠", "✔", "Some required", "- ")):
            on = False
        elif on:
            keep.append(line)
    text = "\n".join(keep) or out[-limit:]
    return text[:limit]


def make_stage(problem: Problem, files: list[Path]) -> Path:
    """A fresh Lake project holding only the given sources, sharing the Mathlib cache.

    Building from a clean copy means stale or hand-edited build products in the
    working tree cannot influence the verdict.
    """
    root = problem.root
    packages = root / "lean" / ".lake" / "packages"
    if not (packages / "mathlib").is_dir():
        raise HarnessError("Mathlib is not downloaded. Run: cd lean && lake exe cache get")
    stage = Path(tempfile.mkdtemp(prefix=f"omh-{problem.slug}-"))
    (stage / "lean-toolchain").write_text(toolchain(root) + "\n", encoding="utf-8")
    shutil.copy(root / "lean" / "lake-manifest.json", stage / "lake-manifest.json")
    (stage / "lakefile.toml").write_text(
        'name = "open_math"\nversion = "0.1.0"\n\n[[require]]\nname = "mathlib"\n'
        'git = "https://github.com/leanprover-community/mathlib4.git"\n'
        f'rev = "{_mathlib(root).get("inputRev") or mathlib_rev(root)}"\n\n[[lean_lib]]\nname = "OpenMath"\n', encoding="utf-8")
    (stage / ".lake").mkdir()
    (stage / ".lake" / "packages").symlink_to(packages, target_is_directory=True)
    for src in files:
        dst = stage / src.relative_to(root / "lean")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
    return stage


# --------------------------------------------------------------------------- tripwire

TRIPWIRE_TACTICS = ["trivial", "decide", "simp", "norm_num", "omega", "tauto", "aesop",
                    "intros; simp_all", "intros; positivity", "intros; linarith"]


def tripwire_source(problem: Problem) -> tuple[str, dict[int, str]]:
    """A Lean file in which every line should FAIL. A line that compiles means
    the statement (or its negation) falls to a one-line tactic, which an open
    problem never should: the formalization is almost certainly wrong."""
    ns = problem.module
    lines = ["import Mathlib", f"import {ns}.Statement", "set_option maxHeartbeats 400000"]
    index: dict[int, str] = {}
    for goal, label in ((f"{ns}.Statement", "statement"), (f"¬ {ns}.Statement", "negation")):
        for tactic in TRIPWIRE_TACTICS:
            lines.append(f"example : {goal} := by unfold {ns}.Statement; ({tactic}); done")
            index[len(lines)] = f"{label} closed by `{tactic}`"
    return "\n".join(lines) + "\n", index


def run_tripwire(problem: Problem, stage: Path, timeout: int) -> dict:
    source, index = tripwire_source(problem)
    (stage / "Tripwire.lean").write_text(source, encoding="utf-8")
    rc, out, secs = run(["lake", "env", "lean", "Tripwire.lean"], stage, timeout)
    if rc in (124, 127):
        return {"status": "error", "detail": out[-400:], "seconds": secs}
    failed = {int(m.group(1)) for m in re.finditer(r"Tripwire\.lean:(\d+):\d+: error", out)}
    tripped = [what for line, what in index.items() if line not in failed]
    return {"status": "tripped" if tripped else "clear", "tripped": tripped,
            "checked": len(index), "seconds": secs}


# --------------------------------------------------------------------------- seal

def audit_verdict(problem: Problem) -> str:
    path = problem.dir / "statement-audit.md"
    if not path.is_file():
        raise HarnessError("statement-audit.md is missing")
    text = path.read_text(encoding="utf-8")
    verdicts = re.findall(r"^Verdict:\s*(\w+)", text, re.M)
    if len(verdicts) != 1 or verdicts[0] != "FAITHFUL":
        raise HarnessError("statement-audit.md must end in exactly one line `Verdict: FAITHFUL ...`")
    if "TODO" in text:
        raise HarnessError("statement-audit.md still contains TODO items")
    return sha256_file(path)


def seal(problem: Problem, auditor: str, timeout: int = 1800, reseal: bool = False) -> dict:
    """Freeze the statement. Refuses unless it was audited, compiles, and is not trivial."""
    if problem.seal_file.exists() and not reseal:
        raise HarnessError("already sealed; a changed statement is a new problem (or pass --reseal)")
    if not auditor.strip():
        raise HarnessError("name the independent auditor with --auditor")
    if not problem.statement_file.is_file():
        raise HarnessError("Statement.lean is missing")
    meta = problem.meta
    if meta["kind"] == "open":
        prior = meta.get("prior_art", {})
        if not (prior.get("checked_at") and prior.get("venues") and prior.get("notes")):
            raise HarnessError("problem.json prior_art must record when, where and what was searched")
        if "TODO" in json.dumps(meta):
            raise HarnessError("problem.json still contains TODO fields")
    audit_sha = audit_verdict(problem)
    violations = scan_trusted(problem)
    if violations:
        raise HarnessError("statement files break the rules:\n  " + "\n  ".join(violations))
    files = [problem.statement_file] + ([problem.sanity_file] if problem.sanity_file.is_file() else [])
    stage = make_stage(problem, files)
    try:
        modules = [module_of(problem, f) for f in files]
        rc, out, _ = run(["lake", "build", *modules], stage, timeout)
        if rc:
            raise HarnessError("statement does not build:\n" + build_errors(out))
        if re.search(r"declaration uses `?'?sorry", out):
            raise HarnessError("statement or sanity file uses sorry")
        trip = run_tripwire(problem, stage, timeout)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    if trip["status"] == "tripped":
        raise HarnessError("triviality tripwire: " + "; ".join(trip["tripped"]) +
                           ". An open problem should not fall to one tactic; fix the formalization.")
    if trip["status"] != "clear":
        raise HarnessError("triviality tripwire could not run: " + trip.get("detail", ""))
    record = {
        "schema": 1, "slug": problem.slug, "sealed_at": now(), "auditor": auditor,
        "statement_sha256": sha256_file(problem.statement_file),
        "sanity_sha256": sha256_file(problem.sanity_file) if problem.sanity_file.is_file() else None,
        "audit_sha256": audit_sha, "toolchain": toolchain(problem.root),
        "mathlib_rev": mathlib_rev(problem.root), "tripwire": trip,
    }
    write_json(problem.seal_file, record)
    return record


def seal_problems(problem: Problem) -> list[str]:
    """Why the current files do not match the seal (empty when intact)."""
    record = problem.seal()
    if record is None:
        return ["not sealed"]
    out = []
    if not problem.statement_file.is_file() or sha256_file(problem.statement_file) != record["statement_sha256"]:
        out.append("Statement.lean differs from the sealed version")
    sanity = sha256_file(problem.sanity_file) if problem.sanity_file.is_file() else None
    if sanity != record.get("sanity_sha256"):
        out.append("Sanity.lean differs from the sealed version")
    if toolchain(problem.root) != record["toolchain"] or mathlib_rev(problem.root) != record["mathlib_rev"]:
        out.append("toolchain or Mathlib pin changed since sealing (reseal after re-auditing)")
    return out


# --------------------------------------------------------------------------- gate

def gate_checker(root: Path) -> Path:
    return root / "omh" / "lean" / "Gate.lean"


def run_gate(problem: Problem, timeout: int = 7200, keep_failures: bool = False) -> dict:
    root = problem.root
    receipt: dict = {
        "schema": 1, "slug": problem.slug, "verdict": "fail", "outcome": "none", "errors": [],
        "ran_at": now(), "toolchain": toolchain(root), "mathlib_rev": mathlib_rev(root),
        "gate_sha256": sha256_text(sha256_file(gate_checker(root)) + sha256_file(Path(__file__))),
        "allowed_axioms": ALLOWED_AXIOMS, "steps": {},
        "host": {"platform": platform.platform(), "ci": bool(os.environ.get("GITHUB_ACTIONS")),
                 "run_url": _run_url()},
        "git_commit": git(root, "rev-parse", "HEAD"),
        "git_dirty": bool(git(root, "status", "--porcelain", "--", "lean", "problems", "omh")),
    }

    def finish() -> dict:
        receipt["verdict"] = "fail" if receipt["errors"] else "pass"
        if receipt["verdict"] == "pass" or keep_failures:
            name = f"{stamp()}-{receipt['verdict']}.json"
            write_json(problem.dir / "receipts" / name, receipt)
            receipt["receipt_file"] = f"problems/{problem.slug}/receipts/{name}"
        return receipt

    broken = seal_problems(problem)
    if broken:
        receipt["errors"] += [f"seal: {b}" for b in broken]
        return finish()
    seal_record = problem.seal()
    receipt["statement_sha256"] = seal_record["statement_sha256"]
    receipt["seal_sha256"] = sha256_file(problem.seal_file)
    receipt["solution"] = solution_tree(problem)
    if not problem.solution_file.is_file():
        receipt["errors"].append("no Solution.lean")
        return finish()
    violations = scan_solution(problem)
    receipt["steps"]["scan"] = {"violations": violations}
    if violations:
        receipt["errors"] += [f"scan: {v}" for v in violations]
        return finish()

    solution_files = problem.solution_files()
    trusted = [problem.statement_file] + ([problem.sanity_file] if problem.sanity_file.is_file() else [])
    stage = make_stage(problem, trusted + solution_files)
    try:
        stmt_mod = problem.module + ".Statement"
        sol_mod = problem.module + ".Solution"
        modules = [module_of(problem, f) for f in trusted + solution_files]
        rc, out, secs = run(["lake", "build", *modules], stage, timeout)
        receipt["steps"]["build"] = {"exit": rc, "seconds": secs}
        if rc:
            receipt["errors"].append("build failed:\n" + build_errors(out))
            return finish()
        if re.search(r"declaration uses `?'?sorry", out):
            receipt["errors"].append("build reports a declaration using sorry")
            return finish()

        # The checker is copied from the repository, not from the stage, and never imports the solution.
        shutil.copyfile(gate_checker(root), stage / "OmhGate.lean")
        rc, out, secs = run(["lake", "env", "lean", "--run", "OmhGate.lean", stmt_mod, sol_mod,
                             f"{problem.module}.Statement", f"{problem.module}.resolution"], stage, timeout)
        lines = [ln for ln in out.splitlines() if ln.startswith(MARKER)]
        receipt["steps"]["checker"] = {"exit": rc, "seconds": secs}
        if len(lines) != 1:
            receipt["errors"].append("checker produced no verdict:\n" + out[-2000:])
            return finish()
        verdict = json.loads(lines[0][len(MARKER):])
        receipt["axioms"] = verdict["axioms"]
        receipt["outcome"] = verdict["outcome"]
        receipt["errors"] += [f"checker: {e}" for e in verdict["errors"]]
        if rc != 0 or not verdict["pass"]:
            if not verdict["errors"]:
                receipt["errors"].append(f"checker exited {rc}")
            return finish()
        if set(verdict["axioms"]) - set(ALLOWED_AXIOMS):
            receipt["errors"].append(f"axioms outside the allowed set: {verdict['axioms']}")
            return finish()

        replay = kernel_replay(stage, modules, timeout)
        receipt["steps"]["kernel_replay"] = replay
        if replay["exit"]:
            receipt["errors"].append("kernel replay (leanchecker) failed on "
                                     f"{replay.get('failed_module')}:\n{replay.get('detail', '')}")
            return finish()
        nanoda = second_kernel(stage, sol_mod, f"{problem.module}.resolution", timeout)
        receipt["steps"]["second_kernel"] = nanoda
        if nanoda["exit"]:
            receipt["errors"].append("second kernel (nanoda) did not accept the proof:\n"
                                     + nanoda.get("detail", ""))
        return finish()
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def kernel_replay(stage: Path, modules: list[str], timeout: int, retries: int = 3) -> dict:
    """Replay each project module through the kernel with `leanchecker`.

    One module per process: the tool was observed to crash intermittently
    (SIGSEGV) when given several modules at once. A crash is retried and, if it
    persists, reported as a failure. It is never counted as a pass.
    """
    total = 0.0
    crashes = 0
    for module in modules:
        for attempt in range(retries):
            rc, out, secs = run(["lake", "env", "leanchecker", module], stage, timeout)
            total += secs
            crashed = rc < 0 or rc >= 128
            if not crashed:
                break
            crashes += 1
        if rc:
            return {"exit": rc, "seconds": round(total, 1), "modules": modules, "crashes": crashes,
                    "failed_module": module, "detail": out[-2000:] or f"exit {rc} with no output"}
    return {"exit": 0, "seconds": round(total, 1), "modules": modules, "crashes": crashes}


def second_kernel(stage: Path, module: str, const: str, timeout: int) -> dict:
    """Check the resolution with nanoda, an independent kernel written in Rust.

    `leanexport` writes the theorem and its whole dependency cone (Mathlib
    included) to a file; nanoda re-checks every declaration in it, admitting
    only the three allowed axioms. A bug in Lean's own kernel would have to be
    reproduced in a separate implementation to slip through both.
    """
    export = stage / "omh-export.ndjson"
    start = time.monotonic()
    try:
        with export.open("wb") as out:
            p = subprocess.run(["lake", "env", "leanexport", module, "--", const], cwd=stage,
                               env=clean_env(), stdout=out, stderr=subprocess.PIPE, timeout=timeout)
    except (subprocess.TimeoutExpired, FileNotFoundError) as exc:
        return {"exit": 124, "detail": f"export did not complete: {exc}"}
    if p.returncode or export.stat().st_size == 0:
        return {"exit": p.returncode or 1, "detail": "export failed: " + p.stderr.decode(errors="replace")[-1500:]}
    leaf = const.rsplit(".", 1)[-1]
    if f'"str":"{leaf}"'.encode() not in export.read_bytes():
        return {"exit": 1, "detail": f"export does not mention {const}"}
    write_json(stage / "omh-nanoda.json", {
        "export_file_path": str(export), "use_stdin": False, "permitted_axioms": ALLOWED_AXIOMS,
        "unpermitted_axiom_hard_error": False, "nat_extension": True, "string_extension": True,
        "print_success_message": True})
    rc, out, _ = run(["lake", "env", "nanoda_bin", str(stage / "omh-nanoda.json")], stage, timeout)
    checked = re.search(r"Checked (\d+) declarations with no typechecker errors", out)
    result = {"exit": rc, "seconds": round(time.monotonic() - start, 1),
              "declarations": int(checked.group(1)) if checked else 0}
    if rc or not checked or result["declarations"] == 0:
        result["exit"] = rc or 1
        result["detail"] = out[-1500:]
    return result


def _run_url() -> str | None:
    env = os.environ
    if env.get("GITHUB_ACTIONS") and env.get("GITHUB_RUN_ID"):
        return f"{env.get('GITHUB_SERVER_URL')}/{env.get('GITHUB_REPOSITORY')}/actions/runs/{env['GITHUB_RUN_ID']}"
    return None


# --------------------------------------------------------------------------- status

def derive_status(problem: Problem) -> dict:
    """Status computed from files and receipts. Nothing here is hand-editable."""
    if problem.seal() is None:
        return {"status": "draft", "detail": "statement not sealed"}
    broken = seal_problems(problem)
    if broken:
        return {"status": "seal-broken", "detail": "; ".join(broken)}
    current = solution_tree(problem)["tree_sha256"]
    seal_sha = sha256_file(problem.seal_file)
    gate_sha = sha256_text(sha256_file(gate_checker(problem.root)) + sha256_file(Path(__file__)))
    best = None
    stale = 0
    rdir = problem.dir / "receipts"
    for path in sorted(rdir.glob("*-pass.json")) if rdir.is_dir() else []:
        r = read_json(path)
        ok = (r.get("verdict") == "pass" and not r.get("errors")
              and r.get("seal_sha256") == seal_sha
              and r.get("solution", {}).get("tree_sha256") == current
              and r.get("gate_sha256") == gate_sha
              and r.get("outcome") in ("proved", "disproved"))
        if not ok:
            stale += 1
            continue
        if best is None or (r["host"]["ci"] and not best["host"]["ci"]):
            best = dict(r, receipt_file=str(path.relative_to(problem.root)))
    if best is None:
        detail = "sealed, no valid receipt" + (f" ({stale} stale receipt(s) ignored)" if stale else "")
        return {"status": "open", "detail": detail}
    where = "confirmed on CI" if best["host"]["ci"] else "local receipt only; CI confirmation pending"
    return {"status": f"solved-{best['outcome']}", "detail": where, "receipt": best["receipt_file"],
            "axioms": best.get("axioms", [])}


def lean_progress(problem: Problem, timeout: int = 3600) -> dict:
    """Fast in-place build for the working loop: errors and remaining sorries."""
    files = problem.solution_files()
    if not files:
        return {"built": False, "detail": "no Solution.lean yet"}
    modules = [module_of(problem, f) for f in files]
    rc, out, secs = run(["lake", "build", *modules], problem.root / "lean", timeout)
    sorries = re.findall(r"warning: (\S+?):(\d+):\d+: declaration uses `?'?sorry", out)
    errors = re.findall(r"error: (\S+?):(\d+):(\d+): (.*)", out)
    return {"built": rc == 0, "seconds": secs, "sorries": [f"{f}:{ln}" for f, ln in sorries],
            "errors": [f"{f}:{ln}:{c}: {m}" for f, ln, c, m in errors][:40],
            "scan": scan_solution(problem), "detail": build_errors(out) if rc else ""}

/-
Trusted gate checker. Imports only `Lean`, never the solution, so nothing the
solution defines (macros, notations, instances, options) can change how this
file is parsed or run. It loads the compiled environment and inspects it.

usage: lean --run Gate.lean <StatementModule> <SolutionModule> <StatementConst> <ResolutionConst>
Prints one line `OMH-GATE-JSON {...}` and exits 0 on pass, 1 on fail.
-/
import Lean

open Lean

def allowedAxioms : List Name := [``propext, ``Classical.choice, ``Quot.sound]

/-- Every axiom reachable from `root`, by plain traversal of the environment. -/
partial def reachableAxioms (env : Environment) (root : Name) : Array Name := Id.run do
  let mut seen : NameSet := {}
  let mut stack : Array Name := #[root]
  let mut out : Array Name := #[]
  while !stack.isEmpty do
    let n := stack.back!
    stack := stack.pop
    if seen.contains n then continue
    seen := seen.insert n
    match env.find? n with
    | none => out := out.push (`_missing ++ n)
    | some ci =>
      if ci matches .axiomInfo _ then out := out.push n
      for c in ci.getUsedConstantsAsSet do
        unless seen.contains c do stack := stack.push c
  return out

def moduleOf (env : Environment) (n : Name) : Option Name :=
  (env.getModuleIdxFor? n).bind fun i => env.header.moduleNames[i.toNat]?

def jsonLine (j : Json) : IO Unit := IO.println s!"OMH-GATE-JSON {j.compress}"

unsafe def main (args : List String) : IO UInt32 := do
  let [stmtMod, solMod, stmtConst, resConst] := args.map String.toName
    | do IO.eprintln "usage: Gate <StatementModule> <SolutionModule> <StatementConst> <ResolutionConst>"; return 2
  initSearchPath (← findSysroot)
  let env ← importModules #[{ module := stmtMod }, { module := solMod }] {} (trustLevel := 0)
  let mut errors : Array String := #[]
  -- 1. The statement is a `Prop`-valued definition living in the statement module.
  match env.find? stmtConst with
  | some (.defnInfo d) =>
    unless d.type == .sort .zero do errors := errors.push s!"{stmtConst} is not of type Prop"
    unless moduleOf env stmtConst == some stmtMod do
      errors := errors.push s!"{stmtConst} is not defined in {stmtMod}"
  | some _ => errors := errors.push s!"{stmtConst} must be a plain `def ... : Prop`"
  | none => errors := errors.push s!"{stmtConst} not found"
  -- 2. The resolution is a theorem whose type is literally the statement or its negation.
  let stmt : Expr := .const stmtConst []
  let mut outcome := "none"
  match env.find? resConst with
  | some (.thmInfo t) =>
    if t.type == stmt then outcome := "proved"
    else if t.type == mkApp (.const ``Not []) stmt then outcome := "disproved"
    else errors := errors.push s!"type of {resConst} is neither `{stmtConst}` nor `¬ {stmtConst}`"
    unless t.levelParams.isEmpty do errors := errors.push s!"{resConst} must not be universe polymorphic"
  | some _ => errors := errors.push s!"{resConst} must be a `theorem`"
  | none => errors := errors.push s!"{resConst} not found"
  -- 3. Axioms: only the three standard ones, transitively.
  let axioms := (reachableAxioms env resConst).qsort (fun a b => a.toString < b.toString)
  let bad := axioms.filter (fun a => !allowedAxioms.contains a)
  unless bad.isEmpty do errors := errors.push s!"forbidden axioms: {bad}"
  -- 4. No project module may declare any axiom at all (even unused ones).
  let mut declared : Array Name := #[]
  for (n, ci) in env.constants.map₁.toList do
    if ci matches .axiomInfo _ then
      if let some m := moduleOf env n then
        if (`OpenMath).isPrefixOf m then declared := declared.push n
  unless declared.isEmpty do errors := errors.push s!"axioms declared in project modules: {declared}"
  jsonLine <| Json.mkObj [
    ("pass", errors.isEmpty), ("outcome", outcome),
    ("statement", stmtConst.toString), ("resolution", resConst.toString),
    ("axioms", toJson (axioms.map (·.toString))),
    ("errors", toJson errors)]
  return if errors.isEmpty then 0 else 1

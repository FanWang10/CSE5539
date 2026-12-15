#!/usr/bin/env python3
"""Parse rate and calibration for the newest selfbudget run — the cheap validation loop.

Usage: python -u scripts/selfbudget_parsecheck.py [--dir results/<name>]
"""
import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from grading import parse_budget_prediction  # noqa: E402


def newest(fragment="selfbudget"):
    """Newest run by directory NAME, not by mtime.

    Run directories are named <UTC timestamp>_<mode>_<model>_<dataset>, so the name orders them.
    Sorting by mtime looked equivalent and was not: a phase-2 write touches an OLDER directory's
    mtime, so the first version of this function reported the wrong run while appearing to work.
    """
    cands = [d for d in (ROOT / "results").iterdir()
             if d.is_dir() and fragment in d.name and not (d / "REJECTED.md").exists()]
    return max(cands, key=lambda d: d.name) if cands else None


ap = argparse.ArgumentParser()
ap.add_argument("--dir", default=None)
args = ap.parse_args()

d = Path(args.dir) if args.dir else newest()
if d is None:
    print("no selfbudget run")
    raise SystemExit(1)
meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
a = meta.get("args") or {}
print(f"{d.name}")
print(f"  variant={a.get('budget_prompt_variant')} placement={a.get('budget_prompt_placement')} "
      f"estimate_budget={a.get('estimate_budget')} limit={a.get('limit')}\n")

rows = [json.loads(l) for l in (d / "generations.jsonl").read_text(
    encoding="utf-8").splitlines() if l.strip()]
est = [r for r in rows if r.get("phase") == "self_estimate"]
applied = [r for r in rows if r.get("phase") == "applied"]

print(f"records: {len(rows)}  phase1={len(est)}  phase2={len(applied)}")

parsed, hows = [], {}
for r in est:
    v, how = parse_budget_prediction((r.get("content") or "") + "\n" + (r.get("reasoning") or ""))
    hows[how] = hows.get(how, 0) + 1
    if v:
        parsed.append(v)

print(f"\n=== PHASE 1: can the model state a usable budget? ===")
print(f"  parse rate : {len(parsed)}/{len(est)} = {len(parsed)/max(len(est),1):.1%}")
print(f"  outcomes   : {hows}")
if parsed:
    print(f"  predicted  : min {min(parsed):,}  median {statistics.median(parsed):,.0f}  "
          f"max {max(parsed):,}  distinct {len(set(parsed))}")

print(f"\n  {'id':>6}{'predicted':>11}{'how':>12}{'tok':>8}")
for r in est[:15]:
    v, how = parse_budget_prediction((r.get("content") or "") + "\n" + (r.get("reasoning") or ""))
    print(f"  {str(r.get('id')):>6}{str(v):>11}{how:>12}{r.get('completion_tokens') or 0:>8}")

if applied:
    n = len(applied)
    k = sum(1 for r in applied if r.get("correct"))
    print(f"\n=== PHASE 2 ===")
    print(f"  n={n}  accuracy={k/n:.1%}  "
          f"tok/q={statistics.mean(r.get('completion_tokens') or 0 for r in applied):,.0f}")
else:
    print(f"\n  phase 2 not started")

if est and not parsed:
    print(f"\n=== the model did NOT emit a budget. First content, verbatim ===")
    for r in est[:2]:
        print(f"  --- id={r.get('id')} CONTENT ---")
        print("  " + (r.get("content") or "(empty)")[:500].replace("\n", "\n  "))

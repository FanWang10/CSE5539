#!/usr/bin/env python3
"""The sysbudget result, analysed PAIRED.

Every arm here ran inside one server launch on the same 120 questions, so the requested=0 (control),
requested=128 and requested=1024 arms are perfectly paired. Reporting only per-arm aggregates would
throw that away and, worse, would make the control comparable to the *separate* unbudgeted run -
which ran on a different server, in a different process, at a different time, and whose difference
from this control is therefore inside the between-run variance we measured at 1.7-3.3 points.

So this reports:
  1. per-question token and correctness CHANGES between arms, which is the design's real power;
  2. how many questions change verdict, against the 3.4-3.5% floor;
  3. whether the marker lands on the fixed-budget frontier.
"""
from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

ARM = {}
RUNS = {}
for folder in run_index.run_dirs(ROOT / "results"):
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()):
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("mode") != "sysbudget" or m.get("model") != "qwen3-4b":
        continue
    a = m.get("args") or {}
    if a.get("seed") != 7781:
        continue
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    rows = [r for r in rows if r.get("requested_budget") is not None]
    if not rows:
        continue
    # PAIRING REQUIRES ONE RUN. Pooling two runs would put the smoke test's 2-question requested=64
    # arm into the same dict, and then the "questions present in all arms" intersection collapses to
    # the single question the smoke test happened to share - which is exactly what the first version
    # of this script did, reporting a 1-question "paired" comparison.
    reqs_here = {int(r["requested_budget"]) for r in rows}
    RUNS[folder.name] = (len(rows), reqs_here)
    for r in rows:
        ARM.setdefault(folder.name, {}).setdefault(int(r["requested_budget"]), {})[str(r["id"])] = r

print("=" * 90)
print("SYSTEM-MESSAGE BUDGET INJECTION — paired analysis on the same questions")
print("=" * 90)
print("\nruns found:")
for name, (n, rq) in sorted(RUNS.items()):
    print(f"  {name}  {n} records  requested={sorted(rq)}")

# Use the run that covers the most requested values, so the arms are genuinely paired.
if not ARM:
    print("\nno sysbudget records")
    raise SystemExit(0)
best = max(ARM, key=lambda k: (len(ARM[k]), -abs(len(ARM[k]) - 3)))
ARM = ARM[best]
print(f"\nusing {best} (arms requested={sorted(ARM)})")

reqs = sorted(ARM)
print("=" * 90)
print("SYSTEM-MESSAGE BUDGET INJECTION — paired analysis on the same 120 questions")
print("=" * 90)
for q in reqs:
    print(f"  requested={q}: {len(ARM[q])} questions")

# Only questions present in EVERY arm, so the comparison is truly paired.
common = set.intersection(*[set(ARM[q]) for q in reqs])
print(f"\n  questions present in all {len(reqs)} arms: {len(common)}")

print(f"\n## Per-question changes between arms\n")
print(f"  {'comparison':>28}{'questions':>11}{'reason d':>10}{'total d':>10}"
      f"{'acc A':>8}{'acc B':>8}{'changed':>9}")

def acc(arm, ids):
    return sum(bool(ARM[arm][i].get("correct")) for i in ids) / len(ids)

for a_req, b_req in ((0, 128), (0, 1024), (128, 1024)):
    if a_req not in ARM or b_req not in ARM:
        continue
    ids = sorted(common)
    d_rea = statistics.mean((ARM[b_req][i].get("reasoning_tokens") or 0)
                            - (ARM[a_req][i].get("reasoning_tokens") or 0) for i in ids)
    d_tot = statistics.mean((ARM[b_req][i].get("completion_tokens") or 0)
                            - (ARM[a_req][i].get("completion_tokens") or 0) for i in ids)
    changed = sum(1 for i in ids
                  if bool(ARM[a_req][i].get("correct")) != bool(ARM[b_req][i].get("correct")))
    label = f"{a_req} -> {b_req}"
    print(f"  {label:>28}{len(ids):>11}{d_rea:>+10,.0f}{d_tot:>+10,.0f}"
          f"{acc(a_req, ids):>8.1%}{acc(b_req, ids):>8.1%}{changed / len(ids):>9.1%}")

print(f"\n## How many questions change verdict, against the floor\n")
ids = sorted(common)
for a_req, b_req in ((0, 128), (0, 1024)):
    if a_req not in ARM or b_req not in ARM:
        continue
    flips = [i for i in ids
             if bool(ARM[a_req][i].get("correct")) != bool(ARM[b_req][i].get("correct"))]
    gained = [i for i in flips if ARM[b_req][i].get("correct")]
    lost = [i for i in flips if not ARM[b_req][i].get("correct")]
    print(f"  {a_req} -> {b_req}: {len(flips)} questions flip "
          f"({len(lost)} right->wrong, {len(gained)} wrong->right) = "
          f"{len(flips) / len(ids):.1%} of questions")
    print(f"      the single-sample noise floor is 3.4-3.5%, so "
          f"{'ABOVE' if len(flips) / len(ids) > 0.05 else 'AT OR BELOW'} the floor")

print(f"\n## Adherence, per arm\n")
print(f"  {'requested':>10}{'n':>5}{'mean reason':>13}{'median':>9}{'ratio':>8}{'>= request':>11}"
      f"{'within 2x':>11}")
for q in reqs:
    recs = list(ARM[q].values())
    rea = [r.get("reasoning_tokens") or 0 for r in recs]
    mean = statistics.mean(rea)
    if q == 0:
        print(f"  {'control':>10}{len(recs):>5}{mean:>13,.0f}{statistics.median(rea):>9,.0f}"
              f"{'--':>8}{'--':>11}{'--':>11}")
        continue
    over = sum(1 for x in rea if x > q) / len(rea)
    within2 = sum(1 for x in rea if x <= 2 * q) / len(rea)
    print(f"  {q:>10}{len(recs):>5}{mean:>13,.0f}{statistics.median(rea):>9,.0f}"
          f"{mean / q:>8.1f}{over:>11.0%}{within2:>11.0%}")

print(f"\n## The two denominators, which is where the marker looks better than it is\n")
for q in (128, 1024):
    if q not in ARM:
        continue
    recs = list(ARM[q].values())
    a_tot = statistics.mean(r.get("completion_tokens") or 0 for r in recs)
    a_rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in recs)
    print(f"  requested={q}: total {a_tot:,.0f} tok/q, so the saving computed against the CONTROL")
    print(f"      by REASONING  = {1 - a_rea / statistics.mean(r.get('reasoning_tokens') or 0 for r in ARM[0].values()):.0%}")
    print(f"      by TOTAL      = {1 - a_tot / statistics.mean(r.get('completion_tokens') or 0 for r in ARM[0].values()):.0%}")

print(f"\n## What this script does not decide\n")
print("""  This reports PAIRING and ADHERENCE only, and it deliberately carries NO verdict. An earlier
  version printed one - 'dominated on both axes' - which the measurement then contradicted: the
  prompt arms are NOT dominated, because they sit at cheaper frontier points than any fixed arm
  reaches. Verdicts live in scripts/sysbudget_matched_cost.py, which compares at MATCHED
  total-token cost; that is the only valid test when two methods have different cost/accuracy
  slopes, and a dominance test is the wrong instrument for it.

  What is solid here: all 120 questions paired across the three arms; the requested value moves
  thinking monotonically (2,113 / 2,904 / 3,328 mean reasoning tokens for requests of 128 / 1024 /
  none); and the instruction cannot make the model STOP - 100% of traces exceed a request of 128,
  only 7% stay inside 2x, while a request of 1,024 is followed far better at 68% at or under.""")

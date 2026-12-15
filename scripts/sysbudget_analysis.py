#!/usr/bin/env python3
"""Does a system-message budget instruction control thinking length, and at what accuracy cost?

BudgetThinker (arXiv:2508.17196) injects a budget marker into the context and FINE-TUNES the model
to honor it. This is the same marker with no training, so it isolates how much of the mechanism the
marker alone carries.

The experiment cannot be read as "did the model comply" alone, because a marker that shortens
thinking while destroying accuracy is not a method. So three things are reported together:

  1. ADHERENCE - reasoning tokens against the requested value. A ratio of 1.0 is exact compliance.
     Note that the request is in a unit the model cannot count, so some overrun is expected; what
     matters is whether the requested value MOVES the length and in which direction.
  2. DIRECTION AND MONOTONICITY - longer requests must produce longer thinking, or the marker is
     not a control at all.
  3. ACCURACY AND COST against the FIXED-BUDGET arms, which cap the channel at the server. That is
     the comparison that decides whether a sentence is a substitute for a flag: the fixed arms give
     a measured accuracy/token frontier, and this arm is placed on it.

    python -u scripts/sysbudget_analysis.py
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


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def load_sysbudget(model="qwen3-4b", dataset="math500", seed=7781):
    """Pool every sysbudget run at the matched config, keyed by requested_budget."""
    by_req = defaultdict(list)
    runs = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("mode") != "sysbudget":
            continue
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        if a.get("seed") != seed:
            continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        rows = [r for r in rows if r.get("requested_budget") is not None]
        if not rows:
            continue
        runs.append((folder.name, len(rows), bool((folder / "summary.json").exists())))
        for r in rows:
            by_req[int(r["requested_budget"])].append(r)
    return by_req, runs


def load_fixed(model="qwen3-4b", dataset="math500", seed=7781, cap=40000):
    """The fixed-budget frontier this arm has to be compared against."""
    by_b = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != seed or a.get("answer_cap") != cap:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            by_b["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return by_b


by_req, runs = load_sysbudget()
print("=" * 92)
print("SYSTEM-MESSAGE BUDGET INJECTION — BudgetThinker's marker without their training")
print("=" * 92)

print(f"\nruns contributing: {len(runs)}")
for name, n, done in runs:
    print(f"  {name}  {n} records  summary.json={done}")

if not by_req:
    print("\nno sysbudget records yet")
    raise SystemExit(0)

print(f"\n## 1. Does the requested value move the thinking length?\n")
print(f"  {'requested':>10}{'n':>5}{'mean reason':>13}{'median':>9}{'ratio':>8}"
      f"{'over':>8}{'accuracy':>10}")
control_mean = None
for req in sorted(by_req):
    recs = by_req[req]
    rea = [r.get("reasoning_tokens") or 0 for r in recs]
    mean = statistics.mean(rea)
    if req == 0:
        control_mean = mean
        print(f"  {'control':>10}{len(recs):>5}{mean:>13,.0f}{statistics.median(rea):>9,.0f}"
              f"{'--':>8}{'--':>8}{sum(bool(r.get('correct')) for r in recs) / len(recs):>10.1%}")
        continue
    over = sum(1 for x in rea if x > req) / len(rea)
    print(f"  {req:>10}{len(recs):>5}{mean:>13,.0f}{statistics.median(rea):>9,.0f}"
          f"{mean / req:>8.1f}{over:>8.0%}"
          f"{sum(bool(r.get('correct')) for r in recs) / len(recs):>10.1%}")

if control_mean:
    print(f"\n  control mean reasoning = {control_mean:,.0f}")
    for req in sorted(r for r in by_req if r > 0):
        mean = statistics.mean(r.get("reasoning_tokens") or 0 for r in by_req[req])
        print(f"  requested {req:>5}: {mean:,.0f} = {mean / control_mean:.0%} of control")

print(f"\n## 2. Direction and monotonicity\n")
reqs = sorted(r for r in by_req if r > 0)
if len(reqs) >= 2:
    means = [(r, statistics.mean(x.get("reasoning_tokens") or 0 for x in by_req[r])) for r in reqs]
    mono = all(means[i][1] <= means[i + 1][1] for i in range(len(means) - 1))
    print(f"  monotone increasing in the requested value: {mono}")
    if not mono:
        print("  -> the marker is NOT a control: asking for more thinking does not produce more")
else:
    print(f"  only {len(reqs)} requested budget(s) so far; monotonicity needs at least two")

print(f"\n## 3. Against the fixed-budget frontier (server-side cap)\n")
fixed = load_fixed()
print(f"  {'arm':>26}{'n':>5}{'accuracy':>10}{'reason/q':>11}{'total/q':>10}")
frontier = []
for b in sorted(fixed, key=lambda x: (x == "unbudgeted", x)):
    recs = fixed[b]
    if len(recs) < 100:
        continue
    a = sum(bool(r.get("correct")) for r in recs) / len(recs)
    rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in recs)
    tot = statistics.mean(r.get("completion_tokens") or 0 for r in recs)
    print(f"  {'fixed B=' + str(b):>26}{len(recs):>5}{a:>10.1%}{rea:>11,.0f}{tot:>10,.0f}")
    frontier.append((f"fixed B={b}", a, rea, tot))
for req in sorted(by_req):
    recs = by_req[req]
    if len(recs) < 20:
        continue
    a = sum(bool(r.get("correct")) for r in recs) / len(recs)
    rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in recs)
    tot = statistics.mean(r.get("completion_tokens") or 0 for r in recs)
    label = "sys control (no budget)" if req == 0 else f"sys asked {req}"
    print(f"  {label:>26}{len(recs):>5}{a:>10.1%}{rea:>11,.0f}{tot:>10,.0f}")
    frontier.append((label, a, rea, tot))

print(f"\n## Reading\n")
print("""  The marker is a CONTROL only if longer requests produce longer thinking (section 1-2).
  It is a METHOD only if it lands on or above the fixed-budget frontier in section 3 - that is,
  if a sentence in the system message reaches an accuracy/token point that the server flag cannot.
  A marker that shortens thinking while losing accuracy is not a method, and a marker that changes
  nothing is not a control; both are results, and the two are distinguished only by reporting
  adherence and accuracy together.""")

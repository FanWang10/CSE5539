#!/usr/bin/env python3
"""Everything the project has measured, in one place, for a final review.

Prints each result with its sample size, its interval where one applies, and where it lives - so
the consolidation is checkable rather than asserted. Reads only completed runs.

    python -u scripts/inventory.py
"""

from __future__ import annotations

import json
import math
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
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


runs = []
for folder in run_index.run_dirs(ROOT / "results"):
    mp = folder / "metadata.json"
    if not mp.exists() or not (folder / "summary.json").exists():
        continue
    try:
        meta = json.loads(mp.read_text(encoding="utf-8"))
        summ = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
    except Exception:
        continue
    runs.append((folder.name, meta, summ))

print("=" * 100)
print(f"PROJECT INVENTORY — {len(runs)} completed runs")
print("=" * 100)

by_dataset = defaultdict(list)
for name, meta, summ in runs:
    by_dataset[(meta.get("dataset"), meta.get("model"))].append((name, meta, summ))

print(f"\n## Runs by model and dataset\n")
print(f"  {'model':<20}{'dataset':<16}{'mode':<12}{'n':>6}{'accuracy':>10}{'tok/q':>10}  seed/cap")
for (dataset, model), group in sorted(by_dataset.items(), key=lambda kv: str(kv[0])):
    for name, meta, summ in group:
        o = summ.get("overall") or {}
        a = meta.get("args") or {}
        print(f"  {str(model):<20}{str(dataset):<16}{str(meta.get('mode')):<12}"
              f"{o.get('n', 0):>6}{o.get('accuracy', 0):>10.1%}"
              f"{o.get('mean_completion_tokens', 0):>10,.0f}  "
              f"{a.get('seed')}/{a.get('answer_cap')}")

print(f"\n## The headline result, per model, at matched seed 7781 / cap 40000\n")
print(f"  {'model':<20}{'budget':>8}{'n':>5}{'accuracy':>10}{'95% interval':>20}{'tok/q':>10}")
for (dataset, model), group in sorted(by_dataset.items(), key=lambda kv: str(kv[0])):
    if dataset != "math500":
        continue
    arms = {}
    for name, meta, summ in group:
        a = meta.get("args") or {}
        if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
            continue
        rows = [json.loads(l) for l in (ROOT / "results" / name / "generations.jsonl")
                .read_text(encoding="utf-8").splitlines() if l.strip()]
        for r in rows:
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            arms.setdefault("unbudgeted" if b in (-1, None) else int(b), []).append(r)
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        recs = arms[b]
        if len(recs) < 20:
            continue
        n = len(recs)
        k = sum(bool(r.get("correct")) for r in recs)
        p, lo, hi = wilson(k, n)
        tok = statistics.mean(r.get("completion_tokens") or 0 for r in recs)
        print(f"  {str(model):<20}{str(b):>8}{n:>5}{p:>10.1%}   [{lo:>5.1%}, {hi:>5.1%}]"
              f"{tok:>10,.0f}")
    print()

print("=" * 100)
print("Every row above is a completed run with a summary.json. Runs without one are in progress")
print("and deliberately excluded, so nothing partial is reported as a result.")
print("=" * 100)

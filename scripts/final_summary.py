#!/usr/bin/env python3
"""Final summary table for the completed large-n sweep.

Reports every arm with a Wilson interval, grouped by model/dataset, and flags which comparisons
are actually resolvable at their sample size. Written because the headline numbers changed
materially between n=30 and n=120 and the table has to make that visible rather than present a
single confident-looking figure.

    python -u scripts/final_summary.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

PUBLISHED = {("r1-distill-7b", "math500"): 92.8, ("r1-distill-7b", "aime2024"): 55.5,
             ("r1-distill-1.5b", "math500"): 83.9}
LABEL = {"r1-distill-7b": "R1-Distill-7B Q4_K_M", "r1-distill-7b-q6k": "R1-Distill-7B Q6_K",
         "r1-distill-1.5b": "R1-Distill-1.5B Q4_K_M"}


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def collect(model, dataset, min_n=20):
    """{arm label: list of (correct, tokens)}, dropping arms too small to read.

    min_n exists because superseded sweeps left a few 2-4 item arms behind, and a 2-item arm
    reporting 100% at the top of a sorted table is worse than useless - it looks like a result.
    """
    arms = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if not (folder / "summary.json").exists():
            continue
        cap = (m.get("args") or {}).get("answer_cap")
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            base = "unbudgeted" if b in (-1, None) else f"B={b}"
            arms.setdefault((base, cap), []).append(
                (bool(r["correct"]), r.get("completion_tokens") or 0))
    return {k: v for k, v in arms.items() if len(v) >= min_n}


print("=== FINAL RESULTS: large-n sweep ===\n")
for model, dataset in (("r1-distill-7b", "math500"), ("r1-distill-7b-q6k", "math500"),
                       ("r1-distill-7b", "aime2024")):
    arms = collect(model, dataset)
    if not arms:
        continue
    print(f"--- {LABEL[model]} on {dataset} "
          f"(published pass@1 {PUBLISHED.get((model, dataset), 'n/a')}) ---")
    print(f"  {'arm':<12}{'n':>5}{'accuracy':>10}{'95% interval':>20}{'tok/query':>11}{'cap':>7}")
    rows = []
    for (base, cap), vals in arms.items():
        n = len(vals)
        k = sum(1 for c, _ in vals if c)
        p, lo, hi = wilson(k, n)
        tok = statistics.mean(t for _, t in vals)
        rows.append((base, cap, n, p, lo, hi, tok))
    for base, cap, n, p, lo, hi, tok in sorted(rows, key=lambda r: r[6]):
        capflag = "" if cap == 40000 else str(cap)
        print(f"  {base:<12}{n:>5}{p:>10.1%}   [{lo:>5.1%}, {hi:>5.1%}]{tok:>11,.0f}{capflag:>7}")
    # Resolvable difference?
    big = [r for r in rows if r[2] >= 100]
    if len(big) >= 2:
        accs = [r[3] for r in big]
        print(f"  -> spread across n>=100 arms: {min(accs):.1%} to {max(accs):.1%} "
              f"({(max(accs) - min(accs)) * 100:.1f} points)")
        cheapest = min(big, key=lambda r: r[6])
        dearest = max(big, key=lambda r: r[6])
        print(f"  -> cheapest {cheapest[0]} at {cheapest[6]:,.0f} tok/q, "
              f"dearest {dearest[0]} at {dearest[6]:,.0f} tok/q "
              f"= {dearest[6] / cheapest[6]:.2f}x cost")
        print(f"  -> accuracy difference between those two: "
              f"{(dearest[3] - cheapest[3]) * 100:+.1f} points")
    print()

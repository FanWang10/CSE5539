#!/usr/bin/env python3
"""The last cheap test: is a VARIANCE-based budget objective worth building?

Two facts we own and nobody else does:

  1. the single-sample noise floor is LENGTH-DEPENDENT - 0.6% on the shorter half of our questions
     against 6.2% on the longer half;
  2. accuracy is flat across a 4-7x cost range while the answer-channel share moves from ~95% to
     ~10%.

Together they suggest an objective nobody optimises: **among budgets that hold accuracy, prefer the
one whose per-question trace length is most reproducible**, because a policy is only as trustworthy as
its measurement stability. Minimising MEAN cost is what every budget paper does; minimising the
VARIANCE of cost at fixed accuracy is a different target, and `docs/findings/what_to_build.md`'s control rule
failed partly because it optimised the mean.

This tests whether such a budget exists and whether it is distinguishable from the accuracy-optimal
one. If a budget has the same accuracy but a materially lower length spread, the objective has content.
If spread tracks the mean monotonically, the objective collapses into "use the cheapest budget" and
there is nothing to build.

    python -u scripts/variance_objective.py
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


def collect(model, dataset="math500", seed=7781, cap=40000):
    arms = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists() or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            arms["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return arms


def length_stats(rows):
    """Per-question generation length, which is what a budget policy actually sets."""
    by_q = defaultdict(float)
    for r in rows:
        by_q[str(r["id"])] += r.get("completion_tokens") or 0
    lens = list(by_q.values())
    mean = statistics.mean(lens)
    sd = statistics.pstdev(lens)
    # Coefficient of variation: scale-free, so arms at different means can be compared.
    return mean, sd, (sd / mean if mean else 0.0), sd / math.sqrt(len(lens))


print("=" * 78)
print("IS THERE A REPRODUCIBILITY-OPTIMAL BUDGET?  (existing data, no GPU)")
print("=" * 78)
print()
print("  cv = coefficient of variation of per-question generation length")
print("  se = standard error of the mean length (what an accuracy comparison rides on)")
print()

for model, label in (("r1-distill-7b", "R1-Distill-7B Q4"), ("r1-distill-7b-q6k", "R1-Distill-7B Q6"),
                     ("qwen3-4b", "Qwen3-4B")):
    arms = collect(model)
    if len(arms) < 3:
        continue
    print(f"  {label}")
    print(f"    {'budget':>11}{'n':>5}{'accuracy':>10}{'mean tok':>10}{'sd':>9}{'cv':>7}{'se':>8}")
    pts = []
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        rows = arms[b]
        if len(rows) < 20:
            continue
        a = sum(bool(r.get("correct")) for r in rows) / len(rows)
        mean, sd, cv, se = length_stats(rows)
        pts.append((b, a, mean, sd, cv, se))
        print(f"    {str(b):>11}{len(rows):>5}{a:>10.1%}{mean:>10,.0f}{sd:>9,.0f}{cv:>7.2f}{se:>8,.0f}")
    # Does cv fall as the mean rises (i.e. is cv just the mean in disguise)?
    means = [p[2] for p in pts]
    cvs = [p[4] for p in pts]
    if len(pts) >= 3:
        n = len(pts)
        mx, my = statistics.mean(means), statistics.mean(cvs)
        num = sum((a - mx) * (b - my) for a, b in zip(means, cvs))
        den = math.sqrt(sum((a - mx) ** 2 for a in means) * sum((b - my) ** 2 for b in cvs))
        r = num / den if den else 0.0
        print(f"    -> corr(mean length, cv) = {r:+.3f}")
        accs = [p[1] for p in pts]
        best = max(pts, key=lambda p: p[1])
        tied = [p for p in pts if p[1] >= best[1] - 0.03]
        if len(tied) >= 2:
            lowest_cv = min(tied, key=lambda p: p[4])
            cheapest = min(tied, key=lambda p: p[2])
            print(f"    -> within 3 points of best accuracy ({best[1]:.1%}), {len(tied)} budgets qualify")
            print(f"       cheapest by mean : B={cheapest[0]}  mean {cheapest[2]:,.0f}  cv {cheapest[4]:.2f}")
            print(f"       lowest cv        : B={lowest_cv[0]}  mean {lowest_cv[2]:,.0f}  "
                  f"cv {lowest_cv[4]:.2f}")
            if lowest_cv[0] != cheapest[0]:
                print(f"       -> they DIFFER, so the objective has content")
            else:
                print(f"       -> the same budget wins both, so the objective collapses")
    print()

print("## Reading\n")
print("  If cv is essentially a function of the mean (strong positive correlation), then 'most")
print("  reproducible at fixed accuracy' is the same as 'cheapest at fixed accuracy' and there is no")
print("  new objective. If cv varies independently - a longer arm that is nonetheless more stable -")
print("  then there IS a reproducibility objective distinct from the cost frontier, and it is built")
print("  on the one measurement nobody else has (the length-dependent noise floor).")

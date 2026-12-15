#!/usr/bin/env python3
"""Power analysis: which of our comparisons can actually support a claim?

The literature survey flagged that n=30 makes a 7-point effect sub-significant, and that the
canonical budget-forcing paper's own MATH500 gain may be two questions. Both are checkable
arithmetic, and getting them right decides which of our results we are allowed to headline.

Runs the numbers for our own arms and for the published comparison the survey highlighted, so the
power of each claim is visible next to the claim.

    python -u scripts/power_check.py
"""

from __future__ import annotations

import math
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402
import json  # noqa: E402


def wilson(k, n, z=1.96):
    """Wilson interval: correct for small n and p near 0 or 1, unlike the CLT interval.

    The survey cites Bowyer et al. (arXiv:2503.01747) that CLT error bars on small specialised
    benchmarks usually UNDERSTATE uncertainty, so the conservative interval is the right default.
    """
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, centre - half), min(1.0, centre + half)


def two_proportion_p(k1, n1, k2, n2):
    """Two-sided z-test for a difference in proportions (unpaired, for reference only)."""
    if n1 == 0 or n2 == 0:
        return 1.0
    p1, p2 = k1 / n1, k2 / n2
    p = (k1 + k2) / (n1 + n2)
    se = math.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
    if se == 0:
        return 1.0
    z = abs(p1 - p2) / se
    return 2 * (1 - 0.5 * (1 + math.erf(z / math.sqrt(2))))


def arm(model, dataset, mode, budget=None):
    """(correct, n) for one recorded arm."""
    hits = total = 0
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") != mode:
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            if budget is not None and r.get("budget") != budget:
                continue
            total += 1
            hits += bool(r.get("correct"))
    return hits, total


print("=== power of our own claims ===\n")
COMPARISONS = [
    ("MATH500 B=256 vs unbudgeted", ("r1-distill-7b", "math500", "fixed", 256),
     ("r1-distill-7b", "math500", "greedy", None)),
    ("MATH500 B=768 vs unbudgeted", ("r1-distill-7b", "math500", "fixed", 768),
     ("r1-distill-7b", "math500", "greedy", None)),
    ("Q6_K unbudgeted vs Q4_K_M unbudgeted", ("r1-distill-7b-q6k", "math500", "greedy", None),
     ("r1-distill-7b", "math500", "greedy", None)),
    ("AIME B=1024 vs unbudgeted", ("r1-distill-7b", "aime2024", "fixed", 1024),
     ("r1-distill-7b", "aime2024", "greedy", None)),
]

for label, a, b in COMPARISONS:
    k1, n1 = arm(*a)
    k2, n2 = arm(*b)
    if not n1 or not n2:
        continue
    p1, lo1, hi1 = wilson(k1, n1)
    p2, lo2, hi2 = wilson(k2, n2)
    p = two_proportion_p(k1, n1, k2, n2)
    delta = (p1 - p2) * 100
    print(f"{label}")
    print(f"  arm A: {k1}/{n1} = {p1:.1%}  Wilson [{lo1:.1%}, {hi1:.1%}]")
    print(f"  arm B: {k2}/{n2} = {p2:.1%}  Wilson [{lo2:.1%}, {hi2:.1%}]")
    print(f"  difference {delta:+.1f} pp   unpaired p = {p:.3f}   "
          f"{'SIGNIFICANT' if p < 0.05 else 'NOT significant'}")
    print(f"  questions responsible for the difference: "
          f"{abs(k1 / n1 * max(n1, n2) - k2 / n2 * max(n1, n2)):.1f}")
    print()

print("=== the published comparison the survey flagged ===\n")
# s1 (Muennighoff et al.) Table 1, MATH500: with budget forcing 93.0, without 92.6.
# Survey's arithmetic: that is about two questions out of 500.
with_bf, without_bf, n = 93.0, 92.6, 500
k1, k2 = round(with_bf / 100 * n), round(without_bf / 100 * n)
p = two_proportion_p(k1, n, k2, n)
print(f"  s1-32B MATH500 with budget forcing {with_bf}% vs without {without_bf}%  (n={n})")
print(f"  that is {k1} vs {k2} questions: a {k1 - k2}-question difference")
print(f"  unpaired p = {p:.3f}  -> {'significant' if p < 0.05 else 'NOT significant'}")
print()
print("  The canonical budget-forcing paper's own MATH500 gain is two questions and is not")
print("  statistically distinguishable from zero. Its AIME24 gain (50.0 -> 56.7, n=30) is also")
print(f"  two questions: p = {two_proportion_p(round(0.567*30), 30, round(0.5*30), 30):.3f}.")
print("  Cite this as framing: budget forcing is demonstrated by CONTROL and SLOPE, not by a")
print("  significant accuracy gain, which is the same claim shape available to us.")

print("\n=== what this means for which result we can headline ===")
print("  Well powered : comparisons on n=90-150 pooled single-trace arms, and the MATH500")
print("                 budget sweep where the arms share the same 30 questions and can be")
print("                 compared PAIRED rather than as two independent proportions.")
print("  Underpowered : any single AIME comparison at n=30. A 7-point effect there is roughly")
print("                 two questions. Report AIME as inconclusive, or pool multiple years.")
print("  The unpaired tests above are the CONSERVATIVE reading; a paired test over the same")
print("  questions is more sensitive, and scripts/precision_pairs.py reports those counts.")

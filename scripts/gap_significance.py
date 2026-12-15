"""Is the MATH500 gap statistically real, or sampling noise from small n?

At n=30 a single-trace accuracy has a wide binomial interval, so a 12.8-point shortfall against
a published number might be explainable by sample size alone. The fixed-budget runs give a much
larger pooled sample than any one arm, which is the honest way to test it.

    python -u scripts/gap_significance.py
"""
import collections
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, "scripts")

PUBLISHED = {"math500": 92.8, "aime2024": 55.5}
MODEL = "r1-distill-7b"


def pooled(dataset):
    rows = []
    for f in Path("results").glob(f"*_{MODEL}_{dataset}"):
        path = f / "generations.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive") or r.get("error"):
                continue
            rows.append(r)
    return rows


def interval(successes, n, z=1.96):
    p = successes / n
    se = (p * (1 - p) / n) ** 0.5
    return p, se, (max(0.0, p - z * se), min(1.0, p + z * se))


print(f"=== {MODEL}: is the gap against the published number real? ===\n")
for dataset in ("math500", "aime2024"):
    rows = pooled(dataset)
    if not rows:
        print(f"{dataset}: no records")
        continue
    n = len(rows)
    k = sum(bool(r["correct"]) for r in rows)
    p, se, (lo, hi) = interval(k, n)
    published = PUBLISHED[dataset] / 100
    inside = lo <= published <= hi
    print(f"{dataset}")
    print(f"  pooled n (single trace, all budgets): {n}")
    print(f"  accuracy          : {p:.1%}   ({k} correct)")
    print(f"  standard error    : {se:.1%}")
    print(f"  95% interval      : [{lo:.1%}, {hi:.1%}]")
    print(f"  published         : {published:.1%}")
    print(f"  gap               : {p - published:+.1%}")
    print(f"  published inside the interval? {'YES - gap is within sampling noise' if inside else 'NO - gap exceeds sampling noise'}")
    by_level = collections.defaultdict(list)
    for r in rows:
        if r.get("level") is not None:
            by_level[r["level"]].append(bool(r["correct"]))
    if by_level:
        print("  by level:")
        for level in sorted(by_level):
            v = by_level[level]
            print(f"    L{level}: {statistics.mean(v):>6.1%}  ({len(v) - sum(v)}/{len(v)} failed)")
    print()

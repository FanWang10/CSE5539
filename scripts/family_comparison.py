#!/usr/bin/env python3
"""Cross-family comparison at matched seed: does the flat curve generalise past one model family?

Restricted to seed 7781 so every arm sees the SAME questions and the comparison is paired. Mixing
seeds silently compares different item sets, which is the mistake that made an earlier precision
table read differently at n=30 and n=120.

Reports, per model and budget: accuracy with a Wilson interval, tokens per query, and the answer
channel's share of output - the last one because that share is the project's central mechanism and
it is worth checking whether a second family shows it too.

    python -u scripts/family_comparison.py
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

SEED = 7781
LABEL = {
    "r1-distill-7b": "R1-Distill-7B Q4",
    "r1-distill-7b-q6k": "R1-Distill-7B Q6",
    "qwen3-4b": "Qwen3-4B",
    "r1-distill-1.5b": "R1-Distill-1.5B",
}


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def collect(model, dataset, seed=SEED):
    """{budget label: {qid: (correct, reasoning, answer, total)}} for one model/dataset at a seed."""
    arms = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        args = m.get("args") or {}
        if seed is not None and args.get("seed") != seed:
            continue
        # Never mix answer-cap regimes: a binding cap changes both accuracy and token counts.
        if args.get("answer_cap") != 40000:
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            label = "unbudgeted" if b in (-1, None) else int(b)
            arms.setdefault(label, {})[str(r["id"])] = (
                bool(r["correct"]), r.get("reasoning_tokens") or 0,
                r.get("content_tokens") or 0, r.get("completion_tokens") or 0)
    return arms


def main():
    for dataset in ("math500", "aime_combined"):
        models = [k for k in LABEL if collect(k, dataset)]
        if not models:
            continue
        print(f"\n===== {dataset} at seed {SEED} "
              f"(answer cap 40000, so token counts are comparable) =====\n")
        print(f"  {'model':<20}{'budget':>11}{'n':>5}{'accuracy':>10}{'95% interval':>18}"
              f"{'reason/q':>10}{'answer/q':>10}{'total/q':>9}{'ans share':>11}")
        for model in models:
            arms = collect(model, dataset)
            # Only budgets with a decent sample, so a 2-record arm cannot top the table.
            for budget in sorted(arms, key=lambda b: (b == "unbudgeted", b)):
                q = arms[budget]
                n = len(q)
                if n < 20:
                    continue
                k = sum(1 for v in q.values() if v[0])
                p, lo, hi = wilson(k, n)
                reason = statistics.mean(v[1] for v in q.values())
                answer = statistics.mean(v[2] for v in q.values())
                total = statistics.mean(v[3] for v in q.values())
                share = answer / total if total else 0
                print(f"  {LABEL[model]:<20}{str(budget):>11}{n:>5}{p:>10.1%}"
                      f"   [{lo:>5.1%}, {hi:>5.1%}]{reason:>10,.0f}{answer:>10,.0f}"
                      f"{total:>9,.0f}{share:>11.0%}")
            print()

        print(f"  === does accuracy move across budgets, per model? ===")
        for model in models:
            arms = collect(model, dataset)
            pts = []
            for budget in sorted(arms, key=lambda b: (b == "unbudgeted", b)):
                q = arms[budget]
                if len(q) < 20:
                    continue
                pts.append((budget, sum(1 for v in q.values() if v[0]) / len(q),
                            statistics.mean(v[3] for v in q.values())))
            if len(pts) < 2:
                print(f"    {LABEL[model]:<20} only {len(pts)} readable arm(s)")
                continue
            accs = [p for _, p, _ in pts]
            toks = [t for _, _, t in pts]
            spread = (max(accs) - min(accs)) * 100
            print(f"    {LABEL[model]:<20} accuracy {min(accs):.1%}-{max(accs):.1%} "
                  f"(spread {spread:.1f} points) over {max(toks) / min(toks):.2f}x cost")
        print()
        print("  reading: a small accuracy spread over a large cost ratio, replicated across")
        print("  model families, is the claim. A family whose accuracy tracks its budget would")
        print("  refute it, and the intervals are printed so overlapping arms are visible.")


if __name__ == "__main__":
    main()

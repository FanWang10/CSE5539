#!/usr/bin/env python3
"""AIME at n=120: the first properly powered look at the hard set.

AIME at n=30 was the project's weakest evidence - a 7-point effect is two questions and the
interval is ~33 points wide. This reports the n=120 arms and, importantly, breaks the result down
by AIME year, because the combined set mixes aime2024 with the 2022-23 validation split and they
are not equally hard.

    python -u scripts/aime_n120.py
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

PUBLISHED_7B = 55.5


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def main():
    print(f"=== AIME at n=120, r1-distill-7b Q4_K_M (published pass@1 {PUBLISHED_7B}) ===\n")
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("dataset") != "aime_combined":
            continue
        if not (folder / "summary.json").exists():
            print(f"  {folder.name}: incomplete, skipped")
            continue
        rows = [json.loads(l) for l in
                (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines()
                if l.strip()]
        if not rows:
            continue
        budget = rows[0].get("budget")
        label = "unbudgeted" if budget in (-1, None) else f"B={budget}"
        n = len(rows)
        k = sum(bool(r["correct"]) for r in rows)
        p, lo, hi = wilson(k, n)
        reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in rows)
        answer = statistics.mean(r.get("content_tokens") or 0 for r in rows)
        total = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
        capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
        cut = sum(1 for r in rows if r.get("finish_reason") == "length")
        print(f"  {label:<12} n={n:<4} {p:>6.1%} [{lo:>5.1%}, {hi:>5.1%}]  "
              f"reason={reason:>7,.0f} answer={answer:>7,.0f} total={total:>8,.0f}  "
              f"cap={capped}/{n} cut={cut}/{n}")

        # The combined set mixes years of different difficulty, so report the split.
        by_split = {}
        for r in rows:
            split = str(r.get("id", "")).split(":")[0] or "unknown"
            by_split.setdefault(split, []).append(r)
        if len(by_split) > 1:
            print(f"    by source split (the two are NOT equally hard):")
            for split, group in sorted(by_split.items()):
                kk = sum(bool(r["correct"]) for r in group)
                pp, ll, hh = wilson(kk, len(group))
                print(f"      {split:<16} n={len(group):<4} {pp:>6.1%} "
                      f"[{ll:>5.1%}, {hh:>5.1%}]")
        print()

    # Budgets can share a directory (run_experiment.py --mode fixed writes its whole grid into
    # one), so a pooled row would silently average two different policies. Report per budget.
    print("=== per budget, pooled across runs that share a directory ===")
    pooled = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("dataset") != "aime_combined":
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
            pooled.setdefault(m.get("model"), {}).setdefault(label, []).append(r)
    for model in sorted(pooled):
        print(f"  {model}")
        for label in sorted(pooled[model], key=lambda x: (x == "unbudgeted", x)):
            rows = pooled[model][label]
            n = len(rows)
            k = sum(bool(r["correct"]) for r in rows)
            p, lo, hi = wilson(k, n)
            reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in rows)
            answer = statistics.mean(r.get("content_tokens") or 0 for r in rows)
            total = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
            capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
            cut = sum(1 for r in rows if r.get("finish_reason") == "length")
            print(f"    {str(label):>11} n={n:<4} {p:>6.1%} [{lo:>5.1%}, {hi:>5.1%}]  "
                  f"reason={reason:>7,.0f} answer={answer:>7,.0f} total={total:>8,.0f}  "
                  f"cap={capped}/{n}")
            if label == "unbudgeted" and p:
                pass
        print()

    print("=== what the n=120 sample buys ===")
    print("  At n=30 a 7-point effect on AIME is about two questions. At n=120 the same effect")
    print("  is roughly eight, and the interval narrows from ~33 points to about half that.")
    print("  Note the published 55.5% was measured on AIME 2024 alone, so the comparison is only")
    print("  clean against the aime2024 subset - the 2022-23 split is a different difficulty.")


if __name__ == "__main__":
    main()

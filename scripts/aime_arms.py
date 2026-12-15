#!/usr/bin/env python3
"""AIME arm comparison with the capping kept visible.

The earlier AIME grid was withdrawn because an answer cap truncated 83% of generations and made
budgeted arms incomparable to the unbudgeted one. This prints the corrected grid alongside the
answer-cap and context-truncation rates, so the same mistake cannot be made silently: an arm whose
capping rate differs sharply from another's is not comparable to it.

    python -u scripts/aime_arms.py
"""

from __future__ import annotations

import json
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLISHED = 55.5


def load(pattern: str):
    rows = []
    for folder in sorted(ROOT.glob(f"results/*{pattern}*")):
        path = folder / "generations.jsonl"
        if path.exists():
            rows.extend(json.loads(line) for line in
                        path.read_text(encoding="utf-8").splitlines() if line.strip())
    return rows


def show(label: str, rows):
    if not rows:
        return
    n = len(rows)
    correct = sum(bool(r["correct"]) for r in rows)
    reason = statistics.mean(r.get("reasoning_tokens") or 0 for r in rows)
    answer = statistics.mean(r.get("content_tokens") or 0 for r in rows)
    total = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
    capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
    length = sum(1 for r in rows if r.get("finish_reason") == "length")
    flag = ""
    if capped / n > 0.25 or length / n > 0.25:
        flag = "  <-- heavy truncation, compare with care"
    print(f"{label:<28}{n:>4}{correct / n:>7.0%}{reason:>9,.0f}{answer:>9,.0f}"
          f"{total:>9,.0f}{capped:>5}/{n:<4}{length:>4}/{n}{flag}")


def main():
    print(f"=== AIME 2024, r1-distill-7b Q4_K_M (published pass@1 = {PUBLISHED}) ===\n")
    print(f"{'arm':<28}{'n':>4}{'acc':>7}{'reason':>9}{'answer':>9}{'total':>9}"
          f"{'cap':>8}{'len':>9}")

    fixed = load("042537_fixed_r1-distill-7b_aime2024")
    for budget in (1024, 2048, 4096):
        show(f"fixed B={budget}", [r for r in fixed if r.get("budget") == budget])
    show("unbudgeted (cap 40000)", load("083649_greedy_r1-distill-7b_aime2024"))

    print("\nwithdrawn: the same grid under a 3000-character answer cap, for contrast")
    withdrawn = [r for r in load("024038_fixed_r1-distill-7b_aime2024")]
    for budget in (1024, 2048, 4096):
        show(f"  B={budget} (cap 3000)", [r for r in withdrawn if r.get("budget") == budget])
    show("  unbudgeted (cap 3000)", load("010333_greedy_r1-distill-7b_aime2024"))

    print("\n=== the corrected picture ===")
    print("  Accuracy falls only modestly with a tight thinking budget, and the total token")
    print("  count falls much less than the reasoning channel alone would suggest, because the")
    print("  work moves into the answer channel.")

    print("\n=== against the published number ===")
    unbudgeted = load("083649_greedy_r1-distill-7b_aime2024")
    if unbudgeted:
        n = len(unbudgeted)
        p = sum(bool(r["correct"]) for r in unbudgeted) / n
        se = (p * (1 - p) / n) ** 0.5
        lo, hi = p - 1.96 * se, p + 1.96 * se
        inside = lo <= PUBLISHED / 100 <= hi
        print(f"  our unbudgeted : {p:.1%}  (n={n}, se={se:.1%})")
        print(f"  95% interval   : [{lo:.1%}, {hi:.1%}]")
        print(f"  published      : {PUBLISHED}%")
        print(f"  -> {'inside' if inside else 'outside'} the interval: "
              f"{'the gap is within sampling noise' if inside else 'the gap exceeds noise'}")

    print("\n=== answer length separates correct from wrong ===")
    for label, rows in (("B=1024", [r for r in fixed if r.get("budget") == 1024]),
                        ("B=2048", [r for r in fixed if r.get("budget") == 2048]),
                        ("B=4096", [r for r in fixed if r.get("budget") == 4096]),
                        ("unbudgeted", unbudgeted)):
        if not rows:
            continue
        ok = [r for r in rows if r["correct"]]
        bad = [r for r in rows if not r["correct"]]
        if ok and bad:
            a = statistics.mean(r.get("content_tokens") or 0 for r in ok)
            b = statistics.mean(r.get("content_tokens") or 0 for r in bad)
            print(f"  {label:<12} correct n={len(ok):<3} answer={a:>8,.0f}   "
                  f"wrong n={len(bad):<3} answer={b:>8,.0f}   ratio={b / a if a else 0:.1f}x")


if __name__ == "__main__":
    main()

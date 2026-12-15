#!/usr/bin/env python3
"""Where do the savings actually come from, and could a classifier beat a fixed budget?

Two questions the proposal depends on, both answerable from recorded data:

1. When the thinking budget is cut, what happens to the TOTAL generation? If the answer channel
   absorbs the work, the saving is much smaller than the reasoning-channel reduction suggests
   (docs/findings/answer_relocation.md), and the headline number has to be the total.

2. Could a per-question classifier do better than the single cheapest fixed budget? That needs
   headroom to exist first: if two budgets cost different amounts and their accuracies are
   indistinguishable, then routing between them cannot gain accuracy - only spend more. This
   computes the headroom explicitly, per budget pair, using paired per-question outcomes.

    python -u scripts/saving_decomposition.py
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


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def collect(model, dataset, min_n=20):
    """{(budget, cap): {question_id: (correct, reasoning, answer, total)}}"""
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
            key = ("unbudgeted" if b in (-1, None) else b, cap)
            arms.setdefault(key, {})[str(r["id"])] = (
                bool(r["correct"]), r.get("reasoning_tokens") or 0,
                r.get("content_tokens") or 0, r.get("completion_tokens") or 0)
    return {k: v for k, v in arms.items() if len(v) >= min_n}


def main():
    model = "r1-distill-7b"
    print("=== 1. where do the savings come from? ===")
    print("(thinking budget vs total generation, MATH500)\n")
    arms = collect(model, "math500")
    # Only compare within one answer-cap regime.
    rows = []
    for (budget, cap), q in arms.items():
        if cap != 40000:
            continue
        n = len(q)
        acc = sum(1 for v in q.values() if v[0]) / n
        reason = statistics.mean(v[1] for v in q.values())
        answer = statistics.mean(v[2] for v in q.values())
        total = statistics.mean(v[3] for v in q.values())
        rows.append((budget, n, acc, reason, answer, total))
    if not rows:
        print("  no cap-40000 arms")
        return
    base = [r for r in rows if r[0] == "unbudgeted"]
    base_total = base[0][5] if base else max(r[5] for r in rows)
    print(f"  {'budget':>11}{'n':>5}{'acc':>8}{'reasoning':>11}{'answer':>9}"
          f"{'total':>9}{'vs unbudg':>11}{'reason cut':>12}")
    for budget, n, acc, reason, answer, total in sorted(
            rows, key=lambda r: (r[0] == "unbudgeted", r[5])):
        vs = total / base_total if base_total else 0
        reason_cut = 1 - reason / (base[0][3] if base else reason)
        print(f"  {str(budget):>11}{n:>5}{acc:>8.1%}{reason:>11,.0f}{answer:>9,.0f}"
              f"{total:>9,.0f}{vs:>10.0%}{reason_cut:>12.0%}")

    print("\n  reading: compare the last two columns. If the reasoning channel falls far more")
    print("  than the total does, the difference moved into the answer channel rather than")
    print("  being removed - the saving is real but smaller than the budget change suggests.")

    print("\n=== 2. is there headroom for a per-question classifier? ===")
    print("(paired over questions answered at both budgets)\n")
    grid = sorted([r for r in rows if isinstance(r[0], int)], key=lambda r: r[0])
    print(f"  {'pair':>16}{'cheaper acc':>14}{'dearer acc':>13}{'diff':>8}"
          f"{'only-dearer-solves':>20}{'only-cheaper-solves':>21}")
    for i in range(len(grid)):
        for j in range(i + 1, len(grid)):
            b1, n1, a1, _, _, t1 = grid[i]
            b2, n2, a2, _, _, t2 = grid[j]
            q1 = arms[(b1, 40000)]
            q2 = arms[(b2, 40000)]
            shared = set(q1) & set(q2)
            if len(shared) < 20:
                continue
            only_dear = [s for s in shared if not q1[s][0] and q2[s][0]]
            only_cheap = [s for s in shared if q1[s][0] and not q2[s][0]]
            diff = a2 - a1
            print(f"  B={b1} vs B={b2:<5}{a1:>13.1%}{a2:>13.1%}{diff * 100:>+7.1f}p"
                  f"{len(only_dear):>20}{len(only_cheap):>21}")

    print("\n  reading: 'only-dearer-solves' is the accuracy a PERFECT classifier could recover")
    print("  by sending just those questions to the dearer budget. If it is 1-2 questions, no")
    print("  classifier - however good - can pay for itself, because the upside is that small")
    print("  and the classifier itself costs tokens.")

    # What would a two-band policy actually cost?
    print("\n=== 3. what a two-band policy would cost, with a FREE perfect classifier ===")
    for cheap, dear in ((128, 768), (256, 768), (128, 512)):
        if (cheap, 40000) not in arms or (dear, 40000) not in arms:
            continue
        qc, qd = arms[(cheap, 40000)], arms[(dear, 40000)]
        shared = sorted(set(qc) & set(qd))
        if len(shared) < 20:
            continue
        # Perfect routing: use cheap where it works, dearer only where it is needed.
        correct = cost = 0
        both_budgets = 0
        for s in shared:
            c_ok, _, _, c_tot = qc[s]
            d_ok, _, _, d_tot = qd[s]
            if c_ok:
                correct += 1
                cost += c_tot
            elif d_ok:
                correct += 1
                cost += d_tot
            else:
                cost += d_tot
            both_budgets += 1
        n = len(shared)
        acc = correct / n
        avg = cost / n
        # Compare against using the dearer budget for everyone.
        dear_acc = sum(1 for s in shared if qd[s][0]) / n
        dear_cost = statistics.mean(qd[s][3] for s in shared)
        cheap_acc = sum(1 for s in shared if qc[s][0]) / n
        cheap_cost = statistics.mean(qc[s][3] for s in shared)
        print(f"  route B={cheap}/{dear}: {acc:.1%} at {avg:,.0f} tok/q")
        print(f"    vs always B={dear}:     {dear_acc:.1%} at {dear_cost:,.0f}")
        print(f"    vs always B={cheap}:    {cheap_acc:.1%} at {cheap_cost:,.0f}")
        if avg <= cheap_cost * 1.02:
            print(f"    -> routing costs about the same as always-cheap, so check the accuracy")
        else:
            print(f"    -> routing costs {avg / cheap_cost:.2f}x always-cheap for "
                  f"{(acc - cheap_acc) * 100:+.1f} accuracy points")
        print()


if __name__ == "__main__":
    main()

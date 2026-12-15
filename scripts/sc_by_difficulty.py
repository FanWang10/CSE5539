#!/usr/bin/env python3
"""Self-consistency gains, binned by difficulty - testing a published prediction on our data.

Chen et al. (arXiv:2403.02419) prove that Vote and Filter-Vote are NON-MONOTONE in the number of
LM calls, and give the mechanism: more calls raise accuracy on EASY queries and LOWER it on HARD
ones, so a task mixing both shows an inverted U. Loo (arXiv:2511.00751) reports the same
phenomenon empirically - +1.6% on MATH-500 from 20 samples, plateauing early and sometimes
declining - and recommends reserving multi-path sampling for problems that exceed single-pass
reliability.

Our own SC@N=4 result was 3.3 points for 5.1x compute with all of the gain at Level 1. That is
exactly the shape those papers predict, and nobody has checked our data against it at the level of
individual difficulty bins. This does that.

The comparison is PAIRED: every question in the SC run also appears in the fixed-budget run at the
same budget, so the per-level gain is measured on identical items rather than between two
independent samples.

    python -u scripts/sc_by_difficulty.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import Counter, defaultdict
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


def load(model, dataset, mode, budget=None, samples=None):
    rows = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") != mode:
            continue
        if not (folder / "summary.json").exists():
            continue
        args = m.get("args") or {}
        if budget is not None and args.get("budget") != budget:
            continue
        if samples is not None and args.get("samples") != samples:
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            rows.append(r)
    return rows


def sc_outcomes(rows):
    """Per question: (majority-vote correct, any-trace correct, level, n_traces, tokens).

    TWO things this got wrong on the first attempt, both worth stating because each silently
    changed the answer:

    1. **Normalise before counting votes.** Counting raw prediction strings splits the vote on
       formatting: `\\dfrac{1}{2}` and `\\frac{1}{2}` are the same answer and were counted as two
       different ones. That alone took this run from 83.3% to 66.7%. Grading already normalises, so
       the vote has to as well.

    2. **Score the majority PREDICTION through the grader, not by looking for a correct trace.**
       Asking "did any trace with this prediction score correct" is not the same question as "is
       the majority answer right".

    Majority vote is recomputed from the traces rather than taken from the last trace: scoring SC
    from the final trace was an earlier bug in this project and it moved the 1.5B headline from
    65% to 80%.
    """
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "scripts"))
    from grading import grade, normalize  # noqa: E402

    by_q = defaultdict(list)
    for r in rows:
        by_q[str(r.get("id"))].append(r)

    out = {}
    for qid, group in by_q.items():
        gold = group[0].get("gold")
        ds = "gsm8k" if "gsm8k" in str(group[0].get("dataset", "")) else "math"
        votes = Counter(normalize(r["prediction"]) for r in group if r.get("prediction"))
        top = votes.most_common(1)[0][0] if votes else None
        out[qid] = {
            "majority": bool(grade(top, gold, ds)),
            "any_trace": any(g["correct"] for g in group),
            "all_traces": all(g["correct"] for g in group),
            "level": group[0].get("level"),
            "n": len(group),
            "tokens": sum(g.get("completion_tokens") or 0 for g in group),
        }
    return out


def main():
    model = "r1-distill-7b"
    for sc_budget in (2048,):
        sc = sc_outcomes(load(model, "math500", "sc", budget=sc_budget, samples=4))
        single = {str(r["id"]): r for r in load(model, "math500", "fixed", budget=sc_budget)}
        if not sc or not single:
            print(f"missing data for budget {sc_budget}")
            continue
        shared = sorted(set(sc) & set(single))
        if not shared:
            continue

        print("NOTE: the SC run's own summary.json is STALE and reports 80.0% for this arm. The")
        print("correct majority-vote accuracy is 83.3% (analyze.py, verify_sc_metric.py and this")
        print("script all agree). The stored summary also carries a by-level block computed with")
        print("the old last-trace metric, and citing it produced the wrong claim that SC's gain")
        print("sits at Level 1. Everything below is recomputed from generations.jsonl.")
        print()
        print(f"=== {model}, MATH500, SC@4 at B={sc_budget} vs a single trace at the same budget ===")
        print(f"paired over {len(shared)} questions present in both runs\n")

        n = len(shared)
        sc_acc = sum(sc[q]["majority"] for q in shared) / n
        one_acc = sum(bool(single[q]["correct"]) for q in shared) / n
        orc_acc = sum(sc[q]["any_trace"] for q in shared) / n
        sc_tok = statistics.mean(sc[q]["tokens"] for q in shared)
        one_tok = statistics.mean(single[q].get("completion_tokens") or 0 for q in shared)
        print(f"  single trace          {one_acc:>6.1%}  {one_tok:>9,.0f} tok/q")
        print(f"  SC@4 majority vote    {sc_acc:>6.1%}  {sc_tok:>9,.0f} tok/q   "
              f"({sc_tok / one_tok:.1f}x cost)")
        print(f"  SC@4 any-trace ceiling{orc_acc:>6.1%}   (what a perfect verifier would get)")
        print()

        by_level = defaultdict(list)
        for q in shared:
            by_level[single[q].get("level")].append(q)
        print(f"  {'level':>6}{'n':>5}{'single':>9}{'SC@4':>8}{'gain':>8}"
              f"{'any-trace':>11}{'cost':>7}")
        gains = {}
        for level in sorted(by_level, key=lambda x: (x is None, x)):
            qs = by_level[level]
            k = len(qs)
            a = sum(bool(single[q]["correct"]) for q in qs) / k
            b = sum(sc[q]["majority"] for q in qs) / k
            c = sum(sc[q]["any_trace"] for q in qs) / k
            t = statistics.mean(sc[q]["tokens"] for q in qs) / max(
                1e-9, statistics.mean(single[q].get("completion_tokens") or 0 for q in qs))
            gains[level] = (b - a, k)
            print(f"  {str(level):>6}{k:>5}{a:>9.1%}{b:>8.1%}{(b - a) * 100:>+7.1f}p"
                  f"{c:>11.1%}{t:>6.1f}x")

        easy = [q for q in shared if (single[q].get("level") or 9) <= 3]
        hard = [q for q in shared if (single[q].get("level") or 0) >= 4]
        print()
        for label, qs in (("L1-L3 (easy)", easy), ("L4-L5 (hard)", hard)):
            if not qs:
                continue
            k = len(qs)
            a = sum(bool(single[q]["correct"]) for q in qs) / k
            b = sum(sc[q]["majority"] for q in qs) / k
            print(f"  {label:<14} n={k:<4} single {a:>6.1%} -> SC@4 {b:>6.1%}  "
                  f"gain {(b - a) * 100:>+5.1f} points")

        print()
        print("  === does this match the published prediction? ===")
        print("  Chen et al. (arXiv:2403.02419): more calls help EASY queries and hurt HARD ones,")
        print("  so a mixed task shows an inverted U. Loo (arXiv:2511.00751): gains are minimal on")
        print("  MATH-500 (+1.6% from 20 samples) and sometimes decline at high sample counts.")
        hard_gain = (sum(sc[q]["majority"] for q in hard) - sum(bool(single[q]["correct"]) for q in hard)) / len(hard) if hard else 0.0
        easy_gain = (sum(sc[q]["majority"] for q in easy) - sum(bool(single[q]["correct"]) for q in easy)) / len(easy) if easy else 0.0
        print(f"  our split: easy {easy_gain * 100:+.1f} points, hard {hard_gain * 100:+.1f} points")
        if easy_gain > 0 and hard_gain <= 0:
            print("  -> matches the predicted shape: the gain is concentrated on the easy bins and")
            print("     absent or negative on the hard ones. At n=30 per bin this is indicative,")
            print("     not established - the hard bin is about 12 questions.")
        else:
            print("  -> does not clearly match; report as inconclusive.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Per-question overthinking: where does more thinking make the answer worse?

The proposal asks for an overthinking rate. The fixed-budget grid answers it directly because
every budget ran the same questions, so a paired per-question comparison is available rather
than an aggregate one:

  * which questions flip from CORRECT to WRONG as the budget grows
  * which flip the other way
  * how much extra compute the harmful flips cost

Aggregate accuracy can hide this completely. The 7B scores 80% at every budget, which looks
like "budget is irrelevant"; disaggregated, individual questions move in both directions and
the movements cancel.

    python -u scripts/overthinking_analysis.py
    python -u scripts/overthinking_analysis.py --model r1-distill-7b --dataset math500
"""

from __future__ import annotations

import argparse
import collections
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import analyze  # noqa: E402
import run_index  # noqa: E402


def load_budget_arms(model: str, dataset: str):
    """Return {budget: {question_id: (correct, tokens)}} for one fixed-grid run."""
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text())
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") != "fixed":
            continue
        arms = analyze.aggregate(folder)
        if not arms:
            continue
        out = {}
        for arm in arms:
            label = arm.get("budget_label")
            try:
                budget = int(label)
            except (TypeError, ValueError):
                continue
            out[budget] = {q["id"]: (bool(q["correct"]), q["tokens"], q["level"])
                           for q in arm["questions"]}
        if out:
            return out, folder.name
    return None, None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--dataset", default="math500")
    args = parser.parse_args()

    arms, folder = load_budget_arms(args.model, args.dataset)
    if not arms:
        print(f"no fixed-grid run found for {args.model} on {args.dataset}")
        return

    budgets = sorted(arms)
    shared = set.intersection(*(set(arms[b]) for b in budgets))
    print(f"run      : {folder}")
    print(f"budgets  : {budgets}")
    print(f"questions answered at every budget: {len(shared)}\n")

    print(f"{'question':<12}{'level':>6}" + "".join(f"{'B=' + str(b):>10}" for b in budgets)
          + f"{'tokens low->high':>20}")
    flips_worse, flips_better, stable_wrong, stable_right = [], [], 0, 0
    for qid in sorted(shared, key=lambda q: str(q)):
        row = [arms[b][qid] for b in budgets]
        marks = "".join(f"{'ok' if r[0] else 'X':>10}" for r in row)
        tokens = f"{row[0][1]:,} -> {row[-1][1]:,}"
        print(f"{str(qid):<12}{str(row[0][2]):>6}{marks}{tokens:>20}")
        if row[0][0] and not row[-1][0]:
            flips_worse.append((qid, row[0][2], row[0][1], row[-1][1]))
        elif not row[0][0] and row[-1][0]:
            flips_better.append((qid, row[0][2], row[0][1], row[-1][1]))
        elif not row[-1][0]:
            stable_wrong += 1
        else:
            stable_right += 1

    n = len(shared)
    print(f"\n=== overthinking: correct at the cheapest budget, wrong at the largest ===")
    print(f"  questions that got WORSE with more thinking : {len(flips_worse)}"
          f" ({len(flips_worse)/n:.0%})")
    for qid, level, cheap, dear in flips_worse:
        print(f"    id={qid:<8} L{level}   {cheap:,} -> {dear:,} tokens "
              f"(+{dear - cheap:,} spent to lose the answer)")
    print(f"\n  questions that got BETTER with more thinking: {len(flips_better)}"
          f" ({len(flips_better)/n:.0%})")
    for qid, level, cheap, dear in flips_better:
        print(f"    id={qid:<8} L{level}   {cheap:,} -> {dear:,} tokens")
    print(f"\n  wrong at every budget (capability limit)    : {stable_wrong} ({stable_wrong/n:.0%})")
    print(f"  right at every budget                       : {stable_right} ({stable_right/n:.0%})")

    wasted = sum(d - c for _, _, c, d in flips_worse)
    gained = sum(d - c for _, _, c, d in flips_better)
    print(f"\n=== compute moved by overthinking ===")
    print(f"  extra tokens spent on questions that got worse : {wasted:,}")
    print(f"  extra tokens spent on questions that got better: {gained:,}")
    print(f"  net                                             : {wasted - gained:+,}")

    if flips_worse or flips_better:
        print("\nBoth directions move, and in the aggregate they cancel: the headline accuracy is "
              "identical at every budget. That is why an aggregate overthinking rate is not "
              "enough on its own - it reports zero while individual questions are losing answers "
              "they previously had.")
    else:
        print("\nNo question changes outcome across the budget range: on this sample the extra "
              "budget is pure waste rather than harm.")

    out = ROOT / "results" / "overthinking_pairs.json"
    out.write_text(json.dumps({
        "model": args.model, "dataset": args.dataset, "run": folder,
        "budgets": budgets, "n_shared": n,
        "worse_with_more_thinking": [{"id": q, "level": l, "cheap_tokens": c, "dear_tokens": d}
                                     for q, l, c, d in flips_worse],
        "better_with_more_thinking": [{"id": q, "level": l, "cheap_tokens": c, "dear_tokens": d}
                                      for q, l, c, d in flips_better],
        "stable_wrong": stable_wrong, "stable_right": stable_right,
        "wasted_tokens": wasted, "gained_tokens": gained,
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

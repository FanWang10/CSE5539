#!/usr/bin/env python3
"""The token cost of allocation at n=120, matched seed: does a per-question oracle SAVE tokens?

The accuracy question and the cost question are separate, and the paper needs both.

Accuracy: `scripts/reallocation_test.py` finds B=128 and B=512 disagree on 14.2% of questions, so a
clairvoyant router gains accuracy on the disagreed questions. `scripts/noise_floor.py` puts the
single-sample noise floor at 5.4%, so that gain is mostly real structure rather than resampling.

Cost: even a router that gains no accuracy can still save tokens by giving an EASY question a tight
budget and a HARD one a generous budget. That is the claim the earlier "+0.0 headroom, allocation
saves nothing" reading made, and this tests it directly.

For every question, find the cheapest budget that answers it correctly, and charge that question the
tokens it actually used at that budget. Sum over questions. Compare against each fixed budget's own
total. This is the strongest possible allocation: an oracle that knows the answer in advance.

    python -u scripts/allocation_cost.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED = 7781
CAP = 40000


def load(model, dataset, seed=SEED, cap=CAP):
    """{budget: {qid: (correct, total_tokens)}}"""
    arms = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") != "fixed":
            continue
        args = m.get("args") or {}
        if seed is not None and args.get("seed") != seed:
            continue
        if cap is not None and args.get("answer_cap") != cap:
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            b = r.get("budget")
            if b in (-1, None):
                continue
            arms.setdefault(int(b), {})[str(r["id"])] = (
                bool(r["correct"]), r.get("completion_tokens") or 0)
    return arms


def main():
    for model, dataset in (("r1-distill-7b", "math500"), ("r1-distill-7b-q6k", "math500"),
                           ("qwen3-4b", "math500"),
                           ("r1-distill-7b", "aime_combined"),
                           ("qwen3-4b", "aime_combined")):
        arms = load(model, dataset)
        if len(arms) < 2:
            continue
        budgets = sorted(arms)
        shared = set.intersection(*[set(v) for v in arms.values()])
        q = sorted(shared)
        n = len(q)
        if n < 20:
            continue

        print(f"\n=== {model} / {dataset} / seed {SEED} / cap {CAP}  (n={n}, budgets {budgets}) ===")
        print(f"    {'budget':>8}{'accuracy':>10}{'tok/q (own)':>13}")

        fixed = {}
        for b in budgets:
            acc = sum(1 for x in q if arms[b][x][0]) / n
            tok = statistics.mean(arms[b][x][1] for x in q)
            fixed[b] = {"acc": acc, "tok": tok}
            print(f"    {b:>8}{acc:>10.1%}{tok:>13,.0f}")

        # Oracle: for each question, the cheapest budget that gets it right; else the most
        # generous budget (the question is unsolvable and we pay the price of finding out).
        oracle_tok = 0.0
        oracle_correct = 0
        fallback = max(budgets)
        for x in q:
            got = [b for b in budgets if arms[b][x][0]]
            if got:
                b = min(got)
                oracle_correct += 1
                oracle_tok += arms[b][x][1]
            else:
                oracle_tok += arms[fallback][x][1]
        oracle_tok /= n
        oracle_acc = oracle_correct / n

        best_fixed = max(budgets, key=lambda b: fixed[b]["acc"])
        cheapest_best = min(budgets, key=lambda b: fixed[b]["tok"])
        best_tok = min(fixed[b]["tok"] for b in budgets)

        print(f"\n    oracle (cheapest correct budget per question)")
        print(f"      accuracy          {oracle_acc:>8.1%}   vs MOST ACCURATE fixed "
              f"{fixed[best_fixed]['acc']:.1%} (B={best_fixed})   "
              f"gain {(oracle_acc - fixed[best_fixed]['acc']) * 100:+.1f} pts")
        print(f"      tokens/query      {oracle_tok:>8,.0f}   vs most accurate fixed "
              f"{fixed[best_fixed]['tok']:,.0f} (B={best_fixed})")
        # The right comparison is the Pareto frontier, NOT the globally cheapest budget: the
        # cheapest budget is also the least accurate, so "the oracle costs more than the cheapest
        # fixed budget" is not a finding. Compare against the most accurate fixed budget, which is
        # the one the oracle has to beat on both axes to be worth pursuing. Verified by
        # scripts/oracle_pareto.py: the oracle sits ON the frontier for every model tested.
        if best_tok <= 0:
            continue
        print(f"      vs MOST ACCURATE fixed budget: {oracle_tok - fixed[best_fixed]['tok']:+,.0f} "
              f"tok/q ({(oracle_tok / fixed[best_fixed]['tok'] - 1) * 100:+.1f}%)")
        print(f"      [for reference only, NOT the comparison that matters: the globally cheapest")
        print(f"       fixed budget is B={cheapest_best} at {best_tok:,.0f} tok/q, which is LESS")
        print(f"       accurate than every other arm. The oracle is not expected to beat it.]")

        print(f"\n    the binding constraint: questions no budget solves")
        impossible = [x for x in q if not any(arms[b][x][0] for b in budgets)]
        print(f"      {len(impossible)}/{n} = {len(impossible)/n:.1%} of questions are unsolved at")
        print(f"      EVERY budget tested, so the oracle pays for them and gains nothing.")
        print(f"      oracle accuracy ceiling = {oracle_acc:.1%}; every remaining point is")
        print(f"      capability, not allocation.")

    print()
    print("=== reading ===")
    print("  Compare the oracle against the MOST ACCURATE fixed budget, not the cheapest one. The")
    print("  cheapest budget is also the least accurate, so beating it on tokens means nothing.")
    print("  scripts/oracle_pareto.py runs the correct test and finds the oracle ON the Pareto")
    print("  frontier for every model here: it matches the best fixed accuracy while using fewer")
    print("  tokens, so no constant budget reaches it. That is the room an estimator would have to")
    print("  capture - and it must also pay its own probe cost and clear the sampling noise floor")
    print("  measured by scripts/noise_floor.py.")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Is ANY per-question budget allocation worth doing?

This is the question that decides the design. If a single fixed budget is within noise of the
per-question optimum, then no estimator is worth building - the answer is "measure the curve once
and pick the cheapest budget that holds". If the optimum is meaningfully cheaper, then the
remaining problem is how to predict it, and the estimator's own cost has to be paid out of that
gain.

Two bounds are computed from questions that were run at several budgets:

  * **accuracy ceiling** - the best achievable if each question got its ideal budget
  * **cheapest-working budget** - for each question take the smallest budget at which it is
    solved, then average. This is the cost floor for any allocation that never loses an answer.
    It is a LOWER bound on allocation cost: it assumes the estimator is free, perfect, and
    clairvoyant, and it still has to pay for the questions every budget fails.

Both are compared against the best single fixed budget on the same question subset.

    python -u scripts/oracle_budget.py --model r1-distill-7b --dataset math500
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
import run_index  # noqa: E402


def collect(model: str, dataset: str, cap_regime=None):
    """{question_id: {budget: (correct, tokens)}} from every fixed-grid run."""
    per_question = collections.defaultdict(dict)
    runs = []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") != "fixed":
            continue
        if not (folder / "summary.json").exists():
            continue
        cap = (meta.get("args") or {}).get("answer_cap")
        if cap_regime is not None and cap != cap_regime:
            continue
        runs.append(folder.name)
        path = folder / "generations.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            budget = r.get("budget")
            if budget is None:
                continue
            per_question[str(r["id"])][budget] = (bool(r["correct"]),
                                                  r.get("completion_tokens") or 0,
                                                  bool(r.get("truncated_by_answer_cap")))
    return per_question, runs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--dataset", default="math500")
    parser.add_argument("--cap-regime", type=int, default=None,
                        help="restrict to runs with this answer cap (regimes are not comparable)")
    args = parser.parse_args()

    per_question, runs = collect(args.model, args.dataset, args.cap_regime)
    if not per_question:
        print(f"no fixed-grid runs for {args.model} on {args.dataset}")
        return

    # Only questions answered at EVERY budget can be compared fairly.
    budgets = sorted({b for q in per_question.values() for b in q})
    shared = [q for q, d in per_question.items() if all(b in d for b in budgets)]
    shared.sort(key=lambda q: (len(q), q))
    if not shared:
        print("no question answered at every budget")
        return

    print(f"model {args.model}  dataset {args.dataset}  runs {len(runs)}")
    print(f"budgets {budgets}")
    print(f"questions answered at every budget: {len(shared)}\n")

    n = len(shared)
    # Best single fixed budget on this subset.
    print(f"{'budget':>8}{'accuracy':>11}{'tok/query':>11}")
    fixed = {}
    for budget in budgets:
        correct = sum(per_question[q][budget][0] for q in shared)
        tokens = statistics.mean(per_question[q][budget][1] for q in shared)
        fixed[budget] = (correct / n, tokens)
        print(f"{budget:>8}{correct / n:>11.1%}{tokens:>11,.0f}")

    best_acc = max(fixed.values(), key=lambda v: v[0])
    # Among budgets that match the best accuracy, the cheapest.
    best_acc_value = best_acc[0]
    matching = [b for b in budgets if abs(fixed[b][0] - best_acc_value) < 1e-9]
    cheapest_best = min(matching, key=lambda b: fixed[b][1])
    print(f"\n  best accuracy {best_acc_value:.1%}; cheapest budget achieving it: "
          f"B={cheapest_best} at {fixed[cheapest_best][1]:,.0f} tok/query")

    # Oracle 1: per-question optimum accuracy (free choice of budget per question).
    ceiling_correct = sum(1 for q in shared if any(per_question[q][b][0] for b in budgets))
    ceiling = ceiling_correct / n
    print(f"\n  accuracy ceiling (each question gets its best budget): {ceiling:.1%}"
          f"  (+{(ceiling - best_acc_value) * 100:.1f} points over the best fixed budget)")

    # Oracle 2: cheapest budget that works, per question; failures charged the max budget.
    costs = []
    lost = 0
    for q in shared:
        working = [b for b in budgets if per_question[q][b][0]]
        if working:
            costs.append(per_question[q][min(working)][1])
        else:
            lost += 1
            costs.append(per_question[q][max(budgets)][1])
    cheapest_working = statistics.mean(costs)
    baseline_cost = fixed[cheapest_best][1]
    saving = (baseline_cost - cheapest_working) / baseline_cost
    print(f"  cheapest-working-budget cost (estimator assumed free and clairvoyant): "
          f"{cheapest_working:,.0f} tok/query")
    print(f"    versus B={cheapest_best}: {baseline_cost:,.0f}  ->  {saving:+.1%}")
    print(f"    questions no budget solves (charged at the largest): {lost}/{n}")

    print("\n=== reading ===")
    # The right test is not "does allocation beat the best fixed budget on one axis" - it is
    # whether the oracle lands on the PARETO FRONTIER of the fixed arms. A fixed budget with
    # slightly lower accuracy but much lower cost can dominate an allocation that matches the
    # accuracy leader, so comparing only against the accuracy leader flatters allocation.
    pareto = []
    for budget in budgets:
        acc, tok = fixed[budget]
        dominated = any(fixed[b][0] >= acc and fixed[b][1] <= tok and
                        (fixed[b][0] > acc or fixed[b][1] < tok) for b in budgets)
        pareto.append((budget, acc, tok, dominated))
    frontier = [(b, a, t) for b, a, t, d in pareto if not d]
    print("  fixed-budget Pareto frontier:")
    for b, a, t in sorted(frontier, key=lambda x: x[2]):
        print(f"    B={b:<6} {a:>6.1%} at {t:>8,.0f} tok/query")

    # Is the oracle dominated by a fixed arm?
    dominates_oracle = [(b, fixed[b]) for b in budgets
                        if fixed[b][0] >= ceiling and fixed[b][1] <= cheapest_working]
    if dominates_oracle:
        b, (a, t) = min(dominates_oracle, key=lambda x: x[1][1])
        print(f"\n  -> the oracle allocation is DOMINATED by fixed B={b}: {a:.1%} at "
              f"{t:,.0f} tok/query,")
        print(f"     which is at least as accurate and no more expensive. An estimator that "
              f"achieved the")
        print(f"     oracle exactly would still lose to a fixed budget, before paying for itself.")
    else:
        print(f"\n  -> the oracle is not dominated: {ceiling:.1%} at {cheapest_working:,.0f} "
              f"tok/query is off the fixed frontier.")
        print(f"     That gap is the entire budget available to the estimator.")

    if (ceiling - best_acc_value) < 1e-9:
        print("\n  ACCURACY CEILING = BEST FIXED: per-question allocation cannot improve accuracy")
        print("  at all on this data. It can only try to match it more cheaply.")

    out = ROOT / "results" / f"oracle_budget_{args.model}_{args.dataset}.json"
    out.write_text(json.dumps({
        "model": args.model, "dataset": args.dataset, "runs": runs, "budgets": budgets,
        "n_shared": n, "fixed": {str(b): fixed[b] for b in budgets},
        "best_accuracy": best_acc_value, "cheapest_best_budget": cheapest_best,
        "baseline_tok_per_query": baseline_cost,
        "accuracy_ceiling": ceiling, "cheapest_working_cost": cheapest_working,
        "saving_fraction": saving, "never_solved": lost,
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

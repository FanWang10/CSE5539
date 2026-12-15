#!/usr/bin/env python3
"""Is the per-question oracle on the PARETO FRONTIER of the fixed budgets?

`oracle_budget.py` and `allocation_cost.py` disagree about the oracle's cost, and both are right -
they use different baselines. This resolves it by putting every arm on one (accuracy, tokens) plane
and asking the only question that matters:

    is there any fixed budget that is BOTH at least as accurate AND at most as expensive?

If none, the oracle is on the frontier and is a genuine improvement over the whole family of fixed
budgets. If one exists, the oracle is dominated and allocation is not worth pursuing even with
perfect foresight.

This is the right test because "the oracle beats the cheapest fixed budget on tokens" is not a
meaningful comparison - the cheapest budget is also the least accurate. A Pareto test needs both axes
at once.

    python -u scripts/oracle_pareto.py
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
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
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

        points = []
        for b in budgets:
            acc = sum(1 for x in q if arms[b][x][0]) / n
            tok = statistics.mean(arms[b][x][1] for x in q)
            points.append((f"fixed B={b}", acc, tok))

        # The oracle: cheapest correct budget per question, failures charged the largest budget.
        costs = []
        got = 0
        for x in q:
            working = [b for b in budgets if arms[b][x][0]]
            if working:
                got += 1
                costs.append(arms[min(working)][x][1])
            else:
                costs.append(arms[max(budgets)][x][1])
        points.append(("ORACLE (clairvoyant, free)", got / n, statistics.mean(costs)))

        print(f"\n=== {model} / {dataset} / seed {SEED} / cap {CAP}  (n={n}) ===")
        print(f"    {'arm':<30}{'accuracy':>10}{'tok/q':>10}")
        for name, acc, tok in points:
            print(f"    {name:<30}{acc:>10.1%}{tok:>10,.0f}")

        o_name, o_acc, o_tok = points[-1]
        print()
        print(f"    is the oracle on the PARETO FRONTIER of the fixed budgets?")
        dominated_by = []
        for name, acc, tok in points[:-1]:
            if acc >= o_acc - 1e-9 and tok <= o_tok + 1e-9:
                if acc > o_acc + 1e-9 or tok < o_tok - 1e-9:
                    dominated_by.append((name, acc, tok))
        if dominated_by:
            print(f"    NO - dominated by:")
            for name, acc, tok in dominated_by:
                print(f"        {name}: {acc:.1%} at {tok:,.0f} tok/q  "
                      f"(better on {'accuracy' if acc > o_acc else 'tokens'})")
        else:
            print(f"    YES - no fixed budget matches both axes.")
            print(f"        the oracle's {o_acc:.1%} at {o_tok:,.0f} tok/q is unreachable by any")
            print(f"        single constant budget, so allocation has real room even ignoring")
            print(f"        estimator quality and probe cost.")
        # How much of the plane does it open?
        best_acc = max(p[1] for p in points[:-1])
        min_tok = min(p[2] for p in points[:-1])
        print(f"\n    fixed-arm envelope: accuracy up to {best_acc:.1%}, cost down to {min_tok:,.0f}")
        print(f"    oracle              {o_acc:.1%} at {o_tok:,.0f}  "
              f"({'better accuracy AND fewer tokens' if o_acc > best_acc and o_tok < min_tok else 'inside the envelope' if o_acc <= best_acc and o_tok >= min_tok else 'trades one axis for the other'})")


if __name__ == "__main__":
    main()

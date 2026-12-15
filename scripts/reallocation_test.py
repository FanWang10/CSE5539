#!/usr/bin/env python3
"""The decisive headroom test: is there anything to REALLOCATE?

The oracle ceiling equalling the best fixed budget is necessary but not sufficient to convince a
reviewer, because Zuo & Zhu (arXiv:2506.12721) report positive MATH-500 allocation results in a
multi-sample regime. The stronger, more mechanistic question is:

    are the questions solvable at a large budget the SAME questions solvable at a small one?

If yes, then every budget solves the same item set and allocation is shuffling a fixed set - there is
nothing to move. If no, then different questions need different budgets and allocation has real
headroom, and the oracle-ceiling result would need re-examination.

This decomposes the 120 MATH500 questions at matched seed into:
  - solved by BOTH a tight and a generous budget        (budget-insensitive)
  - solved ONLY at the tight budget                     (allocation could gain by cutting)
  - solved ONLY at the generous budget                  (allocation could gain by spending)
  - solved at NEITHER                                   (model capability limit - the binding term)

The last cell is the one that decides it. A large "neither" mass with a small exclusive mass means
headroom is capped by capability, not by allocation.

    python -u scripts/reallocation_test.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED = 7781
CAP = 40000


def per_question(model, dataset, seed=SEED, cap=CAP):
    """{budget: {qid: bool correct}} for fixed-budget arms only."""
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
            arms.setdefault(int(b), {})[str(r["id"])] = bool(r["correct"])
    return arms


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def analyse(model, dataset):
    arms = per_question(model, dataset)
    if len(arms) < 2:
        return
    budgets = sorted(arms)
    shared = set.intersection(*[set(v) for v in arms.values()])
    if not shared:
        return
    q = sorted(shared)

    print(f"\n=== {model} / {dataset} / seed {SEED} / cap {CAP} ===")
    print(f"    {len(q)} questions present in all {len(budgets)} arms: {budgets}\n")

    tight, loose = budgets[0], budgets[-1]
    both = [x for x in q if arms[tight][x] and arms[loose][x]]
    only_tight = [x for x in q if arms[tight][x] and not arms[loose][x]]
    only_loose = [x for x in q if not arms[tight][x] and arms[loose][x]]
    neither = [x for x in q if not arms[tight][x] and not arms[loose][x]]
    n = len(q)

    print(f"    tight budget B={tight}, generous B={loose}")
    print(f"      solved by BOTH          {len(both):>4}  {len(both)/n:>6.1%}   budget-insensitive")
    print(f"      solved ONLY at B={tight:<5} {len(only_tight):>4}  {len(only_tight)/n:>6.1%}   "
          f"allocation could CUT")
    print(f"      solved ONLY at B={loose:<5} {len(only_loose):>4}  {len(only_loose)/n:>6.1%}   "
          f"allocation could SPEND")
    print(f"      solved at NEITHER       {len(neither):>4}  {len(neither)/n:>6.1%}   "
          f"capability limit")
    print()
    moveable = len(only_tight) + len(only_loose)
    print(f"    moveable by allocation : {moveable}/{n} = {moveable/n:.1%}")
    print(f"    fixed by capability    : {len(neither)}/{n} = {len(neither)/n:.1%}")
    print()
    # Is the exclusive mass larger than chance? Compare the solvable SETS.
    a = sum(arms[tight].values())
    b = sum(arms[loose].values())
    agree = len(both) + len(neither)
    print(f"    accuracy at B={tight}: {a/n:.1%}   at B={loose}: {b/n:.1%}")
    print(f"    the two arms AGREE on {agree}/{n} = {agree/n:.1%} of questions")
    print(f"    disagreement (the allocation headroom): {moveable}/{n} = {moveable/n:.1%}")
    print()
    if moveable / n < 0.05:
        print(f"    VERDICT: the solvable set is essentially budget-INSENSITIVE. Spending more or")
        print(f"    less on any individual question changes almost nothing, because the questions")
        print(f"    the tight budget fails are overwhelmingly questions the generous budget fails")
        print(f"    too. Headroom is bounded by capability, not by allocation.")
    elif len(only_loose) > len(only_tight):
        print(f"    VERDICT: a real SPEND headroom exists ({len(only_loose)} questions solve only")
        print(f"    with more budget), so an allocator that identifies them could gain. This would")
        print(f"    contradict a zero-headroom reading and needs reporting as such.")
    else:
        print(f"    VERDICT: mixed; report the cells rather than a summary.")
    return {"n": n, "both": len(both), "only_tight": len(only_tight),
            "only_loose": len(only_loose), "neither": len(neither),
            "tight": tight, "loose": loose, "moveable": moveable}


if __name__ == "__main__":
    out = {}
    for model in ("r1-distill-7b", "r1-distill-7b-q6k", "qwen3-4b"):
        for dataset in ("math500", "aime_combined"):
            r = analyse(model, dataset)
            if r:
                out[f"{model}/{dataset}"] = r
    p = ROOT / "results" / "reallocation_test.json"
    p.write_text(json.dumps(out, indent=2) + "\n")
    print(f"\nwrote {p}")

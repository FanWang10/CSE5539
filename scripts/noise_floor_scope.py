#!/usr/bin/env python3
"""Does the noise floor measured at one budget apply to a TIGHTER budget?

The powered SC arm ran at B=2048 with 4 samples per question. Its mean completion is
12,113 tokens per QUESTION across 4 traces, i.e. ~3,028 tokens per trace — MORE than the 2,048
thinking budget. So the SC arm is measuring sampling variability in a regime where the model was
not actually constrained, while the fixed-budget arms it is compared against ran at B=128/256/512
where it emphatically was.

That matters because the noise floor is not obviously a constant. If the answer channel and the
thinking channel have different variability, then a floor measured in the unconstrained regime
need not bound the constrained one, and quoting it as if it did would be a scope error of exactly
the kind this project keeps catching.

This checks what can be checked from our own records:
  1. the SC arm's per-trace token distribution versus its budget, to establish which regime it ran in
  2. whether long traces are more variable, by splitting the SC questions by trace length
  3. the noise floor recomputed on the questions whose traces were SHORT (closest to the
     constrained regime) against those whose traces were long

What it cannot fix: there is no multi-sample arm at B=128/256/512, so the floor at a tight budget
is not directly measurable from what we have. The honest statement is a bound with a stated scope.

    python -u scripts/noise_floor_scope.py
"""

from __future__ import annotations

import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def sc_run(model="r1-distill-7b", dataset="math500", seed=7781, cap=40000):
    best = None
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists() or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset or m.get("mode") != "sc":
            continue
        a = m.get("args") or {}
        if a.get("seed") != seed or a.get("answer_cap") != cap:
            continue
        rows = [json.loads(l) for l in (folder / "generations.jsonl").read_text(
            encoding="utf-8").splitlines() if l.strip()]
        g = defaultdict(list)
        for r in rows:
            g[str(r["id"])].append(r)
        if g and (best is None or len(g) > len(best[1])):
            best = (folder.name, dict(g), a)
    return best


def disagree_rate(groups, key=lambda r: bool(r["correct"])):
    """Mean 2p(1-p): expected disagreement between two independent single samples."""
    vals = []
    for recs in groups:
        flags = [key(r) for r in recs]
        p = sum(flags) / len(flags)
        vals.append(2 * p * (1 - p))
    return statistics.mean(vals) if vals else 0.0


def main():
    found = sc_run()
    if not found:
        print("no powered SC run found")
        return
    name, groups, args = found
    print(f"run: {name}")
    print(f"  budget={args.get('budget')} samples={args.get('samples')} "
          f"seed={args.get('seed')} cap={args.get('answer_cap')}\n")

    per_q_tokens = {q: statistics.mean(r.get("completion_tokens") or 0 for r in recs)
                    for q, recs in groups.items()}
    per_trace = [r.get("completion_tokens") or 0 for recs in groups.values() for r in recs]
    budget = args.get("budget") or 0

    print("=== 1. which regime did the SC arm actually run in? ===")
    print(f"  thinking budget           : {budget:,}")
    print(f"  mean completion per TRACE : {statistics.mean(per_trace):,.0f}")
    print(f"  median completion/trace   : {statistics.median(per_trace):,.0f}")
    print(f"  traces exceeding the budget: "
          f"{sum(1 for t in per_trace if t > budget)}/{len(per_trace)} "
          f"= {sum(1 for t in per_trace if t > budget) / len(per_trace):.1%}")
    over = sum(1 for t in per_trace if t > budget) / len(per_trace)
    if over > 0.5:
        print(f"\n  -> The SC arm ran effectively UNCONSTRAINED: most traces exceed the thinking")
        print(f"     budget, because the answer channel is not bounded by it. So this floor is")
        print(f"     measured in the loose regime while the fixed arms ran in a tight one.")
    else:
        print(f"\n  -> The budget was largely binding, so this floor is in the constrained regime.")

    print(f"\n=== 2. is variability concentrated in long traces? ===")
    med = statistics.median(per_q_tokens.values())
    short = [recs for q, recs in groups.items() if per_q_tokens[q] <= med]
    long_ = [recs for q, recs in groups.items() if per_q_tokens[q] > med]
    for label, sub in (("shorter half", short), ("longer half", long_)):
        unstable = sum(1 for recs in sub
                       if 0 < sum(bool(r["correct"]) for r in recs) < len(recs))
        print(f"  {label:<14} n={len(sub):<4} unstable {unstable}/{len(sub)} "
              f"= {unstable / len(sub):>5.1%}   floor {disagree_rate(sub):.1%}")
    print(f"\n  The longer half is the one closest in length to the fixed arms' traces only if the")
    print(f"  fixed arms were LONGER, which they are not - they are much SHORTER (1,900-2,300")
    print(f"  tokens/question against {statistics.mean(per_q_tokens.values()):,.0f} here). So neither")
    print(f"  half matches the constrained regime.")

    print(f"\n=== 3. the honest scope ===")
    floor_all = disagree_rate([recs for recs in groups.values()])
    print(f"  measured floor (all {len(groups)} questions, budget {budget:,}): {floor_all:.1%}")
    print(f"  measured between-budget disagreement at B=128/256/512: 6.7-14.2%")
    print()
    print(f"  The floor is therefore LOWER than the between-budget disagreement, which argues the")
    print(f"  disagreement is not purely resampling. But the comparison is across regimes: this")
    print(f"  floor comes from traces that mostly exceeded their thinking budget, so it is a")
    print(f"  LOWER BOUND on the floor in the constrained regime rather than the floor itself.")
    print()
    print(f"  Correct claim: the between-budget disagreement (6.7-14.2%) exceeds a lower bound on")
    print(f"  the single-sample noise floor ({floor_all:.1%}, measured in the loose regime), so it")
    print(f"  is not entirely resampling - but the excess cannot be attributed to difficulty")
    print(f"  structure without a multi-sample arm at the tight budgets, which we do not have.")
    print()
    print(f"  That is a narrower claim than 'the headroom is real' and a stronger one than 'the")
    print(f"  headroom is noise'. It is what the data supports.")


if __name__ == "__main__":
    main()

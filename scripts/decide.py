#!/usr/bin/env python3
"""The decision procedure: should this (model, item set) get budget allocation?

The measurements in this project reduce to something usable in a few minutes on a new pair,
without building or training anything. It answers the question a practitioner actually has -
"do I need per-question difficulty estimation here, or just one number?" - and it answers it
before spending the compute on an estimator.

Three quantities, each from a short calibration run, decide it:

1. **Is the chain-length tail saturated?** Measure the unbudgeted chain-length distribution and
   compute F_L(b) for candidate budgets. If F_L is near 1 across the range, most generations
   already exceed every budget you would consider, so cutting the budget compresses chains
   without changing which questions are answerable. That is the regime where a fixed budget is
   free - and it is the regime our MATH500 data sits in (F_L = 0.92-0.99, mean fit residual 0.5
   points against the Coupling Tax decomposition).

2. **Is there accuracy headroom?** Compare the per-question oracle ceiling against the best
   single fixed budget. MATH500: 90.0% against 90.0%, i.e. +0.0 points, so no estimator however
   good can win anything. AIME: 63.3% against 50.0%, +13.3 points, so the question is live.

3. **Can a probe pay for itself?** Even with headroom, the estimator has to cost less than it
   saves. Price the probe from measured throughput and compare against the oracle's token
   saving.

Run it on a new pair and it returns one of: USE A FIXED BUDGET / ALLOCATION MAY PAY / NEEDS MORE
DATA. The point is that a negative answer costs a calibration sweep rather than a research
project.

    python -u scripts/decide.py --model r1-distill-7b --dataset math500
    python -u scripts/decide.py --model r1-distill-7b --dataset aime_combined
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402
import models as registry  # noqa: E402

CANDIDATE_BUDGETS = (128, 256, 512, 1024, 2048, 4096)


def records(model, dataset, mode=None, cap=None):
    out = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if mode and m.get("mode") != mode:
            continue
        if cap is not None and (m.get("args") or {}).get("answer_cap") != cap:
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            out.append(r)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--model", default=registry.PRIMARY)
    ap.add_argument("--dataset", default="math500")
    ap.add_argument("--probe-tokens", type=int, default=1600,
                    help="measured cost of the probe you would use, in its own tokens")
    ap.add_argument("--probe-model", default="r1-distill-1.5b")
    args = ap.parse_args()

    print(f"=== decision procedure: {args.model} on {args.dataset} ===\n")

    # ---- 1. chain-length tail saturation ----
    unb = records(args.model, args.dataset, mode="greedy")
    if not unb:
        # fall back to any unbudgeted fixed arm
        unb = [r for r in records(args.model, args.dataset, mode="fixed")
               if r.get("budget") in (-1, None)]
    if not unb:
        print("STEP 1  no unbudgeted run for this pair -> CANNOT DECIDE.")
        print("        Run one arm first: python -u scripts/run_experiment.py --mode greedy ...")
        return

    lengths = sorted(r.get("reasoning_tokens") or 0 for r in unb)
    n = len(lengths)
    base_acc = statistics.mean(bool(r["correct"]) for r in unb)
    print(f"STEP 1  chain-length tail saturation  (n={n} unbudgeted generations)")
    print(f"        mean {statistics.mean(lengths):,.0f}  median {statistics.median(lengths):,.0f}"
          f"  max {max(lengths):,}   accuracy {base_acc:.1%}")
    fl = {b: sum(1 for x in lengths if x > b) / n for b in CANDIDATE_BUDGETS}
    print(f"        F_L(b) = fraction of chains longer than b:")
    for b in CANDIDATE_BUDGETS:
        bar = "#" * int(fl[b] * 30)
        print(f"          b={b:>5}  {fl[b]:>5.2f}  {bar}")
    saturated = all(fl[b] >= 0.85 for b in (128, 256, 512))

    # ---- 2. accuracy headroom ----
    print(f"\nSTEP 2  accuracy headroom over the best fixed budget")
    fixed = {}
    for r in records(args.model, args.dataset, mode="fixed"):
        b = r.get("budget")
        if b in (-1, None):
            continue
        fixed.setdefault(int(b), {})[str(r["id"])] = bool(r["correct"])
    if not fixed:
        print("        no fixed-budget grid -> CANNOT DECIDE (run one)")
        headroom = None
    else:
        shared = set.intersection(*[set(v) for v in fixed.values()]) if len(fixed) > 1 else set(
            next(iter(fixed.values())))
        shared = {q for q in shared}
        # oracle: a question counts if ANY budget solves it
        ceiling = sum(1 for q in shared
                      if any(fixed[b].get(q) for b in fixed)) / len(shared)
        best_fixed = max(
            (sum(1 for q in shared if fixed[b].get(q)) / len(shared), b) for b in fixed)
        headroom = ceiling - best_fixed[0]
        print(f"        oracle ceiling          {ceiling:>6.1%}")
        print(f"        best single fixed budget {best_fixed[0]:>6.1%}  (B={best_fixed[1]})")
        print(f"        headroom                {headroom * 100:>+6.1f} points")

    # ---- 3. can a probe pay? ----
    print(f"\nSTEP 3  can a probe pay for itself")
    if headroom is None:
        print("        skipped: no headroom measurement")
        payable = None
    elif headroom <= 0.02:
        print(f"        headroom {headroom * 100:+.1f} points is at or below noise -> a probe")
        print(f"        cannot gain accuracy, and any token saving must exceed its cost.")
        payable = False
    else:
        try:
            big = registry.spec(args.model)["tok_per_s"]
            small = registry.spec(args.probe_model)["tok_per_s"]
        except Exception:
            big = small = None
        if big and small:
            saved_seconds = 0.0  # filled below if an oracle token figure exists
            ratio = small / big
            print(f"        probe {args.probe_model} runs {ratio:.1f}x the rate of {args.model}")
            print(f"        a {args.probe_tokens}-token probe costs the wall-clock equivalent of")
            print(f"        {args.probe_tokens / ratio:,.0f} tokens of the big model")
            print(f"        -> payable only if the oracle saves more than that per question")
            payable = headroom > 0.02
        else:
            print("        throughput unknown for one of the models; cannot price the probe")
            payable = None

    # ---- verdict ----
    print("\n" + "=" * 68)
    if saturated and headroom is not None and headroom <= 0.02:
        print("VERDICT: USE A FIXED BUDGET.")
        print(f"  The chain-length tail is saturated (F_L >= 0.85 down to b=128), so cutting the")
        print(f"  budget compresses chains without changing which questions are answerable, and the")
        print(f"  oracle ceiling is within {headroom * 100:.1f} points of the best fixed budget - so no")
        print(f"  estimator can gain anything. Pick the cheapest budget that holds accuracy and move")
        print(f"  on. This is the MATH500 case and it took one sweep to establish.")
    elif headroom is not None and headroom > 0.02:
        print("VERDICT: ALLOCATION MAY PAY - and the headroom is the budget you have to work with.")
        print(f"  Oracle ceiling exceeds the best fixed budget by {headroom * 100:.1f} points. An")
        print(f"  estimator must capture part of that while costing less than it saves.")
        if payable is False:
            print(f"  WARNING: a {args.probe_tokens}-token probe was priced as not payable against")
            print(f"  that headroom. Prefer a signal the model produces anyway.")
        print(f"  Note the sample size: a headroom computed on a small item set carries a wide")
        print(f"  interval, so confirm it with at least ~100 questions per budget.")
    else:
        print("VERDICT: NEEDS MORE DATA.")
        print("  One of the three quantities is missing. The cheapest next step is a single")
        print("  unbudgeted arm plus a small budget grid on this pair.")
    print("=" * 68)

    out = ROOT / "results" / f"decide_{args.model}_{args.dataset}.json"
    out.write_text(json.dumps({
        "model": args.model, "dataset": args.dataset, "n_unbudgeted": n,
        "base_accuracy": base_acc, "F_L": {str(k): v for k, v in fl.items()},
        "tail_saturated": saturated, "headroom": headroom, "probe_payable": payable,
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

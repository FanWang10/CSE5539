#!/usr/bin/env python3
"""Analyse a `selfbudget` arm: is an untrained self-estimated budget worth anything?

The arm has two phases and they answer two different questions, which must not be confused:

  phase 1 (self_estimate)  can the model produce a USABLE number at all? The parse rate is the
                           result. Accuracy in this phase is incidental and must not be reported
                           as the arm's accuracy - the budget here is deliberately generous.
  phase 2 (applied)        given the model's own number, what does it cost and score?

The comparison that decides the proposal is against FIXED budgets at matched average TOTAL cost,
with the estimation generation charged in. Three outcomes:

  (i)   it works untrained            -> SelfBudgeter's RL is not necessary; contradicts their own
                                        stated cold-start finding
  (ii)  it fails to calibrate         -> reproduces ChicagoHAI's negative result on a capable
                                        model, where theirs had accuracy 0 at n=20
  (iii) it calibrates but the gain is within the noise floor -> the headline finding

Calibration is measured two ways, because either alone is misleading:
  - predicted vs the model's own UNBUDGETED length (from a greedy arm on the same questions),
    which is the quantity the prediction is trying to anticipate;
  - the resulting accuracy, which is what anyone actually cares about.
A prediction can correlate well and still lose, if it is biased in the wrong direction.

    python -u scripts/selfbudget_report.py
    python -u scripts/selfbudget_report.py --dir results/<name>
"""

from __future__ import annotations

import argparse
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


def spearman(xs, ys):
    """Rank correlation, without scipy. Ties get average ranks."""
    def ranks(vals):
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        out = [0.0] * len(vals)
        i = 0
        while i < len(order):
            j = i
            while j + 1 < len(order) and vals[order[j + 1]] == vals[order[i]]:
                j += 1
            avg = (i + j) / 2 + 1
            for k in range(i, j + 1):
                out[order[k]] = avg
            i = j + 1
        return out
    rx, ry = ranks(xs), ranks(ys)
    n = len(rx)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else 0.0


def newest(fragment: str) -> Path | None:
    cands = [d for d in (ROOT / "results").iterdir()
             if d.is_dir() and fragment in d.name and not (d / "REJECTED.md").exists()]
    return max(cands, key=lambda d: d.stat().st_mtime) if cands else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=None)
    ap.add_argument("--fragment", default="selfbudget")
    ap.add_argument("--greedy-fragment", default="greedy_r1-distill-7b_math500")
    args = ap.parse_args()

    d = Path(args.dir) if args.dir else newest(args.fragment)
    if d is None or not d.exists():
        print(f"no selfbudget run found for {args.fragment!r}")
        return
    rows = [json.loads(l) for l in (d / "generations.jsonl").read_text(
        encoding="utf-8").splitlines() if l.strip()]
    if not rows:
        print(f"{d.name}: no records")
        return
    meta = json.loads((d / "metadata.json").read_text(encoding="utf-8"))
    print(f"{d.name}")
    print(f"  model={meta.get('model')} dataset={meta.get('dataset')} "
          f"seed={(meta.get('args') or {}).get('seed')}\n")

    estimates = {str(r["id"]): r for r in rows if r.get("phase") == "self_estimate"}
    applied = {str(r["id"]): r for r in rows if r.get("phase") == "applied"}
    # Re-derived records are written twice (once when the applied budget is computed). Keep the
    # last write per question so a re-write cannot double-count.
    for r in rows:
        if r.get("phase") == "self_estimate" and "applied_budget" in r:
            estimates[str(r["id"])] = r

    n_est = len(estimates)
    if not n_est:
        print("no phase-1 records yet")
        return
    parsed = [r for r in estimates.values() if r.get("predicted_budget")]

    print(f"=== phase 1: can the model state a usable budget? ===")
    print(f"  questions estimated : {n_est}")
    print(f"  parsed              : {len(parsed)}/{n_est} = {len(parsed) / n_est:.1%}")
    reasons = Counter(r.get("predicted_budget_how") for r in estimates.values()
                      if not r.get("predicted_budget"))
    if reasons:
        print(f"  failure reasons     : {dict(reasons)}")
    hows = Counter(r.get("predicted_budget_how") for r in parsed)
    if hows:
        print(f"  matched by          : {dict(hows)}   (a high phrase-share means the requested")
        print(f"                        <budget> format was NOT followed, which is itself a result)")
    if parsed:
        vals = [r["predicted_budget"] for r in parsed]
        print(f"  predicted budget    : min {min(vals):,}  median {statistics.median(vals):,.0f}  "
              f"max {max(vals):,}  mean {statistics.mean(vals):,.0f}")
        spread = max(vals) / min(vals) if min(vals) else float("inf")
        print(f"  spread (max/min)    : {spread:.1f}x")
        print(f"  distinct values     : {len(set(vals))}")
        if len(set(vals)) <= 3:
            print(f"    -> the model is barely discriminating: {sorted(set(vals))}")

    # Calibration against the model's own unbudgeted length.
    greedy = newest(args.greedy_fragment)
    if greedy and parsed:
        grows = {str(json.loads(l)["id"]): json.loads(l)
                 for l in (greedy / "generations.jsonl").read_text(
                     encoding="utf-8").splitlines() if l.strip()}
        pairs = [(r["predicted_budget"], (grows[str(r["id"])].get("reasoning_tokens") or 0))
                 for r in parsed if str(r["id"]) in grows]
        pairs = [(p, a) for p, a in pairs if a > 0]
        if len(pairs) >= 5:
            ps = [p for p, _ in pairs]
            ac = [a for _, a in pairs]
            err = [abs(p - a) for p, a in pairs]
            print(f"\n=== calibration vs the same questions' unbudgeted reasoning length ===")
            print(f"  compared            : {len(pairs)} questions")
            print(f"  MAE                 : {statistics.mean(err):,.0f} tokens")
            print(f"  median absolute err : {statistics.median(err):,.0f} tokens")
            print(f"  mean predicted      : {statistics.mean(ps):,.0f}")
            print(f"  mean actual         : {statistics.mean(ac):,.0f}")
            ratio = statistics.mean(ps) / statistics.mean(ac) if statistics.mean(ac) else 0
            print(f"  predicted/actual    : {ratio:.2f}x "
                  f"({'over' if ratio > 1 else 'under'}-predicting)")
            rho = spearman(ps, ac)
            print(f"  Spearman rho        : {rho:+.3f}")
            under = sum(1 for p, a in pairs if p < a)
            print(f"  predicted < actual  : {under}/{len(pairs)} = {under / len(pairs):.1%}  "
                  f"(a prediction below what the model actually needed would truncate it)")
            print(f"\n  reference: ChicagoHAI reported MAE ~198 and correlation ~0.14 on")
            print(f"  Qwen2.5-0.5B / 20 GSM8K items with accuracy 0.")
    else:
        print(f"\n  (no greedy arm {args.greedy_fragment!r} for the calibration comparison)")

    # Phase 2
    if applied:
        print(f"\n=== phase 2: the applied arm ===")
        n = len(applied)
        k = sum(1 for r in applied.values() if r.get("correct"))
        p, lo, hi = wilson(k, n)
        toks = [r.get("completion_tokens") or 0 for r in applied.values()]
        print(f"  n={n}  accuracy {p:.1%} [{lo:.1%}, {hi:.1%}]  "
              f"total {statistics.mean(toks):,.0f} tok/q (estimation charged)")
        groups = defaultdict(list)
        for r in applied.values():
            groups[r.get("applied_budget")].append(r)
        print(f"\n  {'applied B':>10}{'n':>5}{'acc':>8}{'tok/q':>10}")
        for b in sorted(groups, key=lambda x: (x is None, x)):
            grp = groups[b]
            print(f"  {str(b):>10}{len(grp):>5}"
                  f"{sum(1 for r in grp if r.get('correct')) / len(grp):>8.1%}"
                  f"{statistics.mean(r.get('completion_tokens') or 0 for r in grp):>10,.0f}")
    else:
        print(f"\n  phase 2 has not started; the estimation phase is still running")

    print(f"\n=== the comparison the proposal needs ===")
    print(f"  A self-estimated budget is only worth the saving it produces at MATCHED AVERAGE")
    print(f"  TOTAL cost, with the estimation generation charged in. Compare this arm's")
    print(f"  (accuracy, tok/q) point against the fixed-budget arms' Pareto frontier -")
    print(f"  scripts/oracle_pareto.py - and against the noise floor from")
    print(f"  scripts/noise_floor.py. Calibration alone does not settle it: a well-calibrated")
    print(f"  prediction that costs more than the fixed budget it replaces is a loss.")


if __name__ == "__main__":
    main()

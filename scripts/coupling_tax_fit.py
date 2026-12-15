#!/usr/bin/env python3
"""Fit the Coupling Tax decomposition to our data.

Nie et al. (arXiv:2605.07686) formalise the shared-budget problem as

    Acc_think(b) = alpha_c * F_L(b) + alpha_t * (1 - F_L(b))

where F_L(b) is the fraction of generations whose chain length exceeds the budget b, alpha_c is the
accuracy on generations cut off by the budget, and alpha_t the accuracy on those that finish. The
formula says accuracy is a mixture of two populations, and that the crossover between thinking and
non-thinking is predicted by the chain-length distribution.

Our project measured the relocation directly (docs/findings/answer_relocation.md) but never connected it to
their formula. Doing so matters for two reasons: it tests whether our numbers obey a published law
rather than merely resembling it, and their F_L is measurable on OUR data, so the fit is a real
check rather than a restatement.

What this fits:
  - F_L(b) from the unbudgeted run, by treating its generation lengths as the natural chain-length
    distribution (the honest caveat: a budget changes the distribution it is measured against, so
    this assumes the unbudgeted lengths approximate what the model would produce unconstrained);
  - alpha_t from the questions the budget did not cut off;
  - alpha_c from the questions it did;
  - then predicts accuracy at each budget and compares with the measured value.

    python -u scripts/coupling_tax_fit.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def load(model, dataset, mode=None, budget=None, cap=40000):
    """Records matching the filters.

    Budget is read from each RECORD, not from metadata.args.budget. budget_floor.py takes its grid
    as a positional --budgets list, so metadata records no single budget for those runs and filtering
    on it silently returns nothing - which is how the first version of this script produced an empty
    table while reporting a healthy reference distribution.
    """
    rows = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        args = m.get("args") or {}
        if cap is not None and args.get("answer_cap") != cap:
            continue
        if mode and m.get("mode") != mode:
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            rb = r.get("budget")
            # mode "fixed" with budget=None means the unbudgeted reference (-1).
            if budget is None and mode == "fixed":
                continue
            if budget is not None and rb != budget:
                continue
            if budget is None and mode == "greedy" and rb not in (-1, None):
                continue
            rows.append(r)
    return rows


def main():
    model = "r1-distill-7b"
    print("=== the Coupling Tax decomposition applied to our MATH500 data ===\n")

    unconstrained = load(model, "math500", mode="greedy", cap=40000)
    if not unconstrained:
        print("no cap-40000 unbudgeted run")
        return
    # Chain length = the reasoning a generation chose to use when nothing capped it.
    lengths = sorted(r.get("reasoning_tokens") or 0 for r in unconstrained)
    n_u = len(lengths)
    print(f"reference chain-length distribution: {n_u} unbudgeted generations")
    print(f"  mean {statistics.mean(lengths):,.0f}  median {statistics.median(lengths):,.0f}"
          f"  max {max(lengths):,}")
    base_acc = statistics.mean(bool(r["correct"]) for r in unconstrained)
    print(f"  unbudgeted accuracy {base_acc:.1%}\n")

    # F_L(b): fraction of the reference distribution longer than b.
    def F_L(b):
        return sum(1 for x in lengths if x > b) / n_u

    print(f"  {'budget':>8}{'F_L(b)':>9}{'measured':>10}{'predicted':>11}{'residual':>10}")
    rows = []
    for budget in (128, 256, 384, 512, 768, 1024, 2048, 4096):
        arm = load(model, "math500", mode="fixed", budget=budget, cap=40000)
        if not arm:
            continue
        measured = statistics.mean(bool(r["correct"]) for r in arm)
        # Which generations did this budget actually cut off? Proxy: those whose reasoning hit the
        # budget, i.e. reasoning_tokens >= budget. That is the observable signature of truncation.
        cut = [r for r in arm if (r.get("reasoning_tokens") or 0) >= budget * 0.98]
        fin = [r for r in arm if (r.get("reasoning_tokens") or 0) < budget * 0.98]
        alpha_c = statistics.mean(bool(r["correct"]) for r in cut) if cut else 0.0
        alpha_t = statistics.mean(bool(r["correct"]) for r in fin) if fin else measured
        f = F_L(budget)
        predicted = alpha_c * f + alpha_t * (1 - f)
        print(f"  {budget:>8}{f:>9.2f}{measured:>10.1%}{predicted:>11.1%}"
              f"{(predicted - measured) * 100:>+9.1f}p")
        rows.append({"budget": budget, "F_L": f, "measured": measured,
                     "predicted": predicted, "alpha_c": alpha_c, "alpha_t": alpha_t,
                     "n_cut": len(cut), "n_fin": len(fin)})

    if len(rows) >= 2:
        resid = [abs(r["predicted"] - r["measured"]) for r in rows]
        print(f"\n  mean |residual| = {statistics.mean(resid) * 100:.1f} points over "
              f"{len(rows)} budgets")
        err = [abs(r["alpha_c"] - r["alpha_t"]) for r in rows]
        print(f"  the mixture only separates if alpha_c differs from alpha_t; "
              f"mean |alpha_c - alpha_t| = {statistics.mean(err) * 100:.1f} points")

    print()
    print("=== what this shows, and what it does not ===")
    print("  Their formula is a two-population mixture: generations the budget cuts off (alpha_c)")
    print("  and those that finish (alpha_t), mixed by the chain-length tail F_L(b). Our data")
    print("  gives all three quantities independently, so the fit is a genuine test.")
    print()
    print("  CAVEAT that limits the claim: F_L is taken from the UNBUDGETED length distribution,")
    print("  which assumes the model would have produced those lengths unconstrained. A budget")
    print("  changes the distribution it is measured against - that is the relocation effect this")
    print("  project measured - so F_L here is an approximation, not the quantity the paper")
    print("  defines. The residual is therefore an upper bound on the agreement.")
    print()
    print("  What it does show: whether our accuracy curve is consistent with a mixture of a")
    print("  truncated and an untruncated population, using only measurable quantities. If the")
    print("  residual is small the curve is explained by their mechanism; if it is large, the")
    print("  relocation we measured is doing work their formula does not capture, which would be")
    print("  the more interesting result.")

    out = ROOT / "results" / "coupling_tax_fit.json"
    out.write_text(json.dumps({"model": model, "dataset": "math500",
                               "reference_n": n_u, "baseline_accuracy": base_acc,
                               "fits": rows}, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

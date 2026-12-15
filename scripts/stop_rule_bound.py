#!/usr/bin/env python3
"""When can an early-stopping rule pay at all? Exact condition, then the measured numbers.

A stopping rule that cuts a generation at T tokens is only rational on a question whose
probability of being correct, GIVEN that it reached T, is low enough that the expected answer lost
is smaller than the compute saved.

Derivation. Let a question cost L tokens if allowed to finish and T if stopped, and let
p = P(correct | it would have finished). Crucially the RULE cannot use p - it can only observe
"reached T". Write q = P(correct | reached T and was allowed to finish) for the questions the rule
actually fires on, and let f be the fraction of tokens a continued generation adds after T, so
L = T(1+f).

  Accuracy cost of firing : q per question stopped
  Token saving per stop   : T*f

Stopping trades q accuracy for T*f tokens. It is a strict improvement over not firing only if the
same tokens could NOT have bought that much accuracy another way - and they always can, since
spending more tokens never hurts accuracy. So the honest framing is a trade-off curve, and the
useful question is the exchange rate: how many tokens per accuracy point?

This script computes, from recorded generations, exactly what the best available stopping rule
does - the frontier of (tokens saved, accuracy lost) - so the exchange rate is a measured number.

    python -u scripts/stop_rule_bound.py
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


def load(model: str, dataset: str, budget: int):
    rows = []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != dataset:
            continue
        if meta.get("mode") not in ("fixed", "greedy"):
            continue
        if not (folder / "summary.json").exists():
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("budget") != budget:
                continue
            rows.append(r)
    return rows


def frontier(rows):
    """Every distinct (tokens saved, accuracy lost) pair reachable by a length threshold."""
    base_acc = statistics.mean(bool(r["correct"]) for r in rows)
    base_tok = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
    answers = sorted(r.get("content_tokens") or 0 for r in rows)
    points = []
    for threshold in sorted(set(answers)):
        correct = tokens = stopped = 0
        for r in rows:
            answer = r.get("content_tokens") or 0
            if answer > threshold:
                stopped += 1
                tokens += (r.get("reasoning_tokens") or 0) + threshold
            else:
                tokens += r.get("completion_tokens") or 0
                correct += bool(r["correct"])
        n = len(rows)
        points.append({
            "threshold": threshold,
            "accuracy": correct / n,
            "tokens": tokens / n,
            "saved": (base_tok - tokens / n) / base_tok,
            "acc_lost": base_acc - correct / n,
            "stopped": stopped,
            # Of the questions the rule fires on, how many would have been correct?
            "p_correct_if_stopped": (sum(1 for r in rows
                                         if (r.get("content_tokens") or 0) > threshold
                                         and r["correct"]) / stopped) if stopped else None,
        })
    return base_acc, base_tok, points


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    args = parser.parse_args()

    print("=== the exchange rate: tokens saved per accuracy point lost ===\n")
    for dataset, budget, label in (("math500", 768, "MATH500 B=768"),
                                   ("aime2024", 2048, "AIME 2024 B=2048")):
        rows = load(args.model, dataset, budget)
        if not rows:
            continue
        base_acc, base_tok, points = frontier(rows)
        print(f"--- {label}: baseline {base_acc:.1%} at {base_tok:,.0f} tok/query ---")

        # The best achievable: maximise (tokens saved) subject to losing nothing.
        free = [pt for pt in points if pt["acc_lost"] <= 1e-9 and pt["stopped"] > 0]
        if free:
            best_free = max(free, key=lambda pt: pt["saved"])
            print(f"  LOSSLESS best: stop at {best_free['threshold']:,} -> saves "
                  f"{best_free['saved']:.1%} with no accuracy loss "
                  f"({best_free['stopped']} of {len(rows)} stopped)")
        else:
            print("  LOSSLESS: no threshold saves anything without losing accuracy")

        # The marginal exchange rate at each accuracy loss level.
        print(f"  {'stop at':>9}{'saved':>8}{'acc lost':>10}{'tok/acc-pt':>12}"
              f"{'P(correct|stopped)':>20}")
        for pt in points:
            if pt["stopped"] == 0:
                continue
            if pt["acc_lost"] <= 0:
                rate = "inf (free)"
            else:
                rate = f"{pt['saved'] * base_tok / (pt['acc_lost'] * 100):,.0f}"
            pcs = pt["p_correct_if_stopped"]
            print(f"  {pt['threshold']:>9,}{pt['saved']:>8.1%}{pt['acc_lost'] * 100:>9.1f}pt"
                  f"{rate:>12}{pcs:>20.0%}")
        print()

    print("=== the condition a stopping rule must satisfy ===")
    print("  The rule fires on questions that reached T. Of those, a fraction P(correct|stopped)")
    print("  would have been right. For firing to be break-even in tokens-per-point terms it must")
    print("  be that these long generations are MOSTLY wrong - P(correct|stopped) well under 50%.")
    print("  Where P(correct|stopped) is high, the rule is cutting correct answers to buy tokens,")
    print("  and the measured exchange rate in the table above is what that costs.")
    print()
    print("  This is why the entropy and length signals can be statistically significant and")
    print("  still useless as policies: significance says the distributions differ, not that the")
    print("  overlap is small enough to act on.")


if __name__ == "__main__":
    main()

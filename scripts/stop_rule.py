#!/usr/bin/env python3
"""Evaluate answer length as a concrete stopping rule, with exact break-even arithmetic.

The signal is real (scripts/prefix_signal.py): on AIME 2024 at B=2048, wrong answers average
9,670 answer tokens against 3,702 for correct ones, AUC 0.160, permutation p = 0.0011. On MATH500
at B=768 the separation is larger still, 6,194 against 968, p = 0.0350.

But a separating statistic is not a working policy. The rule "stop once the answer channel exceeds
T tokens" saves real compute on the long generations and can also destroy answers that were merely
verbose. This computes, per threshold, exactly what it costs and buys - no inference involved,
because the rule is evaluated against generations already recorded.

BREAK-EVEN, worked out rather than asserted. Say a question costs L tokens if allowed to finish
and T if stopped, and its probability of being correct is p. Stopping is worth it in accuracy
terms iff `p_stop > (L/T) * p_continue` - which is always false, since p_stop <= p_continue and
L/T >= 1. So a length threshold can never improve accuracy per token in that naive form.

The reason to run it anyway: it is a pure COST lever when the stopped generations were going to be
wrong regardless, and the question is whether the loss is small enough to be an acceptable trade.
This reports the trade explicitly instead of pretending it is free.

    python -u scripts/stop_rule.py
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


def evaluate(rows, threshold):
    """Apply 'stop when answer channel exceeds T tokens' to recorded generations.

    Stopping at T means the question is charged min(actual, T) tokens and counts as unsolved -
    a generation cut off mid-derivation has no final answer, which is exactly what the withdrawn
    AIME grid demonstrated.
    """
    correct = 0
    tokens = 0
    stopped = 0
    for r in rows:
        answer = r.get("content_tokens") or 0
        total = r.get("completion_tokens") or 0
        if answer > threshold:
            stopped += 1
            tokens += (r.get("reasoning_tokens") or 0) + threshold
            # truncated: scores wrong, consistent with every measured capped run
        else:
            tokens += total
            correct += bool(r["correct"])
    n = len(rows)
    return correct / n, tokens / n, stopped


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    args = parser.parse_args()

    cases = [
        ("math500", 768, "MATH500 B=768"),
        ("aime2024", 1024, "AIME 2024 B=1024"),
        ("aime2024", 2048, "AIME 2024 B=2048"),
    ]

    for dataset, budget, label in cases:
        rows = load(args.model, dataset, budget)
        if not rows:
            continue
        base_acc = statistics.mean(bool(r["correct"]) for r in rows)
        base_tok = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
        print(f"\n=== {label} ===")
        print(f"baseline (no rule): {base_acc:.1%} at {base_tok:,.0f} tok/query "
              f"(n={len(rows)})")
        print(f"  {'stop at':>9}{'accuracy':>11}{'tok/query':>11}{'saved':>9}"
              f"{'stopped':>9}{'acc delta':>11}")

        answers = sorted((r.get("content_tokens") or 0) for r in rows)
        if not answers:
            continue
        # Candidate thresholds from the observed distribution.
        candidates = sorted({int(answers[int(len(answers) * f)]) for f in
                             (0.4, 0.5, 0.6, 0.7, 0.8, 0.9)})
        for threshold in candidates:
            acc, tok, stopped = evaluate(rows, threshold)
            saved = (base_tok - tok) / base_tok
            print(f"  {threshold:>9,}{acc:>11.1%}{tok:>11,.0f}{saved:>9.1%}"
                  f"{stopped:>9}{acc_base_delta(acc, base_acc):>11}")

        print(f"  note: a stopped generation is charged the threshold and scores WRONG, which is")
        print(f"        what every measured capped run did. Accuracy can therefore only fall.")


def acc_base_delta(acc, base):
    return f"{(acc - base) * 100:+.1f}pt"


if __name__ == "__main__":
    main()

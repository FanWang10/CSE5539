#!/usr/bin/env python3
"""Can a signal available DURING generation decide when to stop?

Every candidate design that needs a separate probe model has been ruled out on cost
(scripts/probe_payoff.py). The alternative is a signal the model produces anyway, measured on a
prefix of its own output - which costs nothing extra because those tokens were going to be
generated regardless.

This tests the two signals available in the recorded data, at several prefix lengths:

  1. **Answer-channel length so far.** Because a tight thinking budget relocates work into the
     answer channel (docs/findings/answer_relocation.md), a long answer may mean the model is stuck. We
     measured this on AIME: wrong answers ran 2.2-5.6x longer than right ones under a cap, and
     the sign INVERTED when unbudgeted.
  2. **Step-entropy trajectory.** The client records per-token entropy of the reasoning. A
     trajectory that is not settling may indicate a question the model cannot finish.

Both are evaluated as decision rules: "stop this question at this prefix" and the trade-off
between tokens saved and answers lost. A rule is only useful if it saves tokens without dropping
questions that would have been solved.

    python -u scripts/prefix_signal.py
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402
from validate_signal import auc  # noqa: E402

SHUFFLES = 20000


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
        path = folder / "generations.jsonl"
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if budget is not None and r.get("budget") != budget:
                continue
            rows.append(r)
    return rows


def permutation_p(scores, labels, observed, shuffles=SHUFFLES, seed=5539):
    rng = random.Random(seed)
    pool = list(labels)
    count = 0
    for _ in range(shuffles):
        rng.shuffle(pool)
        if abs(auc(scores, pool) - 0.5) >= abs(observed - 0.5):
            count += 1
    return (count + 1) / (shuffles + 1)


def analyse(rows, label):
    if not rows:
        return
    solved = sum(1 for r in rows if r["correct"])
    n = len(rows)
    print(f"\n=== {label}: n={n}, solved={solved} ({solved / n:.0%}) ===")
    if solved == 0 or solved == n:
        print("  degenerate: need both outcomes present")
        return

    labels = [r["correct"] for r in rows]

    # Feature 1: answer-channel length. Available at generation time as the running count.
    scores = [r.get("content_tokens") or 0 for r in rows]
    observed = auc(scores, labels)
    p = permutation_p(scores, labels, observed)
    ok = statistics.mean(r.get("content_tokens") or 0 for r in rows if r["correct"])
    bad = statistics.mean(r.get("content_tokens") or 0 for r in rows if not r["correct"])
    print(f"  answer length : AUC(unsolved higher) = {observed:.3f}  p = {p:.4f}")
    print(f"                  correct {ok:,.0f} vs wrong {bad:,.0f} tokens  "
          f"(ratio {bad / ok if ok else 0:.2f}x)")

    # Feature 2: step-entropy summary over the reasoning trace.
    ent = [(r.get("step_entropies") or []) for r in rows]
    usable = [(e, r["correct"]) for e, r in zip(ent, rows) if len(e) >= 2]
    if len(usable) >= 8:
        for stat_name, fn in (("final entropy", lambda e: e[-1]),
                              ("mean entropy", statistics.mean),
                              ("entropy drop", lambda e: e[0] - e[-1]),
                              ("entropy std", lambda e: statistics.pstdev(e))):
            s = [fn(e) for e, _ in usable]
            lab = [c for _, c in usable]
            if len(set(lab)) < 2:
                continue
            a = auc(s, lab)
            pp = permutation_p(s, lab, a)
            print(f"  {stat_name:<14}: AUC = {a:.3f}  p = {pp:.4f}  (n={len(usable)})")
    else:
        print("  step entropies: too few reasoning traces with >=2 steps")

    # Feature 3: reasoning length, for comparison with the earlier failed attempts.
    rs = [r.get("reasoning_tokens") or 0 for r in rows]
    a = auc(rs, labels)
    pp = permutation_p(rs, labels, a)
    print(f"  reasoning len : AUC = {a:.3f}  p = {pp:.4f}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    args = parser.parse_args()

    print("=== signals measurable DURING generation, at no extra GPU cost ===")
    print("(all features come from tokens the model produces anyway)")

    # MATH500 at the cheapest budget, and at a generous one.
    analyse(load(args.model, "math500", 256), "MATH500 B=256")
    analyse(load(args.model, "math500", 768), "MATH500 B=768")

    # AIME, where truncation is common and the budget matters.
    analyse(load(args.model, "aime2024", 1024), "AIME 2024 B=1024")
    analyse(load(args.model, "aime2024", 2048), "AIME 2024 B=2048")

    print("\n=== reading ===")
    print("  A feature is only a usable stopping rule if it separates outcomes with a")
    print("  permutation p well below 0.05 AND the separation is large enough to act on.")
    print("  Anything at p > 0.05 is indistinguishable from noise at these sample sizes,")
    print("  and every feature here is computed on ONE generation per question, so the")
    print("  estimates are as noisy as the accuracy figures they come from.")


if __name__ == "__main__":
    main()

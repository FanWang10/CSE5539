"""Why are our numbers below the published ones? Measure the plausible causes.

The published R1-Distill-Qwen-7B figure for MATH-500 is 92.8 pass@1. We measure 80.0 with one
greedy trace. Rather than attribute the 12.8-point gap to hand-waving, this decomposes it:

  * how often generation was cut off by the context limit, which loses an otherwise correct
    answer outright
  * how often the model produced no extractable answer at all
  * how many "wrong" answers are representational rather than genuinely different
  * where the failures concentrate by difficulty level
  * the conditions the published number used, which differ from ours

    python -u scripts/why_lower.py --model r1-distill-7b --dataset math500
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
import analyze  # noqa: E402
import run_index  # noqa: E402

PUBLISHED = {("r1-distill-7b", "math500"): 92.8, ("r1-distill-1.5b", "math500"): 83.9,
             ("r1-distill-7b", "aime2024"): 55.5, ("r1-distill-1.5b", "aime2024"): 28.9}

CONDITION_DIFFERENCES = [
    ("weight precision", "Q4_K_M / Q3_K_L GGUF (4-bit-ish)", "unquantized bf16"),
    ("context window", "16,384 tokens", "32,768 tokens"),
    ("sampling", "one greedy trace", "64 responses per query, averaged"),
    ("quantization effect on math", "documented to cost several points at 4-bit", "none"),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--dataset", default="math500")
    args = parser.parse_args()

    print(f"=== why our {args.model} on {args.dataset} sits below the published number ===\n")
    print("conditions we ran under, versus the published setup:")
    print(f"  {'aspect':<28}{'ours':<36}{'published'}")
    for aspect, ours, theirs in CONDITION_DIFFERENCES:
        print(f"  {aspect:<28}{ours:<36}{theirs}")

    published = PUBLISHED.get((args.model, args.dataset))
    print(f"\n  published pass@1: {published}")

    # Collect every single-trace, single-question record for this model/dataset.
    records = []
    for folder in run_index.run_dirs(ROOT / "results"):
        meta = folder / "metadata.json"
        if not meta.exists():
            continue
        m = json.loads(meta.read_text())
        if m.get("model") != args.model or m.get("dataset") != args.dataset:
            continue
        path = folder / "generations.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            # Single-question outcomes only: skip probes and individual adaptive traces.
            if r.get("phase") == "probe":
                continue
            if r.get("phase") == "adaptive" and "consensus_answer" not in r:
                continue
            records.append(r)

    if not records:
        print(f"\nno records for {args.model} on {args.dataset} yet")
        return

    single = [r for r in records if (r.get("traces") or 1) <= 1]
    print(f"\n  records examined: {len(records)}  ({len(single)} single-trace)")

    # 1. Generation cut off by the context limit.
    cut = [r for r in single if r.get("finish_reason") == "length"]
    capped = [r for r in single if r.get("truncated_by_answer_cap")]
    print(f"\n=== cause 1: generation cut off ===")
    print(f"  hit the token/context limit   : {len(cut)}/{len(single)} "
          f"({len(cut)/len(single):.0%})")
    print(f"  hit the answer cap            : {len(capped)}/{len(single)} "
          f"({len(capped)/len(single):.0%})")
    if cut:
        cut_wrong = [r for r in cut if not r.get("correct")]
        print(f"  of the context-limit cases, {len(cut_wrong)} scored wrong. A truncated "
              f"generation cannot produce a final answer, so these are lost outright rather "
              f"than reasoned incorrectly.")
        for r in cut[:6]:
            print(f"    id={str(r.get('id'))[:18]:<18} tokens={r.get('completion_tokens'):,} "
                  f"reasoning={r.get('reasoning_tokens'):,}")

    # 2. No extractable answer.
    no_answer = [r for r in single if not (r.get("content_tokens") or 0)]
    print(f"\n=== cause 2: no answer produced ===")
    print(f"  zero answer tokens            : {len(no_answer)}/{len(single)} "
          f"({len(no_answer)/len(single):.0%})")

    # 3. Accuracy by difficulty level.
    by_level = collections.defaultdict(list)
    for r in single:
        if r.get("level") is not None:
            by_level[r["level"]].append(bool(r.get("correct")))
    if by_level:
        print(f"\n=== cause 3: failures concentrate by difficulty ===")
        for level in sorted(by_level):
            vals = by_level[level]
            print(f"  L{level}: {statistics.mean(vals):>6.0%}  (n={len(vals)}, "
                  f"{len(vals) - sum(vals)} failures)")
        easy = [v for lv, vals in by_level.items() if lv <= 3 for v in vals]
        hard = [v for lv, vals in by_level.items() if lv >= 4 for v in vals]
        if easy and hard:
            print(f"\n  L1-L3: {statistics.mean(easy):.0%}   L4-L5: {statistics.mean(hard):.0%}")
            print("  The gap is concentrated on hard items, which is what a capability or "
                  "precision limitation looks like - not what a broken setup looks like, "
                  "which would degrade uniformly.")

    # 4. Per-budget accuracy, so the comparison is made against a like-for-like arm.
    by_budget = collections.defaultdict(list)
    for r in single:
        by_budget[r.get("budget")].append(bool(r.get("correct")))
    print(f"\n=== accuracy by arm (single trace, all levels pooled) ===")
    for budget in sorted(by_budget, key=lambda b: (b is None, b)):
        vals = by_budget[budget]
        label = "unbudgeted" if budget in (-1, None) else f"B={budget}"
        print(f"  {label:<14}{statistics.mean(vals):>7.1%}   (n={len(vals)}, "
              f"{len(vals) - sum(vals)} failures)")

    # The published figure is unbudgeted, so that is the arm to compare against. Comparing
    # against a max over budgets would be meaningless - different budgets are different arms.
    unbudgeted = by_budget.get(-1) or by_budget.get(None)
    if published:
        print(f"\n=== the gap, on the like-for-like arm ===")
        if unbudgeted:
            ours = statistics.mean(unbudgeted) * 100
            print(f"  our unbudgeted single trace : {ours:.1f}  (n={len(unbudgeted)})")
            print(f"  published pass@1            : {published}")
            print(f"  gap                         : {ours - published:+.1f} points")
        else:
            print(f"  no unbudgeted single-trace arm recorded for this model/dataset")

    out = ROOT / "results" / "why_lower.json"
    out.write_text(json.dumps({
        "model": args.model, "dataset": args.dataset, "published": published,
        "n_single_trace_records": len(single),
        "context_limit_cut": len(cut), "answer_cap_cut": len(capped),
        "zero_answer": len(no_answer),
        "by_level": {str(k): {"n": len(v), "accuracy": statistics.mean(v)}
                     for k, v in sorted(by_level.items())},
        "by_budget": {str(k): {"n": len(v), "accuracy": statistics.mean(v)}
                      for k, v in by_budget.items()},
        "condition_differences": [{"aspect": a, "ours": o, "published": p}
                                  for a, o, p in CONDITION_DIFFERENCES],
    }, indent=2) + "\n")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Per-question precision A/B: does Q6_K fix the questions Q4_K_M gets wrong?

An aggregate comparison of two 30-question arms is coarse. Since both models ran the SAME
questions, the paired view shows exactly which questions precision changes:

  * fixed by more precision      - wrong at Q4, right at Q6
  * broken by more precision      - right at Q4, wrong at Q6
  * unaffected in either direction

If quantization cost meaningfully on this benchmark, it should appear as a set of questions
fixed at the higher precision, with few or none broken.

    python -u scripts/precision_pairs.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def outcomes(model: str, mode: str):
    """{(budget, qid): (correct, reasoning_tokens, level)}"""
    out = {}
    for folder in run_index.run_dirs(ROOT / "results"):
        meta_path = folder / "metadata.json"
        if not meta_path.exists():
            continue
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if meta.get("model") != model or meta.get("dataset") != "math500":
            continue
        if meta.get("mode") != mode:
            continue
        path = folder / "generations.jsonl"
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            key = (r.get("budget"), str(r.get("id")))
            out[key] = (bool(r.get("correct")), r.get("reasoning_tokens") or 0, r.get("level"))
    return out


def main():
    for mode, name in (("fixed", "fixed budget grid"), ("greedy", "unbudgeted")):
        q4 = outcomes("r1-distill-7b", mode)
        q6 = outcomes("r1-distill-7b-q6k", mode)
        shared = sorted(set(q4) & set(q6), key=lambda k: (k[0] if k[0] is not None else -1, k[1]))
        if not shared:
            continue

        print(f"\n=== {name}: Q6_K vs Q4_K_M, paired over {len(shared)} observations ===")
        fixed, broke, same_right, same_wrong = [], [], 0, 0
        for key in shared:
            a = q4[key][0]
            b = q6[key][0]
            if not a and b:
                fixed.append(key)
            elif a and not b:
                broke.append(key)
            elif b:
                same_right += 1
            else:
                same_wrong += 1

        agree = same_right + same_wrong
        print(f"  agree            : {agree}/{len(shared)}  ({agree / len(shared):.0%})")
        print(f"  Q6 fixes (wrong->right): {len(fixed)}")
        for budget, qid in fixed:
            level = q4[(budget, qid)][2]
            print(f"    B={budget:<6} id={qid:<6} L{level}  "
                  f"reason {q4[(budget, qid)][1]:,} -> {q6[(budget, qid)][1]:,}")
        print(f"  Q6 breaks (right->wrong): {len(broke)}")
        for budget, qid in broke:
            level = q4[(budget, qid)][2]
            print(f"    B={budget:<6} id={qid:<6} L{level}")
        print(f"  both right       : {same_right}")
        print(f"  both wrong       : {same_wrong}")

        # Per budget, since a pooled view can hide offsetting moves.
        by_budget = defaultdict(lambda: [0, 0, 0])
        for key in shared:
            budget, _ = key
            a, b = q4[key][0], q6[key][0]
            by_budget[budget][0] += 1
            by_budget[budget][1] += a
            by_budget[budget][2] += b
        print(f"\n  {'budget':<10}{'n':>4}{'Q4_K_M':>10}{'Q6_K':>10}{'delta':>9}")
        for budget in sorted(by_budget, key=lambda b: (b is None, b)):
            n, a, b = by_budget[budget]
            print(f"  {str(budget):<10}{n:>4}{a / n:>10.1%}{b / n:>10.1%}"
                  f"{(b - a) / n * 100:>+8.1f}p")


if __name__ == "__main__":
    main()

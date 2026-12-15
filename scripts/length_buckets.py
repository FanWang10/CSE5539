#!/usr/bin/env python3
"""Is our flat accuracy curve an average of two opposing effects?

Our headline insensitivity result says accuracy barely moves across an eight-point thinking-budget
grid. But a budget moves the DISTRIBUTION of reasoning lengths, and the model-card evidence below
suggests length and correctness are related non-monotonically: the Coder390 card reports GPQA accuracy
by reasoning-length bucket falling from 80/85 correct below 2K tokens to 3/7 at 48K+, while the
shortest bucket on LCB is likewise near-perfect.

If that holds here, then "accuracy is flat in the budget" can be two things:
  (a) each question's accuracy really is insensitive, or
  (b) questions that get shorter get worse while questions that get longer get better, and the
      average cancels.

Those have opposite implications. (a) supports our diagnostic claim that a budget is a
channel-structure knob rather than an accuracy knob. (b) would mean budgeting is MIXING effects and
the average hides it - a finding we would have missed by reporting only the mean.

This is computable on data we already have, so it costs nothing and it can falsify our own headline.

    python -u scripts/length_buckets.py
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

# The bucket edges from the Coder390 model card, so our table is directly comparable to theirs.
EDGES = [0, 2000, 12000, 24000, 48000, float("inf")]
LABELS = ["<2K", "2-12K", "12-24K", "24-48K", ">=48K"]


def bucket(tok):
    for i in range(len(EDGES) - 1):
        if EDGES[i] <= tok < EDGES[i + 1]:
            return LABELS[i]
    return LABELS[-1]


def load(model, dataset="math500", seed=7781, cap=40000, modes=("fixed", "greedy")):
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in modes:
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return defaultdict(list, {k: v for k, v in out.items() if len(v) >= 60})


print("=" * 96)
print("ACCURACY BY REASONING-LENGTH BUCKET  (bucket edges from the Coder390 model card)")
print("=" * 96)

for model in ("qwen3-4b", "r1-distill-7b"):
    arms = load(model)
    if len(arms) < 3:
        continue
    print(f"\n### {model} / MATH500\n")
    print(f"  {'budget':>10}{'n':>5}{'acc':>8}   " +
          "".join(f"{lab:>11}" for lab in LABELS))
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        recs = arms[b]
        a = sum(bool(r.get("correct")) for r in recs) / len(recs)
        cells = []
        for lab in LABELS:
            g = [r for r in recs if bucket(r.get("reasoning_tokens") or 0) == lab]
            cells.append(f"{sum(bool(r.get('correct')) for r in g)}/{len(g)}" if g else "-")
        print(f"  {str(b):>10}{len(recs):>5}{a:>8.1%}   " +
              "".join(f"{c:>11}" for c in cells))

    # The decisive question: across budgets, do questions that get SHORTER lose accuracy while
    # questions that get LONGER gain it?
    print(f"\n  Does the budget move questions in OPPOSITE directions?")
    budgets = sorted(x for x in arms if x != "unbudgeted")
    if len(budgets) >= 3:
        lo, hi = budgets[0], budgets[-1]
        # Per-question, since the arms share the question set.
        by_lo = {str(r["id"]): r for r in arms[lo]}
        by_hi = {str(r["id"]): r for r in arms[hi]}
        shared = sorted(set(by_lo) & set(by_hi))
        shorter = [i for i in shared
                   if (by_hi[i].get("reasoning_tokens") or 0) < (by_lo[i].get("reasoning_tokens") or 0)]
        longer = [i for i in shared
                  if (by_hi[i].get("reasoning_tokens") or 0) > (by_lo[i].get("reasoning_tokens") or 0)]
        print(f"    B={lo} -> B={hi}, {len(shared)} shared questions")
        for label, ids in (("got SHORTER", shorter), ("got LONGER", longer)):
            if not ids:
                continue
            a_lo = sum(bool(by_lo[i].get("correct")) for i in ids) / len(ids)
            a_hi = sum(bool(by_hi[i].get("correct")) for i in ids) / len(ids)
            print(f"      {label:<12} n={len(ids):>4}  acc {a_lo:.1%} -> {a_hi:.1%} "
                  f"({(a_hi - a_lo) * 100:+.1f} pts)")

    # Within a budget, is accuracy related to length at all?
    print(f"\n  Within-budget: correlation between reasoning length and correctness")
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        recs = arms[b]
        lens = [r.get("reasoning_tokens") or 0 for r in recs]
        corr_flag = [bool(r.get("correct")) for r in recs]
        if len(set(corr_flag)) < 2 or len(set(lens)) < 2:
            continue
        ml, mc = statistics.mean(lens), statistics.mean(corr_flag)
        num = sum((x - ml) * (y - mc) for x, y in zip(lens, corr_flag))
        den = (sum((x - ml) ** 2 for x in lens) * sum((y - mc) ** 2 for y in corr_flag)) ** 0.5
        r_ = num / den if den else 0.0
        med_correct = statistics.median([r.get("reasoning_tokens") or 0 for r in recs
                                         if r.get("correct")]) if any(corr_flag) else float("nan")
        med_wrong = statistics.median([r.get("reasoning_tokens") or 0 for r in recs
                                       if not r.get("correct")]) if not all(corr_flag) else float("nan")
        print(f"    B={str(b):>10}  r={r_:+.3f}   median reasoning: correct {med_correct:,.0f}"
              f"  wrong {med_wrong:,.0f}")

print("\n" + "=" * 96)
print("""READING. If the buckets are flat within every budget, the insensitivity result is about the
model: a budget really is a channel knob. If the buckets slope - accuracy falling as reasoning grows -
then our flat AVERAGE is two effects cancelling, and the honest claim is weaker than we stated. Both
outcomes are reportable, and only one of them is what the paper currently says.""")

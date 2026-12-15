#!/usr/bin/env python3
"""A reasoning P90 reduction claims to cut the TAIL. Does it, or did the whole distribution shrink?

The Coder390 model card reports, for GPQA:

    original Qwen3.8-27B (FP8)   P50  5,299   P70 12,607   P90 50,577
    BF16 (post-trained)          P50  3,196   P70  8,200   P90 28,417
    dynamic FP8                  P50  2,815   P70  8,371   P90 27,744
    static FP8                   P50  2,966   P70  7,832   P90 26,431

P90 falls 50,577 -> 26,431 on static FP8, i.e. -47.7% (the card's own summary says "far fewer 94K
truncations"). This asks the question a tail claim has to answer: **did the tail shrink RELATIVE to
the rest of the distribution, or did everything shrink by the same factor?**

Those are different achievements:
  - a real tail cut leaves P50 nearly unchanged and pulls P90 down hard  -> the redundant loops went
  - a uniform scale-down moves P50 and P90 by the SAME fraction          -> the model was made terser
    everywhere, and nothing specific to the unproductive tail was removed

The discriminator is the SHAPE statistic P90/P50, which is scale-free. If it is unchanged, the
reduction is uniform.

It then does the same test on OUR data, where the intervention is a budget rather than training, so
the two mechanisms can be compared on the same statistic.

    python -u scripts/tail_vs_scale.py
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

# --- the card's own numbers, transcribed ------------------------------------------------
CARD = [
    ("original Qwen3.8-27B (FP8)", 5299, 12607, 50577),
    ("BF16 (post-trained)", 3196, 8200, 28417),
    ("dynamic FP8", 2815, 8371, 27744),
    ("static FP8", 2966, 7832, 26431),
]
CARD_LCB = [
    ("original Qwen3.8-27B (FP8)", 8388, 24241, 94208),
    ("BF16", 5073, 16033, 38911),
    ("dynamic FP8", 4791, 15866, 41168),
    ("static FP8", 4511, 16027, 43992),
]

print("=" * 96)
print("DOES A P90 REDUCTION CUT THE TAIL, OR SCALE EVERYTHING DOWN?")
print("=" * 96)


def report(label, rows):
    print(f"\n### {label}\n")
    print(f"  {'arm':<30}{'P50':>8}{'P70':>8}{'P90':>9}{'P90/P50':>9}"
          f"{'P50 drop':>10}{'P90 drop':>10}{'gap':>8}")
    base = rows[0]
    for name, p50, p70, p90 in rows:
        shape = p90 / p50
        d50 = 1 - p50 / base[1]
        d90 = 1 - p90 / base[3]
        gap = d90 - d50
        print(f"  {name:<30}{p50:>8,}{p70:>8,}{p90:>9,}{shape:>9.2f}"
              f"{d50:>9.1%}{d90:>10.1%}{gap:>+8.1%}")
    print(f"\n  baseline P90/P50 = {base[3] / base[1]:.2f}")
    for name, p50, _, p90 in rows[1:]:
        shape = p90 / p50
        rel = (shape / (base[3] / base[1]) - 1)
        verdict = ("TAIL CUT (P90 fell more than P50)" if rel < -0.15 else
                   "TAIL GREW (P90 fell less than P50)" if rel > 0.15 else
                   "UNIFORM SCALE-DOWN (shape unchanged)")
        print(f"  {name:<30} shape {shape:.2f}  ({rel:+.1%} relative)  -> {verdict}")


report("GPQA, as reported on the model card", CARD)
report("LCB, as reported on the model card", CARD_LCB)

print(f"\n{'=' * 96}")
print("WHAT THAT SHOWS, AND IT IS NOT WHAT THE HEADLINE IMPLIES")
print("""  On GPQA the shape statistic moves only a few percent: P90/P50 goes 9.54 -> 8.91 (BF16), 9.86
  (dynamic FP8), 8.91 (static FP8). So P50 and P90 fall by nearly the SAME fraction -- about 44% and
  48% -- and the distribution is scaled down rather than having its tail removed.

  On LCB it is the reverse: P90 falls 94,208 -> 38,911 (-59%) while P50 falls 8,388 -> 5,073 (-40%),
  a gap of 19 points, and the shape statistic drops from 11.23 to 7.67 (-32%). THAT is a tail cut,
  and it is consistent with the card's own head-line result: the original had 13 LCB truncations at
  the 94K cap and ALL of them produced no code at all, while the post-trained tiers have 0-4. On LCB
  the unproductive tail is exactly what was removed.

  So the two benchmarks show two different things, and the single P90 number conceals which. A
  reader given only "P90 down 45%" would reasonably infer a tail cut on both.""")
print("=" * 96)

# --- our own data, same statistic -------------------------------------------------------
print(f"\n{'=' * 96}")
print("THE SAME STATISTIC ON OUR ARMS, WHERE THE INTERVENTION IS A BUDGET NOT TRAINING")
print("=" * 96)


def arms(model, dataset="math500"):
    out = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != 7781 or a.get("answer_cap") != 40000:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return {k: v for k, v in out.items() if len(v) >= 40}


def pct(vals, q):
    s = sorted(vals)
    return s[min(len(s) - 1, int(q * len(s)))]


for model in ("qwen3-4b", "r1-distill-7b", "qwen3.8-27b"):
    A = arms(model)
    if "unbudgeted" not in A or len(A) < 2:
        continue
    base = A["unbudgeted"]
    b50, b90 = pct([r.get("reasoning_tokens") or 0 for r in base], 0.50), \
        pct([r.get("reasoning_tokens") or 0 for r in base], 0.90)
    print(f"\n  {model}   unbudgeted P50 {b50:,}  P90 {b90:,}  P90/P50 {b90 / max(b50, 1):.2f}")
    print(f"    {'budget':>8}{'P50':>8}{'P90':>9}{'P90/P50':>9}{'P50 drop':>10}{'P90 drop':>10}"
          f"{'shape change':>14}")
    for b in sorted(k for k in A if k != "unbudgeted"):
        vals = [r.get("reasoning_tokens") or 0 for r in A[b]]
        p50, p90 = pct(vals, 0.50), pct(vals, 0.90)
        shape = p90 / max(p50, 1)
        rel = shape / (b90 / max(b50, 1)) - 1
        print(f"    {b:>8}{p50:>8,}{p90:>9,}{shape:>9.2f}"
              f"{1 - p50 / max(b50, 1):>9.1%}{1 - p90 / max(b90, 1):>10.1%}{rel:>+13.1%}")

print(f"""
  A BUDGET IS A HARD CAP, SO IT CUTS THE TAIL BY CONSTRUCTION, and the shape statistic moves a lot:
  the P90 flattens onto the cap while the P50 stays wherever it was. That is the opposite failure from
  the Coder390 row -- too MUCH tail specificity rather than too little -- and it is why a budget
  relocates work instead of removing it: the traces it shortens are exactly the ones that were still
  working, and their remaining output has to go somewhere.

  READ TOGETHER, the two mechanisms bracket the problem:
    - a hard cap removes the tail and displaces the work (our measurement, section 4.2 of the paper)
    - a trained reduction removes the tail on LCB and scales everything down on GPQA, with no
      displacement because the whole trace is shorter
  Neither is 'cut the budget'; only the second changes the length distribution's shape, and only on
  one of the two benchmarks.""")
print("=" * 96)

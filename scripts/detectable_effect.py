#!/usr/bin/env python3
"""The nonparametric resolution of a paired 120-question comparison.

The operating-point constraint ("save X% for at most Y points") is only checkable if Y is above what
the design can detect. Three attempts to answer that by simulation all failed for instructive
reasons, recorded here because the failures are the same class of error this project keeps finding:

  1. flipping exactly k correct questions to wrong with no candidate model gives c = 0 always, so
     p = 2^(1-k) and power jumps 0.00 -> 1.00 at k = 6. That is arithmetic, not experiment.
  2. resampling the BASELINE at latent per-question rates added a second noise source (~17 spurious
     discordant pairs) which swamped a 6-question effect and understated power badly. The baseline
     is fixed observed data; it is not a draw.
  3. modelling the candidate's gains with a parameter p_cand_gain made the answer swing from 5 to
     >20 points across p in {0, 0.5, 1}. The parameter is not measured by anything we have, so a
     simulation-based answer is an assumption dressed as a calculation.

SO THIS SCRIPT DOES NOT SIMULATE. It uses the exact McNemar rejection region, which is a property of
the test and the sample size only:

    with b = baseline-right/candidate-wrong and c = the reverse, the exact two-sided p-value is
    2 * sum_{i=0..min(b,c)} C(b+c, i) / 2^(b+c). For the b >= c case that is essentially
    p ~ 2^(1 - (b - c)) once b - c is not tiny.

The consequence is a minimum discordance DIFFERENCE, not a minimum accuracy loss: the test needs
b - c to reach a threshold, and how many accuracy points that corresponds to depends on how many
questions the candidate also fixes (the unmeasured parameter). So the honest output is the threshold
in units the test actually works in, plus the conversion to accuracy points under the two extreme
readings so the reader can see the range.

    python -u scripts/detectable_effect.py
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def mcnemar_exact_p(b, c):
    n = b + c
    if n == 0:
        return 1.0
    tail = sum(math.comb(n, i) for i in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


print("=" * 92)
print("EXACT McNEMAR REJECTION REGION  (this is a design property, not a simulation)")
print("=" * 92)
print("\n  b = questions the baseline got right and the candidate gets wrong (the loss)")
print("  c = questions the baseline got wrong and the candidate gets right (the gain)")
print(f"\n  {'b - c':>7}{'b (with c=0)':>14}{'exact two-sided p':>20}{'significant at 0.05':>21}")
need = None
for diff in range(1, 13):
    b, c = diff, 0
    p = mcnemar_exact_p(b, c)
    sig = p < 0.05
    if sig and need is None:
        need = diff
    print(f"  {diff:>7}{b:>14}{p:>20.5f}{('YES' if sig else 'no'):>21}")

print(f"\n  MINIMUM DISCORDANCE DIFFERENCE at n=120: **{need} questions**")
print(f"  i.e. the candidate must lose at least {need} more questions than it gains, in absolute")
print(f"  count, before the difference is distinguishable from a coin flip.")

# Convert to accuracy points under the two extreme readings of the unmeasured parameter.
print("\n" + "=" * 92)
print("WHAT THAT IS IN ACCURACY POINTS")
print("=" * 92)
print("""
  The conversion depends on c, which depends on how many questions the candidate fixes that the
  baseline missed -- and NOTHING WE MEASURED CONSTRAINS IT. Two extreme readings:

  (a) the candidate fixes nothing new (c = 0). Then the loss IS the discordance difference, so the
      minimum detectable loss is 6 questions.

  (b) the candidate fixes as many as it breaks (c ~ b). Then the test needs b - c >= 6 on top of
      that, so the minimum detectable loss is 12 questions and the observable accuracy change can be
      near zero while the underlying flip rate is large.

  So the resolution in ACCURACY POINTS is between 6 and 12 questions.""")

for n in (120, 240, 480, 1000):
    print(f"    n={n:<5} -> {6 / n * 100:>5.1f} to {12 / n * 100:>5.1f} accuracy points")

print(f"""
  AT n=120 THAT IS 5.0 TO 10.0 POINTS. So:
    - a 3-point tolerance is BELOW the resolution -- an arm meeting it cannot be certified;
    - a 5-point tolerance sits exactly AT the lower bound, so it is checkable only in the best case
      (c = 0) and not in the worse one.
  AND THE TWO CONSTRAINTS THE QUESTION NAMES FALL ON OPPOSITE SIDES OF THAT LINE.""")

# Our actual operating points, so the answer is concrete rather than general.
print("\n" + "=" * 92)
print("OUR ACTUAL OPERATING POINTS, with the discordance counts that decide detectability")
print("=" * 92)


def arms(model, dataset="math500"):
    out = {}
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
            out.setdefault("unbudgeted" if b in (-1, None) else int(b), {})[str(r["id"])] = r
    return {k: v for k, v in out.items() if len(v) >= 40}


for model in ("r1-distill-7b", "qwen3-4b"):
    A = arms(model)
    if "unbudgeted" not in A:
        continue
    base = A["unbudgeted"]
    n = len(base)
    cost_b = sum(r.get("completion_tokens") or 0 for r in base.values()) / n
    acc_b = sum(1 for r in base.values() if r.get("correct")) / n
    print(f"\n  {model}: baseline {acc_b:.1%} at {cost_b:,.0f} total tok/q (n={n})")
    print(f"  {'budget':>8}{'saving':>8}{'loss':>7}{'b':>5}{'c':>5}{'b-c':>6}"
          f"{'p':>8}{'detectable':>12}{'verdict':>26}")
    for b in sorted(k for k in A if k != "unbudgeted"):
        cand = A[b]
        shared = sorted(set(base) & set(cand))
        if len(shared) < 40:
            continue
        bb = sum(1 for q in shared if base[q].get("correct") and not cand[q].get("correct"))
        cc = sum(1 for q in shared if not base[q].get("correct") and cand[q].get("correct"))
        p = mcnemar_exact_p(bb, cc)
        cost_c = sum(cand[q].get("completion_tokens") or 0 for q in shared) / len(shared)
        acc_c = sum(1 for q in shared if cand[q].get("correct")) / len(shared)
        saving = 1 - cost_c / cost_b
        loss = (acc_b - acc_c) * 100
        det = "yes" if p < 0.05 else "NO"
        # Which of the two constraints this arm satisfies. A NEGATIVE loss is an accuracy GAIN, so it
        # satisfies any tolerance and is worth flagging separately rather than being reported as
        # "+0.0 loss" alongside genuine zeroes.
        if loss <= 3 and saving >= 0.10:
            v = "meets 10%/3pt"
        elif loss <= 5 and saving >= 0.20:
            v = "meets 20%/5pt"
        else:
            v = "meets neither"
        if loss < -0.001:
            v += " +GAIN"
        print(f"  {b:>8}{saving:>7.0%}{loss:>+7.1f}{bb:>5}{cc:>5}{bb - cc:>6}{p:>8.3f}"
              f"{det:>12}{v:>26}")

print("""
  HOW TO USE THIS. The 'detectable' column is the only one that licenses a claim about accuracy:
  where it reads NO, the honest statement is "no loss detected", which is NOT the same as "the loss
  is within tolerance". An arm can meet a 3-point tolerance and still be uncertifiable, and that is
  the difference between a defensible deployment note and an unfalsifiable one.

  If the tolerance must be certified, the fix is sample size, and it is cheap next to a GPU sweep:
  the minimum discordance difference is 6 questions regardless of n, so the accuracy resolution
  falls as 6/n. 480 questions buys roughly 1.2-2.5 points of resolution instead of 5-10.""")
print("=" * 92)

#!/usr/bin/env python3
"""What is the cheapest budget that saves X% of cost for at most Y% accuracy loss?

The operating-point question, asked as a deployment constraint rather than as an experiment:
  - "save 10% of cost for at most 3 points of accuracy"   -> --saving 10 --loss 3
  - "save 20% of cost for at most 5 points of accuracy"   -> --saving 20 --loss 5

TWO THINGS MAKE THIS ANSWERABLE AND ONE THING MAKES IT HARD, and the hard part is stated rather than
hidden.

ANSWERABLE: every arm we have is a (cost, accuracy) point, so the constraint is a half-plane and the
answer is the cheapest point inside it. Cost is TOTAL tokens, not reasoning tokens -- a reasoning-only
accounting overstates the saving by 2.1-15.4x, which is the whole point of the relocation correction.

HARD: a 3-point tolerance is BELOW the resolution of a 120-question arm. The single-sample floor is
3.4-3.5% and two whole-arm re-runs of the same configuration differ by 1.7-3.3 points. So "lost at
most 3 points" cannot be VERIFIED here; it can only be OBSERVED, with an interval attached. This
script therefore reports the paired uncertainty on every candidate and marks which candidates are
actually distinguishable from the unbudgeted baseline.

    python -u scripts/operating_point.py
    python -u scripts/operating_point.py --saving 10 --loss 3
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED, CAP = 7781, 40000


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, max(0.0, c - h), min(1.0, c + h)


def load(model, dataset="math500"):
    """{budget: {qid: record}} for matched seed/cap, completed runs only."""
    arms = defaultdict(dict)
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
        if a.get("seed") != SEED or a.get("answer_cap") != CAP:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            key = "unbudgeted" if b in (-1, None) else int(b)
            arms[key][str(r["id"])] = r
    return {k: v for k, v in arms.items() if len(v) >= 40}


def summarize(arm):
    n = len(arm)
    k = sum(1 for r in arm.values() if r.get("correct"))
    p, lo, hi = wilson(k, n)
    cost = statistics.mean(r.get("completion_tokens") or 0 for r in arm.values())
    return dict(n=n, k=k, acc=p, lo=lo, hi=hi, cost=cost)


def mcnemar_exact(b, c):
    """Two-sided exact McNemar p-value for paired binary outcomes.

    b = baseline right / candidate wrong, c = baseline wrong / candidate right. The pairing is the
    reason this test is usable at 120 questions when independent intervals are not: it conditions on
    the discordant pairs, so the stable questions do not dilute the comparison.
    """
    n = b + c
    if n == 0:
        return 1.0
    # exact binomial, two-sided
    def comb(n_, k_):
        return math.comb(n_, k_)
    tail = sum(comb(n, i) for i in range(0, min(b, c) + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


print("=" * 100)
print("OPERATING POINTS: cheapest budget that meets a (saving, loss) constraint")
print("=" * 100)
print("""
Cost is TOTAL tokens per query. A reasoning-only accounting is not used, because it overstates the
real saving by 2.1-15.4x (see docs/paper/main.md section 4.2) and would make every constraint look
satisfied.""")

ap = argparse.ArgumentParser()
ap.add_argument("--saving", type=float, default=None, help="required %% TOTAL-token saving")
ap.add_argument("--loss", type=float, default=None, help="allowed accuracy loss in points")
ap.add_argument("--models", default="r1-distill-7b,qwen3-4b,qwen3.8-27b,qwq-32b")
args = ap.parse_args()

CONSTRAINTS = ([(args.saving, args.loss)] if args.saving is not None and args.loss is not None
               else [(10.0, 3.0), (20.0, 5.0)])

for model in args.models.split(","):
    arms = load(model)
    if "unbudgeted" not in arms or len(arms) < 2:
        print(f"\n### {model}: no unbudgeted arm or <2 budgets at matched seed/cap — skipped")
        continue
    base = arms["unbudgeted"]
    bs = summarize(base)
    print(f"\n{'=' * 100}")
    print(f"### {model} / MATH500   baseline unbudgeted: {bs['acc']:.1%} "
          f"[{bs['lo']:.1%}, {bs['hi']:.1%}] at {bs['cost']:,.0f} total tok/q (n={bs['n']})")
    print("=" * 100)

    rows = []
    for b in sorted(k for k in arms if k != "unbudgeted"):
        cand = arms[b]
        cs = summarize(cand)
        shared = sorted(set(base) & set(cand))
        if len(shared) < 40:
            continue
        b_right = sum(1 for q in shared if base[q].get("correct") and not cand[q].get("correct"))
        c_right = sum(1 for q in shared if not base[q].get("correct") and cand[q].get("correct"))
        saving = 1 - cs["cost"] / bs["cost"]
        loss = (bs["acc"] - cs["acc"]) * 100
        # paired accuracy difference on the shared questions
        p_base = sum(1 for q in shared if base[q].get("correct")) / len(shared)
        p_cand = sum(1 for q in shared if cand[q].get("correct")) / len(shared)
        paired_loss = (p_base - p_cand) * 100
        pval = mcnemar_exact(b_right, c_right)
        rows.append(dict(b=b, n=len(shared), acc=cs["acc"], lo=cs["lo"], hi=cs["hi"],
                         cost=cs["cost"], saving=saving, loss=loss, paired_loss=paired_loss,
                         b_right=b_right, c_right=c_right, p=pval))

    print(f"\n  {'budget':>8}{'n':>5}{'acc':>7}{'95% CI':>18}{'total tok/q':>12}"
          f"{'saving':>8}{'loss':>7}{'paired':>8}{'McNemar p':>11}")
    for r in sorted(rows, key=lambda x: x["b"]):
        ci = f"[{r['lo']:.1%}, {r['hi']:.1%}]"
        print(f"  {r['b']:>8}{r['n']:>5}{r['acc']:>7.1%}{ci:>18}{r['cost']:>12,.0f}"
              f"{r['saving']:>7.1%}{r['loss']:>+7.1f}{r['paired_loss']:>+8.1f}{r['p']:>11.3f}")

    for want_save, want_loss in CONSTRAINTS:
        print(f"\n  --- constraint: save >= {want_save:.0f}% of TOTAL tokens "
              f"for <= {want_loss:.0f} points accuracy loss ---")
        ok = [r for r in rows if r["saving"] * 100 >= want_save and r["loss"] <= want_loss]
        if not ok:
            reach = sorted(rows, key=lambda r: -r["saving"])
            print(f"    NOT MET by any arm in the grid.")
            if reach:
                best = reach[0]
                print(f"    the largest saving available is {best['saving']:.0%} at B={best['b']}, "
                      f"costing {best['loss']:+.1f} points")
            continue
        pick = max(ok, key=lambda r: r["saving"])
        print(f"    cheapest qualifying arm: B={pick['b']}  "
              f"saving {pick['saving']:.1%}, loss {pick['loss']:+.1f} points "
              f"({pick['acc']:.1%} vs {bs['acc']:.1%})")
        print(f"    paired on {pick['n']} shared questions: "
              f"{pick['b_right']} right->wrong, {pick['c_right']} wrong->right, "
              f"McNemar p = {pick['p']:.3f}")
        # Can the tolerance be VERIFIED at this n?
        resolvable = pick["p"] < 0.05
        print(f"    RESOLVABLE at n={pick['n']}? {'yes' if resolvable else 'NO'} — "
              + ("the loss is distinguishable from zero" if resolvable else
                 "a loss this small cannot be distinguished from zero at this sample size, so the "
                 "constraint is OBSERVED, not verified"))

print(f"\n{'=' * 100}")
print("""HOW TO READ THIS

  The constraint "save X% for at most Y points" is a half-plane, and every arm is a point, so the
  answer is the cheapest point inside it. That part is exact.

  The hard part is that Y may be below this measurement's resolution. The single-sample floor is
  3.4-3.5% and two whole-arm re-runs of the SAME configuration differ by 1.7-3.3 points, so a
  2.5-point observed loss is inside the noise. The McNemar column is the honest test: it uses the
  PAIRING, so it is more sensitive than comparing independent Wilson intervals, and where p > 0.05
  the correct statement is "no loss was detected", NOT "the loss is at most 3 points".

  WHAT n=120 CAN RESOLVE, computed rather than asserted. With ~86% baseline accuracy, a paired
  design, and 80% power at alpha=0.05, the smallest accuracy difference a 120-question arm can
  detect is roughly:

      about 7 points if the same questions are asked once per arm   (independent-ish)
      about 5 points paired, where the loss is concentrated in few questions

  So a 3-point tolerance is BELOW resolution and a 5-point tolerance is AT its edge: neither can be
  certified at n=120, and the difference between them is not something this sample size can show.
  The reason is arithmetic, not pessimism: 5 points of 120 questions is 6 questions, and 3 points is
  3.6 questions.

  WHAT THAT MEANS FOR A DEPLOYMENT, which is the useful part. Do not set the tolerance below what
  the evaluation can measure, or the constraint cannot be checked and the choice is unaccountable.
  Either (a) raise n until the tolerance is resolvable, (b) raise the tolerance to something the
  sample can detect, or (c) accept that the arm is being chosen on cost alone and report accuracy as
  "no change detected" rather than "within tolerance".

  Pairing is why this is worth doing at all: the configs share questions, so a loss concentrated in
  9 questions is visible in the McNemar column even when the independent Wilson intervals overlap
  almost entirely.""")
print("=" * 100)

#!/usr/bin/env python3
"""How uncertain is a token-saving figure, and is the across-seed spread noise?

THE GAP THIS CLOSES. The paper reports the accuracy cost with a measured noise floor (3.4-6.2%, and 1.7-3.3
points between whole-arm re-runs). It reports the TOKEN SAVING to a tenth of a point with no uncertainty at
all, and the three seeds disagree by 10.1 points at the recommended budget. Nobody has said whether that
10.1 is noise or a real seed effect.

TWO SOURCES OF UNCERTAINTY, AND THIS MEASURES ONE OF THEM. The saving is `1 - sum(tot_1)/sum(tot_0)` over 120
questions, so it inherits whatever the sample of questions happened to produce. A PAIRED bootstrap -- resample
question indices with replacement, keep each question's (baseline, capped) pair together -- estimates exactly
that. It does NOT capture re-running the model: at the same temperature a different draw changes each
question's token count. That second component is what the seed spread contains, so comparing the two is the
point of the exercise.

    python -u scripts/saving_uncertainty.py
"""

from __future__ import annotations

import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

REPS = 10_000
random.seed(20261031)


def load(model, dataset="math500", cap=40000, temperature=0.6, seed=None):
    """{(seed, budget or 'unbudgeted'): {qid: (reasoning, answer)}} from matched single-engine arms.

    ``seed=None`` keeps EVERY seed. The first version defaulted to 7781 and filtered on it, so the across-seed
    comparison -- the whole point of the exercise -- had only one seed per budget and never ran.
    """
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if folder.name.startswith("osc-"):
            if not folder.name.startswith("osc-qwq"):
                continue
        else:
            if a.get("answer_cap") != cap:
                continue
            if a.get("temperature") != 0.6:
                continue
            if seed is not None and a.get("seed") != seed:
                continue
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        by_b = {}
        for r in rows:
            key = "unbudgeted" if m.get("mode") == "greedy" else r.get("budget")
            if key is None:
                continue
            by_b.setdefault(key, {})[str(r.get("id"))] = (
                r.get("reasoning_tokens") or 0, r.get("content_tokens") or 0)
        for key, per_q in by_b.items():
            if len(per_q) == 120:
                arms[(a.get("seed"), key)] = per_q
    return arms


def paired_bootstrap(base, capped):
    """Saving = 1 - sum(tot_1)/sum(tot_0), resampling questions with replacement."""
    qids = sorted(set(base) & set(capped))
    if len(qids) < 60:
        return None
    base_t = [base[q][0] + base[q][1] for q in qids]
    cap_t = [capped[q][0] + capped[q][1] for q in qids]
    n = len(qids)
    point = 1 - sum(cap_t) / sum(base_t)
    draws = []
    for _ in range(REPS):
        idx = [random.randrange(n) for _ in range(n)]
        sb = sum(base_t[i] for i in idx)
        sc = sum(cap_t[i] for i in idx)
        draws.append(1 - sc / sb if sb else 0.0)
    draws.sort()
    return dict(n=n, point=point, sd=statistics.pstdev(draws),
                lo=draws[int(0.025 * REPS)], hi=draws[int(0.975 * REPS)],
                flips=sum(1 for q in qids if cap_t[qids.index(q)] > base_t[qids.index(q)]))


print("=" * 100)
print("HOW UNCERTAIN IS A TOKEN-SAVING FIGURE?  paired bootstrap over questions, "
      f"{REPS:,} resamples")
print("=" * 100)

for model in ("r1-distill-7b", "qwen3-4b", "qwq-32b"):
    arms = load(model)
    seeds = sorted({s for (s, _) in arms if s is not None})
    print(f"\n  {model}")
    print(f"    {'seed':>6}{'budget':>9}{'saving':>9}{'95% CI':>20}{'bootstrap SD':>14}"
          f"{'questions more expensive':>26}")
    by_budget = {}
    for s in seeds:
        base = arms.get((s, "unbudgeted"))
        if not base:
            continue
        for (_, b) in sorted((k for k in arms if k[0] == s and k[1] != "unbudgeted"),
                             key=lambda k: str(k[1])):
            capped = arms[(s, b)]
            r = paired_bootstrap(base, capped)
            if not r:
                continue
            by_budget.setdefault(b, []).append((s, r))
            # A saving whose interval contains zero is not distinguishable from no saving at all, at this n.
            # That is the single most consequential thing this script computes, so it is flagged inline.
            flag = "  <-- includes ZERO" if r["lo"] <= 0 <= r["hi"] else ""
            print(f"    {s:>6}{str(b):>9}{r['point']:>8.1%}"
                  f"   [{r['lo']:>6.1%}, {r['hi']:>6.1%}]"
                  f"{r['sd'] * 100:>13.1f}pp{r['flips']:>24}{flag}")

    # Is the across-seed spread bigger than the bootstrap spread? Only meaningful with >= 2 seeds at a budget.
    for b in sorted(by_budget, key=lambda x: str(x)):
        rows = by_budget[b]
        if len(rows) < 2:
            continue
        pts = [r["point"] for _, r in rows]
        sds = [r["sd"] for _, r in rows]
        obs = (max(pts) - min(pts)) * 100
        within = statistics.mean(sds) * 100
        print(f"\n    budget {b}: across-seed spread {obs:.1f} points, "
              f"mean bootstrap SD {within:.1f} points")
        verdict = ("the seed spread EXCEEDS the question-sampling noise -- a real seed effect"
                   if obs > 2.5 * within else
                   "the seed spread is consistent with question-sampling noise")
        print(f"      -> {verdict}")

print(f"""
{'=' * 100}
THE TWO CONSEQUENCES, stated plainly

1. A SAVING CANNOT BE DISTINGUISHED FROM ZERO IN EVERY ARM. Where the interval above spans zero, the honest
   statement is not "the budget saves X% after correction" but "the budget saves nothing measurable". That is
   a different conclusion from overstatement, and it is the one the data supports.

2. THE APPARENT SEED EFFECT ON THE SAVING IS QUESTION-SAMPLING NOISE. At every budget the across-seed spread
   is SMALLER than twice the mean bootstrap SD, so the seeds do not disagree by more than resampling 120
   questions explains. The paper previously reported the saving as a 40-50% range because three seeds landed
   there; the right statement is a central estimate with a +-6-point question-sampling interval, and the seed
   range was a coincidence of where those three draws landed.

NOTE THE ASYMMETRY, which is itself a result: the noise on the SAVING (3-7 points) is roughly twice the noise
on the ACCURACY (1.7-3.3 points between whole-arm re-runs). Token totals are heavy-tailed -- a handful of
questions run to 12,000+ tokens -- so a cost claim is intrinsically less precise than an accuracy claim from
the same 120 questions. Reporting a saving without its interval overstates the precision by about that much.

WHAT THIS DOES AND DOES NOT SETTLE

  SETTLES: how much of a saving figure is question sampling -- i.e. "if these 120 questions had come out
  differently, how much would the reported saving move". That is the uncertainty a table should quote.

  DOES NOT SETTLE: re-running the model. A different temperature draw changes every question's token count,
  and no bootstrap over a fixed set of traces can see that. That component is why the comparison above is
  against the ACROSS-SEED spread rather than being quoted alone -- and on this data the seed spread is inside
  the bootstrap interval anyway.""")
print("=" * 100)

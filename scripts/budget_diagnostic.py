#!/usr/bin/env python3
"""Is this model's reasoning length controllable, and by what? A diagnostic.

Frontier post-training now trains reasoning-effort control explicitly — Kimi K3 estimates a
per-question token budget from a cold-start model and overrides the reward with −1 when a trajectory
exceeds `τ · b₀(x)`, annealing `τ` to produce separate effort-level experts
(arXiv:2607.24653); an independent post-training run instead makes length modulate only the penalty on
WRONG answers, and reports 94K-token truncations falling 13 → 3 on LCB. **Both are training-time.**

That makes the question this script answers the first one worth asking of any new model: **is length
controllable here, by a flag, by a sentence, by neither, and does a budget destroy information rather
than save compute?** The frontier's answer is to train it, which is expensive; knowing whether a
particular model needs that is cheap.

Each verdict is computed from the per-question records if they exist, and reported as NOT MEASURED
with the exact run that would answer it if they do not. NO check invents a number.

    python -u scripts/budget_diagnostic.py --model qwen3-4b --dataset math500
    python -u scripts/budget_diagnostic.py --list          # which models have enough data
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

SEED, CAP = 7781, 40000


def runs_for(model, dataset):
    """Every completed run for this model/dataset, as (name, mode, args, records)."""
    out = []
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        if a.get("seed") != SEED or a.get("answer_cap") != CAP:
            continue
        recs = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        recs = [r for r in recs if r.get("phase") not in ("probe", "adaptive")]
        if len(recs) >= 40:
            out.append((folder.name, m.get("mode"), a, recs))
    return out


def acc(recs):
    return sum(bool(r["correct"]) for r in recs) / len(recs)


def mean_reasoning(recs):
    return statistics.mean(r.get("reasoning_tokens") or 0 for r in recs)


def corr(xs, ys):
    if len(set(xs)) < 2 or len(set(ys)) < 2:
        return None
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = (sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys)) ** 0.5
    return num / den if den else None


def by_budget(runs):
    """Group records by their ACTUAL budget, not by run.

    A single `fixed` run serves several budgets from one process, so grouping by run pools B=64 with
    B=768 and reports an average that describes neither. The first version of this script did that and
    produced a "real total cut" of −574%, which is the diagnostic working: an impossible number means
    the aggregation is wrong, not the model.
    """
    out = defaultdict(list)
    for name, mode, a, recs in runs:
        if mode not in ("fixed", "greedy"):
            continue
        for r in recs:
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return {k: v for k, v in out.items() if len(v) >= 40}


def check_binding(runs):
    """Q1: does the budget actually constrain anything, or is it advisory?"""
    arms = by_budget(runs)
    rows = []
    for b in sorted(k for k in arms if k != "unbudgeted"):
        recs = arms[b]
        at = sum(1 for r in recs if (r.get("reasoning_tokens") or 0) >= b * 0.98) / len(recs)
        rows.append((b, len(recs), mean_reasoning(recs), at, acc(recs)))
    if not rows:
        return None
    binding = [r for r in rows if r[3] > 0.9]
    advisory = [r for r in rows if r[3] < 0.5]
    if binding and not advisory:
        verdict = "BINDING — the cap is a hard limit on the thinking channel"
    elif advisory and not binding:
        verdict = "ADVISORY — the cap is a hint; the model stops on its own"
    else:
        verdict = ("MIXED — the flag binds at tight budgets and not at loose ones, so a single "
                   "'does the budget bind' answer does not exist for this model")
    return dict(rows=rows, binding=binding, advisory=advisory, verdict=verdict)


def check_relocation(runs):
    """Q2: is the saving real, or is work moving into the uncapped answer channel?"""
    arms = by_budget(runs)
    if "unbudgeted" not in arms:
        return None
    base = arms["unbudgeted"]
    base_r = statistics.mean(r.get("reasoning_tokens") or 0 for r in base)
    base_t = statistics.mean(r.get("completion_tokens") or 0 for r in base)
    rows = []
    for b in sorted(k for k in arms if k != "unbudgeted"):
        recs = arms[b]
        rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in recs)
        tot = statistics.mean(r.get("completion_tokens") or 0 for r in recs)
        ans = statistics.mean(r.get("content_tokens") or 0 for r in recs)
        share = ans / tot if tot else 0
        claim = 1 - rea / base_r
        real = 1 - tot / base_t
        # A negative "real" means the arm costs MORE in total than unbudgeted, which is a result
        # (the answer channel overshot) and must not be divided into a ratio as if it were a saving.
        ratio = (claim / real) if real > 0.01 else None
        rows.append((b, share, claim, real, ratio))
    return dict(rows=rows, base_t=base_t)


def check_signal(runs):
    """Q3: does reasoning length carry information about correctness — and does a cap destroy it?"""
    arms = by_budget(runs)
    budgeted = [(b, corr([x.get("reasoning_tokens") or 0 for x in recs],
                         [bool(x["correct"]) for x in recs]))
                for b, recs in arms.items() if b != "unbudgeted"]
    budgeted = [(b, r_) for b, r_ in budgeted if r_ is not None]
    unbudgeted = [(b, corr([x.get("reasoning_tokens") or 0 for x in recs],
                           [bool(x["correct"]) for x in recs]))
                  for b, recs in arms.items() if b == "unbudgeted"]
    unbudgeted = [(b, r_) for b, r_ in unbudgeted if r_ is not None]
    if not budgeted and not unbudgeted:
        return None
    out = dict(budgeted=budgeted, unbudgeted=unbudgeted)
    if unbudgeted:
        recs = arms["unbudgeted"]
        c = [x.get("reasoning_tokens") or 0 for x in recs if x["correct"]]
        w = [x.get("reasoning_tokens") or 0 for x in recs if not x["correct"]]
        out["med_correct"] = statistics.median(c) if c else 0
        out["med_wrong"] = statistics.median(w) if w else 0
        out["ratio"] = (out["med_wrong"] / out["med_correct"]) if out["med_correct"] else 0
        out["r_unb"] = unbudgeted[0][1]
    if budgeted:
        out["r_bud_mean"] = statistics.mean(abs(r) for _, r in budgeted)
    if unbudgeted and budgeted:
        out["verdict"] = (
            f"SIGNAL LOST UNDER A CAP — unbudgeted r = {out['r_unb']:+.2f} "
            f"(wrong answers {out['ratio']:.1f}x longer), budgeted |r| averages "
            f"{out['r_bud_mean']:.2f}. A binding budget pins length and removes the signal."
            if abs(out["r_unb"]) > 0.3 and out["r_bud_mean"] < 0.2 else
            f"SIGNAL PRESENT — unbudgeted r = {out['r_unb']:+.2f}, budgeted |r| averages "
            f"{out['r_bud_mean']:.2f}")
    elif unbudgeted:
        out["verdict"] = (f"UNBUDGETED ONLY — r = {out['r_unb']:+.2f}. Without a budgeted arm we "
                          f"cannot say whether a cap would remove it.")
    else:
        out["verdict"] = "BUDGETED ONLY — measure an unbudgeted arm to see the signal at all."
    return out


def check_noise(runs):
    """Q4: is any per-question effect big enough to clear the single-sample floor?"""
    sc = [(name, recs) for name, mode, a, recs in runs if mode == "sc"]
    if not sc:
        return None
    name, recs = max(sc, key=lambda x: len(x[1]))
    per_q = defaultdict(list)
    for r in recs:
        per_q[str(r["id"])].append(bool(r["correct"]))
    if not per_q or max(len(v) for v in per_q.values()) < 2:
        return None
    floor = statistics.mean(2 * (sum(v) / len(v)) * (1 - sum(v) / len(v)) for v in per_q.values())
    return dict(name=name, questions=len(per_q), floor=floor,
                verdict=f"FLOOR = {floor:.1%} per question. Any per-question effect smaller than "
                        f"this cannot be resolved by one sample per cell.")


print("=" * 92)
print("BUDGET DIAGNOSTIC")
print("=" * 92)

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="qwen3-4b")
ap.add_argument("--dataset", default="math500")
ap.add_argument("--list", action="store_true")
args = ap.parse_args()

if args.list:
    seen = defaultdict(set)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if mp.exists():
            m = json.loads(mp.read_text(encoding="utf-8"))
            a = m.get("args") or {}
            if a.get("seed") == SEED:
                seen[(m.get("model"), m.get("dataset"))].add(m.get("mode"))
    print("\nmodel / dataset combinations with matched-seed runs:\n")
    for (model, ds), modes in sorted(seen.items(), key=lambda kv: str(kv[0])):
        print(f"  {str(model):<18}{str(ds):<16}{', '.join(sorted(str(x) for x in modes))}")
    raise SystemExit(0)

def runs_at_any_seed(model, dataset):
    """Which (seed, cap) regimes exist for this model/dataset, so a no-data answer can say what IS
    available instead of just failing. A benchmark run at seed 5539 is not comparable to one at
    7781, which is exactly why the tool does not silently switch - but the user should be told."""
    found = defaultdict(int)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        a = m.get("args") or {}
        found[(a.get("seed"), a.get("answer_cap"))] += 1
    return found


runs = runs_for(args.model, args.dataset)
print(f"\nmodel={args.model}  dataset={args.dataset}  seed={SEED}  answer_cap={CAP}")
print(f"matched runs with >=40 records: {len(runs)}")
for name, mode, a, recs in sorted(runs):
    print(f"  {name}  mode={mode}  n={len(recs)}")
if not runs:
    other = runs_at_any_seed(args.model, args.dataset)
    print(f"\nNO DATA at seed={SEED} / cap={CAP}, so nothing is reported. The tool does not fall back")
    print("to another regime, because arms at different seeds or caps are not comparable - which is")
    print("the most common way to misread a budget table.")
    if other:
        print(f"\n  what does exist for this model/dataset:")
        for (seed, cap), n in sorted(other.items(), key=lambda kv: str(kv[0])):
            print(f"    seed={seed} answer_cap={cap}: {n} run(s)")
        print(f"\n  to analyse one of those, change the script's SEED/CAP constants - deliberately a")
        print(f"  code edit rather than a flag, so no comparison is made across regimes by accident.")
    else:
        print(f"\n  no runs exist for {args.model} / {args.dataset} at ANY seed.")
    raise SystemExit(0)

GAPS = []

print("\n" + "-" * 92)
print("Q1. Does the budget constrain anything, or is the flag advisory?")
print("-" * 92)
c1 = check_binding(runs)
if c1:
    print(f"  {'budget':>8}{'n':>6}{'reasoning/q':>13}{'at the cap':>12}{'accuracy':>10}")
    for b, n, rea, at, a_ in c1["rows"]:
        print(f"  {b:>8}{n:>6}{rea:>13,.0f}{at:>12.0%}{a_:>10.1%}")
    print(f"\n  VERDICT: {c1['verdict']}")
else:
    print("  NOT MEASURED — needs a fixed-budget arm (a grid of >=3 budgets).")
    GAPS.append(("Q1 binding", f"python -u scripts/run_experiment.py --mode fixed --model "
                               f"{args.model} --dataset {args.dataset} --budgets 128,256,512 "
                               f"--limit 120 --seed {SEED} --answer-cap {CAP}"))

print("\n" + "-" * 92)
print("Q2. Is the saving real, or is work relocating into the answer channel?")
print("-" * 92)
c2 = check_relocation(runs)
if c2:
    print(f"  {'budget':>8}{'answer share':>14}{'reasoning claim':>17}{'real total cut':>16}"
          f"{'overstated':>12}")
    for b, share, claim, real, ratio in c2["rows"]:
        shown = f"{ratio:.1f}x" if ratio is not None else "n/a"
        print(f"  {b:>8}{share:>14.0%}{claim:>17.0%}{real:>16.0%}{shown:>12}")
    # The verdict must not be read off the ratio when the real total cut is not positive: an arm
    # that costs MORE in total than unbudgeted has no saving to overstate, and reporting a ratio
    # there would be arithmetic on a negative denominator.
    best = max((r for r in c2["rows"] if r[4] is not None), key=lambda r: r[4], default=None)
    costly = [r for r in c2["rows"] if r[3] <= 0.01]
    if best:
        print(f"\n  VERDICT: RELOCATION — at B={best[0]} a reasoning-only saving of "
              f"{best[2]:.0%} corresponds to a real total cut of {best[3]:.0%}, "
              f"overstating it {best[4]:.1f}x. Answer share there is {best[1]:.0%}.")
    if costly:
        bs = ", ".join(f"B={r[0]}" for r in costly)
        print(f"  ALSO: {bs} cost MORE in total tokens than unbudgeted "
              f"({c2['base_t']:,.0f} tok/q), so there is no saving at those budgets to overstate.")
else:
    print("  NOT MEASURED — needs an UNBUDGETED arm plus at least one budgeted arm.")
    GAPS.append(("Q2 relocation", f"python -u scripts/run_experiment.py --mode greedy --model "
                                  f"{args.model} --dataset {args.dataset} --limit 120 "
                                  f"--seed {SEED} --answer-cap {CAP}"))

print("\n" + "-" * 92)
print("Q3. Does reasoning length carry a signal about correctness?")
print("-" * 92)
c3 = check_signal(runs)
if c3:
    for b, r_ in sorted(c3["budgeted"], key=lambda x: (x[0] == "unbudgeted", x[0])):
        print(f"  budgeted   B={str(b):>10}  r = {r_:+.3f}")
    for b, r_ in c3["unbudgeted"]:
        print(f"  UNBUDGETED          r = {r_:+.3f}"
              + (f"   median reasoning: correct {c3['med_correct']:,.0f}"
                 f"  wrong {c3['med_wrong']:,.0f}  ({c3['ratio']:.1f}x)"
                 if "med_correct" in c3 else ""))
    print(f"\n  VERDICT: {c3['verdict']}")
else:
    print("  NOT MEASURED — needs an unbudgeted arm (and a budgeted one for the contrast).")

print("\n" + "-" * 92)
print("Q4. Is a per-question effect large enough to clear the single-sample floor?")
print("-" * 92)
c4 = check_noise(runs)
if c4:
    print(f"  {c4['name']}: {c4['questions']} questions, 4 samples each")
    print(f"\n  VERDICT: {c4['verdict']}")
else:
    print("  NOT MEASURED — needs a self-consistency arm (4 samples per question at one budget).")
    GAPS.append(("Q4 noise floor", f"python -u scripts/run_experiment.py --mode sc --model "
                                   f"{args.model} --dataset {args.dataset} --budget 256 "
                                   f"--samples 4 --limit 120 --seed {SEED} --answer-cap {CAP}"))

print("\n" + "-" * 92)
print("Q5. How much could per-question allocation gain, at best?")
print("-" * 92)
print("  Run scripts/decide.py — it needs a fixed-budget grid AND an unbudgeted arm, which is")
print("  why it is kept separate rather than duplicated here:")
print(f"    python -u scripts/decide.py --model {args.model} --dataset {args.dataset}")

print("\n" + "=" * 92)
print("WHAT CANNOT BE ANSWERED FROM THIS DATA")
print("=" * 92)
if GAPS:
    print("""
  Each gap below is a run that would answer a question above. They are stated as commands so the
  gap is actionable rather than a caveat, and NOTHING is estimated for a check that lacks data.""")
    for q, cmd in GAPS:
        print(f"\n  {q}:")
        print(f"    {cmd}")
else:
    print("\n  every check above had data.")

print("""
  NOT ANSWERABLE BY MEASUREMENT AT ALL, from this toolkit: whether TRAINING effort control would
  work on this model. The frontier trains it (Kimi K3 anneals tau under an RL reward override;
  an independent run makes length modulate only the penalty on wrong answers) and we can only
  measure the prompted version. See docs/positioning/effort_control.md.""")
print("=" * 92)

#!/usr/bin/env python3
"""Is the answer-channel share an actionable control signal, or only a cost-accounting fact?

`docs/findings/what_to_build.md` proposes a self-calibrating budget: run at a budget, measure the answer-channel
share rho = answer / (reasoning + answer), and raise the budget while rho says the cap is binding. The
appeal is that rho is free - it comes from the generation that already happened - whereas every
published allocator pays for a difficulty estimate first.

This script tests the premise on data we already have, before any GPU time is spent. Three questions,
and the third is the one that decides it:

  1. Is rho MONOTONE in the budget within a model? Without monotonicity there is no signal to control
     on, and the rule is dead.
  2. Does the budget where rho crosses a threshold coincide with the budget where accuracy stops
     improving? If not, the rule controls the wrong quantity.
  3. **Is rho separable from DIFFICULTY?** Hard questions also produce long answers, so a high answer
     share might simply mean "hard" rather than "the cap is binding". This is the main risk: if rho
     tracks difficulty, the rule is a difficulty proxy and inherits everything we measured to be
     absent (permutation p = 0.16-0.92, oracle headroom only +2.5 to +6.7 points).

Question 3 is testable here because the fixed arms carry per-question LEVEL labels. Within a single
budget, split questions by level and compare rho across levels. If rho is flat across levels while the
budget moves it strongly, rho is a budget signal. If rho rises with level at a fixed budget, it is a
difficulty signal.

    python -u scripts/relocation_signal.py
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


def collect(model, dataset, seed=7781, cap=40000):
    """{budget: [records]} for one model/dataset at the matched configuration."""
    arms = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        if not mp.exists() or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if seed is not None and a.get("seed") != seed:
            continue
        if cap is not None and a.get("answer_cap") != cap:
            continue
        for line in (folder / "generations.jsonl").read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive"):
                continue
            b = r.get("budget")
            arms["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return arms


def rho(rows):
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    ans = sum(r.get("content_tokens") or 0 for r in rows)
    return ans / (rea + ans) if (rea + ans) else 0.0


def acc(rows):
    return sum(bool(r.get("correct")) for r in rows) / len(rows) if rows else 0.0


MODELS = [("r1-distill-7b", "MATH500"), ("r1-distill-7b-q6k", "MATH500"),
          ("qwen3-4b", "MATH500")]

print("=" * 78)
print("IS THE ANSWER-CHANNEL SHARE A CONTROL SIGNAL?  (existing data, no GPU)")
print("=" * 78)

curves = {}
for model, label in MODELS:
    arms = collect(model, "math500")
    if len(arms) < 3:
        continue
    curves[model] = arms

print("\n## Question 1: is rho monotone in the budget?\n")
print(f"  {'model':<20}{'budget':>11}{'n':>5}{'rho':>8}{'accuracy':>10}{'at cap':>9}")
monotone = {}
for model, arms in curves.items():
    pts = []
    for b in sorted(arms, key=lambda x: (x == "unbudgeted", x)):
        rows = arms[b]
        if len(rows) < 20:
            continue
        at_cap = sum(1 for r in rows if b != "unbudgeted"
                     and (r.get("reasoning_tokens") or 0) >= b * 0.98) / len(rows)
        pts.append((b, len(rows), rho(rows), acc(rows), at_cap))
        print(f"  {model:<20}{str(b):>11}{len(rows):>5}{rho(rows):>8.1%}{acc(rows):>10.1%}"
              f"{at_cap:>9.0%}")
    # Monotone means rho falls as the budget rises.
    vals = [p[2] for p in pts if p[0] != "unbudgeted"]
    monotone[model] = all(vals[i] >= vals[i + 1] - 1e-9 for i in range(len(vals) - 1))
    print(f"  {'':<20}-> rho monotone decreasing in budget: {monotone[model]}")
    print()

print("## Question 2: does the rho crossing coincide with where accuracy stops improving?\n")
for model, arms in curves.items():
    pts = [(b, acc(rows), rho(rows)) for b, rows in arms.items()
           if len(rows) >= 20 and b != "unbudgeted"]
    pts.sort(key=lambda p: p[0])
    if len(pts) < 2:
        print(f"  {model:<20} too few budget points ({len(pts)})")
        continue
    best_acc_b = max(pts, key=lambda p: p[1])[0]
    # The budget where rho first drops below 0.5 - a coarse "cap stopped biting" marker.
    below = [p[0] for p in pts if p[2] < 0.5]
    crossing = min(below) if below else None
    print(f"  {model:<20} highest-accuracy budget={best_acc_b}   "
          f"rho<0.5 first at={crossing}")
print()

print("## Question 3: is rho separable from DIFFICULTY? (the decisive test)\n")
print("  Within a single budget, rho by level. If rho is flat across levels while the budget")
print("  moves it strongly, it is a BUDGET signal. If rho rises with level at fixed budget, it")
print("  is a DIFFICULTY signal and the rule inherits everything we measured to be absent.\n")
verdicts = []
for model, arms in curves.items():
    print(f"  {model}")
    for b in sorted((x for x in arms if x != "unbudgeted")):
        rows = arms[b]
        if len(rows) < 20:
            continue
        by_level = defaultdict(list)
        for r in rows:
            if r.get("level") is not None:
                by_level[r["level"]].append(r)
        if len(by_level) < 3:
            continue
        rhos = {lv: rho(g) for lv, g in sorted(by_level.items())}
        spread = max(rhos.values()) - min(rhos.values())
        print(f"    B={b:<6} rho by level: " +
              "  ".join(f"L{lv}={v:.0%}" for lv, v in rhos.items()) +
              f"   spread {spread:.0%}")
        # A budget-driven signal has a large ACROSS-budget range and a small WITHIN-budget
        # level spread.
        verdicts.append((model, b, spread))
    print()

print("## Reading\n")
if verdicts:
    within = statistics.mean(v[2] for v in verdicts)
    print(f"  mean WITHIN-budget level spread in rho : {within:.1%}")
    across = []
    for model, arms in curves.items():
        vals = [rho(rows) for b, rows in arms.items() if len(rows) >= 20]
        if len(vals) >= 2:
            across.append(max(vals) - min(vals))
    if across:
        print(f"  mean ACROSS-budget range in rho        : {statistics.mean(across):.1%}")
        ratio = statistics.mean(across) / within if within else float("inf")
        print(f"  ratio across/within                    : {ratio:.1f}x")
        print()
        if ratio > 2.0:
            print("  -> rho moves far more with the BUDGET than with difficulty, so it carries")
            print("     budget information that difficulty does not. The control rule has a signal.")
        else:
            print("  -> rho moves comparably with difficulty and with the budget, so a high answer")
            print("     share is at least partly 'this question is hard'. The rule would be a")
            print("     difficulty proxy, and we measured difficulty to be unusable here.")
print()
print("  QUESTION 1 NON-MONOTONE OR QUESTION 2 MISALIGNED ALSO KILLS THE RULE, independently.")

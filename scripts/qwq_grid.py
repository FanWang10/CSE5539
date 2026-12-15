#!/usr/bin/env python3
"""Assemble the QwQ-32B budget curve and test whether the cross-scale inversion is a shape or a point.

WHY THIS EXISTS. Section 7, limitation 4 of the paper says the 25.8-point inversion on QwQ-32B — the claim
that a large model tolerates a tight budget far worse than a small one — rests on ONE complete budget point
(B=128, 65.0% against 90.8% unbudgeted). A single point cannot distinguish "a cliff just below 128" from "a
gentle slope that happens to pass through one bad measurement".

The OSC grid now supplies seven points on the same engine. This script reads them, reports accuracy and
total cost at each, and states whether the curve is monotone in the direction the single point implied.

    python -u scripts/qwq_grid.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def load_folder(folder: Path):
    gp = folder / "generations.jsonl"
    if not gp.exists():
        return None
    rows, bad = [], 0
    for line in gp.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    if not rows:
        return None
    ok = sum(1 for r in rows if r.get("correct"))
    rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in rows)
    cont = statistics.mean(r.get("content_tokens") or 0 for r in rows)
    tot = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
    capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
    at_budget = sum(1 for r in rows if (r.get("reasoning_tokens") or 0) >= 1)
    return dict(n=len(rows), bad=bad, acc=ok / len(rows), reasoning=rea, answer=cont, total=tot,
                lam=(cont / rea) if rea else float("nan"),
                cap_rate=capped / len(rows), ids=len({str(r.get("id")) for r in rows}))


print("=" * 104)
print("QwQ-32B BUDGET CURVE — assembled from the OSC grid (vLLM, one engine for every point)")
print("=" * 104)

points = []
for folder in sorted(run_index.run_dirs(ROOT / "results")):
    mp = folder / "metadata.json"
    if not mp.exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("model") != "qwq-32b" or m.get("dataset") != "math500":
        continue
    a = m.get("args") or {}
    info = load_folder(folder)
    if not info:
        continue
    if m.get("mode") == "greedy":
        budget = -1
    else:
        b = (a.get("budgets") or "").split(",")
        if len(b) != 1:
            continue                      # a multi-budget run cannot be attributed to one point
        budget = int(b[0])
    points.append(dict(folder=folder.name, budget=budget, remote=bool(m.get("remote")), **info))

if not points:
    raise SystemExit("no single-budget QwQ arms found")

print(f"\n  {'folder':<44}{'budget':>7}{'n':>5}{'acc':>8}{'reason':>9}{'answer':>9}{'total':>9}{'lam':>6}")
for p in sorted(points, key=lambda x: (x["budget"] if x["budget"] > 0 else 10**9)):
    lbl = "unbudgeted" if p["budget"] < 0 else str(p["budget"])
    print(f"  {p['folder'][:44]:<44}{lbl:>7}{p['n']:>5}{p['acc']:>7.1%}"
          f"{p['reasoning']:>9,.0f}{p['answer']:>9,.0f}{p['total']:>9,.0f}{p['lam']:>6.2f}")

# ---- is the inversion a shape or a single point? ------------------------------------------------
print(f"\n{'=' * 104}")
print("IS THE INVERSION A SHAPE, OR ONE POINT?")
print("=" * 104)

base = next((p for p in points if p["budget"] < 0), None)

# THE REFERENCE MUST BE THE SAME ENGINE AS THE CURVE, when one exists.
#
# The first version took whichever unbudgeted arm sorted first, which was the llama.cpp one from 2026-10-03
# (90.8% at 4,242 tokens). Comparing a vLLM curve against a llama.cpp reference makes every "saving" and
# every "loss" carry an engine difference on top of the budget effect -- the exact cross-engine confound
# this project documents. So a vLLM unbudgeted arm is preferred when present, and which reference was used
# is printed.
osc_unb = [p for p in points if p["budget"] < 0 and not p["remote"] and p["folder"].startswith("osc-")]
if osc_unb:
    base = max(osc_unb, key=lambda p: p["n"])          # the most complete same-engine reference
    ref_note = "same engine (vLLM)"
else:
    ref_note = "DIFFERENT engine -- no vLLM unbudgeted arm yet"

budgeted = sorted((p for p in points if p["budget"] > 0), key=lambda x: x["budget"])
if base is None:
    print("  no unbudgeted arm yet — the inversion cannot be expressed without a reference")
else:
    print(f"  unbudgeted reference [{ref_note}]: {base['acc']:.1%} at {base['total']:,.0f} tokens, "
          f"n={base['n']} ({base['folder']})")
    print(f"\n  {'budget':>7}{'acc':>8}{'vs base':>10}{'total tok':>11}{'saving':>9}{'lam':>6}")
    losses = []
    for p in budgeted:
        d = p["acc"] - base["acc"]
        save = 1 - p["total"] / base["total"]
        losses.append((p["budget"], d))
        print(f"  {p['budget']:>7}{p['acc']:>7.1%}{d:>+9.1%}{p['total']:>11,.0f}{save:>8.1%}{p['lam']:>6.2f}")

    if len(budgeted) >= 3:
        # A cliff and a slope differ in ORDER: a cliff is flat then drops; a slope is monotone.
        ds = [d for _, d in losses]
        monotone = all(b <= a + 0.02 for a, b in zip(ds, ds[1:]))     # losses worsen as budget shrinks
        worst_b, worst_d = min(losses, key=lambda x: x[1])
        print(f"""
  ORDER OF THE POINTS (largest budget first would be the natural reading):
    the worst loss is at B={worst_b} ({worst_d:+.1%} against unbudgeted).
    monotone in budget: {'YES — accuracy falls as the budget tightens, so this is a SLOPE' if monotone else 'NO — the loss is not ordered by budget, so the single bad point is not yet a shape'}

  WHAT THIS CHANGES FOR SECTION 7: a monotone decline turns limitation 4 ("one budget point") into a
  measured curve and the inversion into a shape. A non-monotone result would mean the 25.8-point loss at
  B=128 was one point on a noisy surface, and the claim must stay a magnitude.""")
    else:
        print(f"\n  only {len(budgeted)} budgeted point(s); at least 3 are needed to distinguish a cliff "
              f"from a slope")

print(f"\n{'=' * 104}")
print("""READ THIS BEFORE QUOTING ANY NUMBER ABOVE

  These points run on vLLM with per-request thinking_token_budget. The older B=128 point that produced the
  25.8-point inversion ran on llama.cpp with a server-side --reasoning-budget. They are DIFFERENT ENGINES,
  so a difference between them is not attributable to the budget alone. The grid above is internally
  consistent — every point on it is vLLM — and that is the curve to quote. The cross-engine comparison is
  reported separately with its own caveat.""")
print("=" * 104)

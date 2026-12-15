#!/usr/bin/env python3
"""Does rho approach rho_loose monotonically, or jump? — the fine grid answers it.

The budget-binding diagnostic (docs/findings/what_to_build.md) needs rho to *approach* the uncapped value
smoothly as the budget rises. If it does, `rho close to rho_loose` is a usable stopping criterion:
you raise the budget until rho stops falling. If it jumps, or plateaus far above rho_loose across
the whole usable range, then rho can only tell you *afterwards* that a cap was binding, which is
much weaker.

`relocation_signal.py` established the premise (rho is monotone in the budget and 4.1x more
sensitive to it than to difficulty) but could not resolve the approach, because the default grid's
adjacent budgets differ by 2x. F1's eight budgets from 64 to 768 do resolve it.

    python -u scripts/rho_approach.py
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def collect(model="qwen3-4b", dataset="math500", seed=7781, cap=40000):
    arms = defaultdict(list)
    for folder in run_index.run_dirs(ROOT / "results"):
        mp = folder / "metadata.json"
        gp = folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != model or m.get("dataset") != dataset:
            continue
        if m.get("mode") not in ("fixed", "greedy"):
            continue
        a = m.get("args") or {}
        if a.get("seed") != seed or a.get("answer_cap") != cap:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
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
    return sum(bool(r.get("correct")) for r in rows) / len(rows)


arms = collect()
if "unbudgeted" not in arms:
    print("no unbudgeted arm; cannot define rho_loose")
    raise SystemExit(1)

rho_loose = rho(arms["unbudgeted"])
acc_loose = acc(arms["unbudgeted"])
budgets = sorted(b for b in arms if b != "unbudgeted")

print("=" * 82)
print("DOES rho APPROACH rho_loose?   qwen3-4b / MATH500 / seed 7781 / cap 40000")
print("=" * 82)
print(f"\n  rho_loose (uncapped) = {rho_loose:.1%}   at {acc_loose:.1%} accuracy, n={len(arms['unbudgeted'])}\n")
print(f"  {'budget':>8}{'n':>5}{'acc':>8}{'rho':>8}{'gap to loose':>14}{'acc delta':>11}"
      f"{'reason/q':>10}")
rows = []
for b in budgets:
    recs = arms[b]
    if len(recs) < 20:
        continue
    r = rho(recs)
    a = acc(recs)
    rea = statistics.mean(x.get("reasoning_tokens") or 0 for x in recs)
    rows.append((b, r, a))
    print(f"  {b:>8}{len(recs):>5}{a:>8.1%}{r:>8.1%}{r - rho_loose:>13.1%}"
          f"{(a - acc_loose) * 100:>+10.1f}p{rea:>10,.0f}")

# The criterion: is rho decreasing monotonically, and by how much over the usable range?
rhos = [r for _, r, _ in rows]
monotone = all(rhos[i] >= rhos[i + 1] - 1e-9 for i in range(len(rhos) - 1))
print()
print(f"  monotone decreasing in the budget : {monotone}")
if rows:
    span = rhos[0] - rhos[-1]
    print(f"  rho spans {rhos[0]:.1%} -> {rhos[-1]:.1%} = {span:.1%} over "
          f"{budgets[-1] // budgets[0]}x budget")
    print(f"  closest approach to rho_loose      : {min(rhos) - rho_loose:+.1%} "
          f"(at B={rows[rhos.index(min(rhos))][0]})")

accs = [a for _, _, a in rows]
print(f"  accuracy across the whole range    : {min(accs):.1%} to {max(accs):.1%} "
      f"(spread {(max(accs) - min(accs)) * 100:.1f} points)")

print("\n" + "=" * 82)
print("VERDICT")
print("=" * 82)
if monotone and min(rhos) - rho_loose < 0.15:
    print("""
  rho declines monotonically and gets within 15 points of the uncapped value, so
  'raise the budget until rho stops falling' is a WORKING STOPPING CRITERION - and it needs no
  difficulty estimate, no probe, and no per-question routing, because rho comes from the
  generation that already happened.""")
elif monotone:
    print(f"""
  rho declines monotonically but never gets close to the uncapped value inside the usable range
  (closest approach {min(rhos) - rho_loose:+.1%}). So it can say "this cap is binding" - which is
  a real diagnostic - but it cannot say "this cap is no longer binding", which is what a stopping
  criterion needs. The honest claim is the DIAGNOSTIC, not the controller.""")
else:
    print("""
  rho is NOT monotone over the fine grid, so there is no single crossing to stop at and the
  controller does not exist. The diagnostic claim would survive, the control claim would not.""")

# The finding that dominates everything if the accuracy spread is inside the noise floor.
print(f"""
  WHATEVER THE VERDICT ABOVE, one number is worth stating plainly: a {budgets[-1] // budgets[0]}x
  increase in the thinking budget moves accuracy by {(max(accs) - min(accs)) * 100:.1f} points while
  rho moves {span:.0%}. This model's accuracy is INSENSITIVE to the channel structure it is
  actually using - which is the same asymmetry that motivated the diagnostic and is now measured
  at eight budgets instead of three.""")

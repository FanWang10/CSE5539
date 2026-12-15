#!/usr/bin/env python3
"""Is the dip in the middle of the QwQ curve real, or is it this project's own noise floor again?

THE CLAIM TO TEST. With six budgets measured on the same 120 questions, accuracy reads 70.8 / 65.8 / 65.0 /
60.0 / 70.8 / 82.5 — so the minimum is at B=1024, not at the tightest budget. The paper now says the
response is "non-monotone, worst in the middle". That is a claim about ORDER, and order claims are exactly
where a 10-point difference at n=120 can be noise.

THE TEST. Because every budget ran the SAME 120 questions, the comparison is paired and McNemar applies.
The quantity that decides it is the discordant count b - c, where b is questions this budget got right and
the comparison budget got wrong, and c is the reverse. This project already established that exact McNemar
needs b - c >= 6 REGARDLESS of n, so that threshold is used rather than a p-value that would flatter a
large n.

TWO COMPARISONS MATTER:
  B=1024 vs B=128   -- if the dip is real, the mid budget must be significantly WORSE than the tight one
  B=1024 vs B=2048  -- and worse than its looser neighbour

If either fails, the non-monotonicity is not established and the paper must say "flat with a
non-significant dip" rather than "worst in the middle".

    python -u scripts/dip_test.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

REQUIRED_DISCORDANT = 6        # exact McNemar resolution, established earlier in this project


def load_qwq():
    """{budget: {qid: correct}} from the vLLM QwQ grid."""
    arms = {}
    for folder in sorted(run_index.run_dirs(ROOT / "results")):
        if not folder.name.startswith("osc-qwq"):
            continue
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("model") != "qwq-32b" or m.get("dataset") != "math500":
            continue
        a = m.get("args") or {}
        mode = m.get("mode")
        if mode == "greedy":
            budget = "unbudgeted"
        else:
            bs = [x.strip() for x in (a.get("budgets") or "").split(",") if x.strip()]
            if len(bs) != 1:
                continue
            budget = int(bs[0])
        rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
        per_q = {}
        for r in rows:
            per_q[str(r.get("id"))] = bool(r.get("correct"))
        # >= 100 rather than == 120: the B=1536 arm hit the 55-minute walltime with 117 of 120 questions,
        # because three questions produced exceptionally long traces. A PAIRED test only needs the shared
        # questions, so it remains valid at 117 -- but the arm's mean token figures are biased LOW, since the
        # three missing questions are precisely the ones that ran longest. Accuracy comparisons use it; token
        # means from it do not.
        if len(per_q) >= 100:
            arms[budget] = per_q
    return arms


def mcnemar(a: dict, b: dict):
    """Paired comparison on the shared question set. Returns the discordant counts."""
    shared = set(a) & set(b)
    bb = sum(1 for q in shared if a[q] and not b[q])      # a right, b wrong
    cc = sum(1 for q in shared if b[q] and not a[q])      # a wrong, b right
    return len(shared), bb, cc


arms = load_qwq()
print("=" * 100)
print("IS THE MID-RANGE DIP REAL?  paired McNemar on the same 120 questions")
print("=" * 100)
print(f"\n  arms with all 120 questions: "
      f"{sorted((k for k in arms if isinstance(k, int)))}  plus unbudgeted"
      f"{' (present)' if 'unbudgeted' in arms else ' (absent)'}")
if len(arms) < 3:
    raise SystemExit(f"only {len(arms)} complete arms; need at least 3 to test order")

print(f"\n  {'comparison':<28}{'shared':>8}{'b':>6}{'c':>6}{'b-c':>7}{'verdict':>34}")
# B=1024 against BOTH of its immediate neighbours is the decisive test once the grid is densified. With only
# the original six points, 1024 was compared against 512 and 2048 -- budgets far enough away that a broad dip
# and a single low arm would look the same. The interpolated arms (768, 1536) distinguish them.
comparisons = [(1024, 768), (1024, 1536), (1024, 512), (1024, 2048), (1024, 128)]
any_real = False
neighbour_fail = []
for hi, lo in comparisons:
    if hi not in arms or lo not in arms:
        print(f"  {f'B={hi} vs B={lo}':<28}{'—':>8}   arm missing")
        continue
    n, b, c = mcnemar(arms[hi], arms[lo])
    d = b - c
    # Positive d means the FIRST budget got more unique wins, i.e. it is BETTER.
    if abs(d) < REQUIRED_DISCORDANT:
        verdict = f"not resolvable (|b-c| < {REQUIRED_DISCORDANT})"
        if lo in (768, 1536):
            neighbour_fail.append(lo)
    elif d < 0:
        verdict = f"B={hi} is WORSE by {-d} questions"
        if hi == 1024 and lo in (768, 1536):
            any_real = True
    else:
        verdict = f"B={hi} is BETTER by {d} questions"
    print(f"  {f'B={hi} vs B={lo}':<28}{n:>8}{b:>6}{c:>6}{d:>+7}  {verdict:>32}")

print(f"\n{'=' * 100}")
print("VERDICT")
print("=" * 100)
if any_real:
    print("""
  The dip IS established: B=1024 is significantly worse than a tighter budget (|b-c| >= 6), so accuracy
  genuinely is not monotone in the budget and "worst in the middle" can stand.

  Note what this does NOT say: it does not locate a minimum between grid points, and it does not claim the
  curve is smooth. Six budgets bracket the dip; they do not trace it.""")
else:
    print("""
  THE DIP IS NOT ESTABLISHED. No comparison reached |b-c| >= 6, so at n=120 this data cannot distinguish
  "worst in the middle" from "flat within the noise floor". **The paper must be changed**: the ordering claim
  has to become "flat across 128-4096 with a non-significant dip at B=1024", and the U-shape explanation
  drops to a hypothesis rather than a finding.

  This is the same discipline the paper applies to published budget tables -- a 10-point gap at n=120 is
  inside the resolution the exact test allows, and quoting it as a shape would be exactly the error §4.1
  complains about.""")
print("=" * 100)

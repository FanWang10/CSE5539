#!/usr/bin/env python3
"""Apply the correction to a PUBLISHED two-channel table.

THE TARGET. Almohanna (2026), "Requested Budgets, Realized Reasoning, and Answer Accuracy: An Empirical Audit
of L1-Exact on MATH-500" (Zenodo, DOI 10.5281/zenodo.23355265) reports, over all 500 MATH-500 problems with 16
seeded generations per budget, mean delimited reasoning length AND mean complete-output length at four
requested budgets. That is exactly the pair of channels the correction needs, which almost no paper publishes.

    request   mean reasoning   mean complete output
    512            356                 400
    1024           865               1,038
    2048         1,773               2,040
    3600         3,259               3,537

The answer channel is the difference, which is valid because their two quantities are a decomposition of the
same generation. The numbers are rounded to integers in the report, so each derived answer length carries up
to +/-0.5 token of rounding, i.e. about 1% at the smallest budget.

WHAT THIS TESTS, AND IT IS A PREDICTION RATHER THAN A DEMONSTRATION. Section 4.2 claims the correction is
large only when the budget caps the THINKING channel and leaves the answer unbounded. L1 is trained with a
complete-output length objective, so its budget is on the TOTAL -- the regime in which section 4.2 says there
is nothing to correct. If that scoping is right, the reasoning-only saving and the total saving should agree
closely here, in contrast to our own 15.4x.

    python -u scripts/audit_published.py
"""

from __future__ import annotations

import statistics

# The published table, verbatim (Almohanna 2026, Zenodo 10.5281/zenodo.23355265).
REPORTED = [
    (512, 356, 400),
    (1024, 865, 1038),
    (2048, 1773, 2040),
    (3600, 3259, 3537),
]
PAPER = "Almohanna (2026), L1-Exact on MATH-500, DOI 10.5281/zenodo.23355265"

print("=" * 100)
print("AUDIT OF A PUBLISHED TWO-CHANNEL TABLE")
print("=" * 100)
print(f"\n  source: {PAPER}")
print(f"  scale : 500 problems x 16 seeds x 4 budgets = 32,000 generations\n")

print(f"  {'request':>8}{'reasoning':>11}{'total':>8}{'answer':>8}{'lam':>8}{'answer share':>14}")
rows = []
for req, reason, total in REPORTED:
    answer = total - reason
    lam = answer / reason if reason else float("nan")
    rows.append(dict(req=req, reason=reason, total=total, answer=answer, lam=lam))
    print(f"  {req:>8}{reason:>11,}{total:>8,}{answer:>8,}{lam:>8.3f}{answer / total:>13.1%}")

print(f"""
  lam ranges {min(r['lam'] for r in rows):.3f} to {max(r['lam'] for r in rows):.3f} -- the answer channel is
  SMALL and roughly STABLE. That is the signature of a budget placed on the total: the model shortens
  everything together rather than moving work from one channel into the other.""")

# ------------------------------------------------------------------ the same correction, applied to their arms
print(f"\n{'=' * 100}")
print("THE CORRECTION APPLIED TO THEIR OWN ARMS")
print("=" * 100)

# DIRECTION MATTERS. A saving means moving from a LOOSE budget to a TIGHT one, so the reference is the largest
# request and the "budgeted" arm is the smallest. The first version divided the other way round and reported a
# -815% "saving", which is what an inverted ratio looks like rather than anything about the data.
lo = rows[0]        # tightest request = the "budgeted" state
hi = rows[-1]       # loosest request  = the reference
s_reason = 1 - lo["reason"] / hi["reason"]
s_total = 1 - lo["total"] / hi["total"]
lam0 = hi["lam"]    # reference: the loose budget
lam1 = lo["lam"]    # budgeted:  the tight budget
formula = 1 - (1 - s_reason) * (1 + lam1) / (1 + lam0)

print(f"\n  tightening the request from {hi['req']} tokens to {lo['req']}:")
print(f"    claimed reasoning-token saving   {s_reason:>7.1%}")
print(f"    real total-token saving          {s_total:>7.1%}")
print(f"    overstatement                    {s_reason / s_total:>7.2f}x")
print(f"    our formula predicts             {formula:>7.1%}   (direct measurement {s_total:.1%})")

print(f"""
  THE CORRECTION IS NEARLY A NO-OP HERE -- 1.00x -- and that is the result, not a failure to find one. Section
  4.2 states the correction applies when the cap sits on ONE channel and the other is unbounded. L1's budget is
  on the complete output, so shortening reasoning shortens everything, the answer channel does not inflate,
  and the reasoning-only saving IS the total saving to within rounding.

  Compare the same quantity across the two regimes:

    {PAPER.split(',')[0]:<34} lam {min(r['lam'] for r in rows):.3f}-{max(r['lam'] for r in rows):.3f}   overstatement {s_reason / s_total:.2f}x
    our Qwen3-4B at B=64 (thinking cap)      lam 61.5     overstatement 15.4x

  A factor of {61.5 / max(r['lam'] for r in rows):.0f} in lam and {15.4 / (s_reason / s_total):.0f} in overstatement, on the same benchmark
  family and the same quantity, decided by WHICH channel the budget caps.""")

# ------------------------------------------------------------------ the falsification threshold, on their numbers
print(f"\n{'=' * 100}")
print("AND THE THRESHOLD CHECK, WHICH THEIR TABLE PASSES")
print("=" * 100)
thr = (1 + lam0) / (1 - s_reason) - 1
print(f"""
  Falsification threshold at their claimed saving of {s_reason:.1%} and their own lam0 = {lam0:.3f}:
    lam1 must stay below {thr:.2f}
  Their measured lam1 is {lam1:.3f} -- far below it, so the claim survives. The thinking-channel arms in our own
  data sit at lam1 = 21.5-61.5 against thresholds of 10-66, which is why some of them fail. {"" }
  The test discriminates, and it discriminates in the direction the regime predicts.""")

print(f"""
{'=' * 100}
WHAT THIS ESTABLISHES

  1. The correction is applicable to a published table, not only to our own arms. This is the first table we
     found that reports both channels over a full benchmark, and the arithmetic closes to within rounding.
  2. It does NOT produce a large correction here, and section 4.2 predicted that in advance: a budget on the
     total leaves nothing for the answer channel to absorb. Reporting a 1.00x correction is the honest outcome
     and it is what makes the 15.4x case mean something.
  3. The two regimes differ by a factor of {61.5 / max(r['lam'] for r in rows):.0f} in lam on the same benchmark family, so "the budget saves X%" is not a
     well-posed claim without saying which channel it caps.

  WHAT WE CANNOT DO: re-derive their per-question records, so this audits the aggregates they published and
  nothing more. Their own finding -- that the reasoning/complete-output distinction "materially changes the
  measured adherence to the requested budget" -- is about budget adherence, whereas ours is about cost; the
  two are complementary, and neither subsumes the other.""")
print("=" * 100)

#!/usr/bin/env python3
"""Is per-question budget allocation even POSSIBLE here? The saturation test.

Everything negative in this project has been reported separately: the flat accuracy curve, the
near-zero length signal under a cap, the small oracle headroom (+2.5 to +6.7 on MATH500), the
single-sample noise floor. This tests whether they share ONE cause.

THE CANDIDATE MECHANISM. A per-question router can only gain something if a question's outcome can
change. Write each question's success probability under the unbudgeted setting as p. If p is at the
extremes -- 0 or 1 -- then no budget can change the outcome, and allocation has literally nothing to
allocate. The gain available to a router is bounded by how much probability mass sits in the MIDDLE.

So the quantity that should predict oracle headroom is not mean accuracy, which can be 86% either way,
but the SHAPE of the per-question success distribution over the middle of [0, 1].

This computes that distribution from the self-consistency arms, where each question has 4 independent
samples, and reports it per model and benchmark. It then compares the statistic with the oracle
headroom we measured independently, so the mechanism is checkable rather than asserted.

    python -u scripts/saturation.py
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


def sc_arms():
    """(model, dataset, budget) -> {qid: [bool, ...]}"""
    out = defaultdict(lambda: defaultdict(list))
    for folder in run_index.run_dirs(ROOT / "results"):
        mp, gp = folder / "metadata.json", folder / "generations.jsonl"
        if not (mp.exists() and gp.exists()):
            continue
        m = json.loads(mp.read_text(encoding="utf-8"))
        if m.get("mode") != "sc":
            continue
        a = m.get("args") or {}
        g = defaultdict(list)
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            g[str(r["id"])].append(bool(r["correct"]))
        # keep a run only if it has enough questions with >=2 samples
        multi = {k: v for k, v in g.items() if len(v) >= 2}
        if len(multi) < 20:
            continue
        out[(m.get("model"), m.get("dataset"), a.get("budget"))] = dict(multi)
    return out


def saturation(groups):
    """Statistics of the per-question success distribution.

    A BIAS CORRECTION IS NEEDED AND AN EARLIER VERSION OMITTED IT. With only 4 samples, the
    empirical fraction k/4 lands on {0, 0.25, 0.5, 0.75, 1}, so a question whose true probability is
    0.5 is recorded as all-or-nothing 2 * 0.5^4 = 12.5% of the time. Measured "always" is therefore
    an OVER-estimate and measured entropy an UNDER-estimate, and the error is largest exactly where
    the mechanism matters -- at the extremes we are trying to count.

    The unbiased estimator of p(1-p) for k successes in m trials is
        E[p(1-p)] = (k/m) * ((m-k)/(m-1))
    (a standard U-statistic: it corrects the plug-in bias by the factor m/(m-1)). It can go slightly
    negative for k=0 or k=m, which is the estimator telling us it has no information there rather
    than that the quantity is negative, so it is clamped at 0 and reported alongside the raw figure.
    """
    ps = [sum(v) / len(v) for v in groups.values()]
    ms = [len(v) for v in groups.values()]
    ks = [sum(v) for v in groups.values()]
    n = len(ps)
    always = sum(1 for p in ps if p in (0.0, 1.0))
    mid = sum(1 for p in ps if 0.0 < p < 1.0)
    ent = statistics.mean(
        -(p * __import__("math").log2(p) + (1 - p) * __import__("math").log2(1 - p))
        if 0 < p < 1 else 0.0 for p in ps)
    # unbiased p(1-p), and the entropy it implies via the binary entropy function's value at the
    # p that solves p(1-p) = that estimate (the two roots are symmetric; use the smaller).
    import math
    unbiased = []
    for k, m in zip(ks, ms):
        if m < 2:
            continue
        unbiased.append(max(0.0, (k / m) * ((m - k) / (m - 1))))
    floor_raw = statistics.mean(2 * p * (1 - p) for p in ps)
    floor_ub = statistics.mean(2 * u for u in unbiased)

    def ent_from_pq(pq):
        """bits, given p(1-p)"""
        pq = min(max(pq, 0.0), 0.25)
        d = math.sqrt(max(0.0, 0.25 - pq))
        p = 0.5 - d
        if p <= 0 or p >= 1:
            return 0.0
        return -(p * math.log2(p) + (1 - p) * math.log2(1 - p))

    # HOW MUCH OF THE MARGINAL'S OWN CEILING IS ACHIEVED -- the accuracy-controlled statistic.
    #
    # Comparing raw entropy across benchmarks is confounded by mean accuracy, because per-question
    # entropy is maximised at p=0.5. AIME at 57.5% and MATH500 at 90.0% are not comparing like with
    # like: the AIME arm is simply closer to the entropy-maximising point.
    #
    # The confound-controlled question is: GIVEN this benchmark's mean accuracy, how much of the
    # entropy that accuracy permits does the arm actually show? Write H(p) for the binary entropy
    # function and p_bar for mean accuracy. A maximally dispersed benchmark at accuracy p_bar would
    # carry H(p_bar) bits. An all-or-nothing one carries 0. The ratio is scale-free with respect to
    # accuracy and is what the mechanism's prediction should be judged on.
    p_bar = statistics.mean(ps)
    ceiling = 0.0
    if 0.0 < p_bar < 1.0:
        ceiling = -(p_bar * math.log2(p_bar) + (1 - p_bar) * math.log2(1 - p_bar))
    achieved = (ent_from_pq(floor_ub / 2) / ceiling) if ceiling > 0 else None

    return dict(n=n, mean=statistics.mean(ps), always=always, mid=mid,
                frac_mid=mid / n, entropy_bits=ent,
                floor=floor_raw, floor_unbiased=floor_ub,
                entropy_unbiased=ent_from_pq(floor_ub / 2),
                ceiling_bits=ceiling, dispersion_fraction=achieved)


print("=" * 100)
print("IS THERE ANYTHING TO ALLOCATE?  per-question success distribution, from the SC arms")
print("=" * 100)
print("""
  entropy_bits = mean over questions of the entropy of the outcome, in bits.
                 0.00 = every question is deterministic (always right or always wrong)
                 1.00 = every question is a coin flip
  A router can only move questions whose outcome is not already fixed, so entropy_bits bounds what
  per-question allocation can possibly buy.""")

rows = []
for (model, dataset, budget), groups in sorted(sc_arms().items(), key=lambda kv: str(kv[0])):
    s = saturation(groups)
    rows.append(dict(model=model, dataset=dataset, budget=budget, **s))

print(f"\n  {'model':<18}{'dataset':<14}{'B':>6}{'n':>5}{'mean':>7}{'always':>8}{'frac_mid':>10}"
      f"{'ent_UB':>8}{'ceiling':>9}{'disp':>7}")
for r in sorted(rows, key=lambda x: (str(x["model"]), str(x["dataset"]), str(x["budget"]))):
    disp = (f"{r['dispersion_fraction']:.0%}"
            if r.get("dispersion_fraction") is not None else "n/a")
    print(f"  {str(r['model']):<18}{str(r['dataset']):<14}{str(r['budget']):>6}{r['n']:>5}"
          f"{r['mean']:>7.1%}{r['always']:>8}{r['frac_mid']:>10.0%}"
          f"{r['entropy_unbiased']:>8.3f}{r['ceiling_bits']:>9.2f}{disp:>7}")
print()
print("  ent_UB   bias-corrected entropy of the per-question outcome distribution, bits")
print("  ceiling  H(mean accuracy): the MOST dispersion that accuracy allows")
print("  disp     ent_UB / ceiling. 0% = every question deterministic, 100% = maximally spread")
print("           This is the accuracy-controlled column: raw entropy alone would favour whichever")
print("           benchmark happens to sit nearer p=0.5, where entropy is largest by construction.")
print()
print("  floor_UB / ent_UB are BIAS-CORRECTED. The raw floor understates variability, because at 4")
print("  samples a question whose true probability is 0.5 is recorded as all-or-nothing 2*0.5^4 =")
print("  12.5% of the time. The correction uses the unbiased estimator of p(1-p),")
print("  (k/m)*((m-k)/(m-1)), so measured 'always' is an over-count and raw entropy an under-count.")

print(f"\n{'=' * 100}")
print("WHAT IT SHOWS")
if rows:
    print(f"""
  ON MATH500 AT THESE MODEL SIZES THE BENCHMARK IS NEARLY ALL-OR-NOTHING. For {rows[0]['model']} at
  B={rows[0]['budget']}, {rows[0]['always']}/{rows[0]['n']} questions have the same outcome in all
  four samples, and the per-question success distribution carries an estimated
  {rows[0]['entropy_unbiased']:.2f} bits of entropy against a maximum of 1.00.

  A budget can only change a question's outcome if that outcome is not already determined. Where
  entropy is near zero, per-question allocation has no target -- NOT because the estimator is bad, but
  because there is nothing for a budget to change.

  THIS REFRAMES, RATHER THAN EXPLAINS, THE OTHER RESULTS, and the distinction matters:

    - the flat accuracy curve: consistent with moving the budget moving no outcome
    - the small oracle headroom (+2.5 to +6.7 on MATH500): the ceiling a router can reach cannot
      exceed what the middle of the distribution allows
    - the single-sample noise floor: THIS IS THE SAME QUANTITY. The floor is mean 2p(1-p); the
      variability a router can act on is also p(1-p). An earlier version of this script called them
      "two faces of one finding", which overstated it -- they ARE one finding, and what is new here
      is the reading, not the measurement.

  SO WHAT IS ACTUALLY NEW: the claim that the floor is not merely a measurement artifact to disclose
  but a bound on the achievable gain of per-question allocation. That follows because a question with
  p = 0 or p = 1 is unmoved by any budget, and it is a stronger statement than the paper currently
  makes.""")

print(f"\n{'=' * 100}")
print("THE OUT-OF-SAMPLE TEST, RUN ON THE DATA WE HAVE")
print("""  The mechanism predicts allocation pays where the middle of the distribution is populated. Our
  independent oracle-headroom measurement orders the two benchmarks as MATH500 +2.5 to +6.7 against
  AIME +8.3. If the mechanism is right, AIME must be LESS saturated than MATH500. That is checkable
  from the one AIME self-consistency arm in the repository, and it is the only out-of-sample test this
  mechanism has -- a different benchmark, not a re-reading of the same numbers.""")

aime = {k: v for k, v in sc_arms().items()
        if "aime" in str(k[1]).lower()}
if aime:
    for (model, dataset, budget), groups in sorted(aime.items(), key=lambda kv: str(kv[0])):
        s = saturation(groups)
        print(f"\n  {model} / {dataset} @ B={budget}: n={s['n']}  mean {s['mean']:.1%}  "
              f"always {s['always']}/{s['n']} ({s['always'] / s['n']:.0%})  "
              f"floor_UB {s['floor_unbiased']:.1%}  ent_UB {s['entropy_unbiased']:.3f}")
    m = [r for r in rows if r["dataset"] == "math500" and r["n"] >= 100]
    if m:
        mm = statistics.mean(r["entropy_unbiased"] for r in m)
        am = statistics.mean(s["entropy_unbiased"] for _, s in
                            [(k, saturation(v)) for k, v in aime.items()])
        print(f"\n  MATH500 mean ent_UB {mm:.3f}   AIME mean ent_UB {am:.3f}")
        print(f"  the mechanism predicts AIME > MATH500: "
              f"{'CONFIRMED' if am > mm else 'NOT CONFIRMED'}")
        if am <= mm:
            print("  -> the prediction FAILS on this comparison, which is reported as a failure of")
            print("     the mechanism rather than explained away. See the note below on why the")
            print("     comparison may not be clean.")
else:
    print("\n  no AIME self-consistency arm in the repository, so the prediction is UNTESTED.")
    print("  That is a genuine gap: the mechanism's only out-of-sample test needs one SC arm on a")
    print("  harder benchmark, which is ~1 h on the local 4B.")

print(f"""
  A CONFOUND TO STATE WHATEVER THE RESULT: mean accuracy differs between the two benchmarks, and
  entropy is maximised near 50% accuracy. If AIME sits closer to 50% than MATH500 does, higher
  entropy there is expected from the MARGINAL alone and does not by itself confirm that the middle is
  populated for a reason that allocation can exploit. The clean version of this test holds mean
  accuracy fixed and varies the dispersion, which needs a benchmark chosen for the purpose rather
  than the two we happen to have.""")
print("=" * 100)

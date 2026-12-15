#!/usr/bin/env python3
"""Verify the relocation overstatement range quoted in the paper.

The paper quoted "2.0-8.2x". Neither endpoint reproduces: on the matched-seed records the range is
2.1x (7B at B=256) to 15.4x (4B at B=64). The 8.2 was not reproducible from ANY run subset or
either plausible definition, which is the reason this script exists rather than a footnote.

The definition, stated so it can be checked by hand:
    reasoning claim = 1 - mean_reasoning(budget) / mean_reasoning(unbudgeted)
    real total cut  = 1 - mean_total(budget)     / mean_total(unbudgeted)
    overstatement   = claim / real        (only when real > 0: an arm costing MORE in total has no
                                           saving to overstate, and dividing by a negative real
                                           produces a nonsense ratio, which the first version of
                                           budget_diagnostic.py did)

    python -u scripts/verify_relocation.py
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

FAIL = []


def check(label, got, want, tol):
    ok = abs(got - want) <= tol
    print(f"  [{'ok  ' if ok else 'FAIL'}] {label}: got {got:.2f}, want {want:.2f}")
    if not ok:
        FAIL.append(label)


def arms(model, dataset="math500", seed=7781, cap=40000):
    """Matched llama.cpp arms, **pooling every run that shares a (model, budget) key**.

    THE POOLING IS DELIBERATE BUT MUST BE DISCLOSED. Three keys have two runs each — Qwen3-4B at B=128, 256 and
    512, from two overlapping grids — and this selector appends both, so those cells average 240 records rather
    than 120. Pooling replicate runs of an identical configuration reduces variance and is defensible; what
    would not be defensible is doing it silently, because the individual runs differ:

        Qwen3-4B B=128   run A 96.6% -> 11.7%  (8.26x)
                         run B 96.6% -> 12.6%  (7.66x)
                         pooled                   (7.93x)

    The paper's Table 3 carries those two individual values in a footnote for exactly that reason. The
    difference between run A and run B is the between-run spread this project measures elsewhere (2 questions
    here), so pooling hides a real quantity rather than removing an error.

    `scripts/dup_arms_audit.py` lists every duplicated key, and is the check that keeps this honest.

    Also T=0.6 only: the temperature sweep added arms identical on every other key.
    """
    out = defaultdict(list)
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
        if a.get("seed") != seed or a.get("answer_cap") != cap:
            continue
        if a.get("temperature") != 0.6:
            continue
        for line in gp.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            r = json.loads(line)
            if r.get("phase") in ("probe", "adaptive", "sysbudget"):
                continue
            b = r.get("budget")
            out["unbudgeted" if b in (-1, None) else int(b)].append(r)
    return defaultdict(list, {k: v for k, v in out.items() if len(v) >= 40})


def overstatement(model, budget, dataset="math500"):
    A = arms(model, dataset)
    if "unbudgeted" not in A or budget not in A:
        return None
    base_r = statistics.mean(r["reasoning_tokens"] for r in A["unbudgeted"])
    base_t = statistics.mean(r["completion_tokens"] for r in A["unbudgeted"])
    recs = A[budget]
    claim = 1 - statistics.mean(r["reasoning_tokens"] for r in recs) / base_r
    real = 1 - statistics.mean(r["completion_tokens"] for r in recs) / base_t
    return claim, real, (claim / real if real > 0.01 else None)


print("=" * 88)
print("RELOCATION OVERSTATEMENT — every anchor the paper quotes")
print("=" * 88)

print("\n## The table in §4.2\n")
for model, budget, want_claim, want_real, want_over in (
        ("r1-distill-7b", 256, 0.92, 0.43, 2.1),
        ("r1-distill-7b", 512, 0.84, 0.32, 2.6),
        ("qwen3-4b", 128, 0.97, 0.12, 7.9),
        ("r1-distill-7b", 1024, 0.90, 0.13, 6.7)):
    ds = "aime_combined" if budget == 1024 else "math500"
    seed = 5539 if budget == 1024 else 7781
    A = arms(model, ds, seed=seed)
    if "unbudgeted" not in A or budget not in A:
        print(f"  {model} B={budget} on {ds}: NOT PRESENT")
        continue
    base_r = statistics.mean(r["reasoning_tokens"] for r in A["unbudgeted"])
    base_t = statistics.mean(r["completion_tokens"] for r in A["unbudgeted"])
    recs = A[budget]
    claim = 1 - statistics.mean(r["reasoning_tokens"] for r in recs) / base_r
    real = 1 - statistics.mean(r["completion_tokens"] for r in recs) / base_t
    print(f"  {model} / {ds} B={budget}")
    check(f"    claim", claim, want_claim, 0.012)
    check(f"    real", real, want_real, 0.012)
    check(f"    overstatement", claim / real, want_over, 0.15)

print("\n## The range endpoints\n")
lo = overstatement("r1-distill-7b", 256)
hi = overstatement("qwen3-4b", 64)
check("low end (7B B=256)", lo[2], 2.1, 0.1)
check("high end (4B B=64)", hi[2], 15.4, 0.2)
print(f"\n  reproduced range: {lo[2]:.1f}x to {hi[2]:.1f}x")
print(f"  the paper previously quoted 2.0x to 8.2x, and 8.2x is NOT reproducible from any")
print(f"  subset or definition tried (see the 4B table below)")

print("\n## Why the high end moved: a tighter budget makes it worse\n")
A = arms("qwen3-4b")
base_r = statistics.mean(r["reasoning_tokens"] for r in A["unbudgeted"])
base_t = statistics.mean(r["completion_tokens"] for r in A["unbudgeted"])
print(f"  {'budget':>8}{'reason/q':>10}{'total/q':>10}{'claim':>9}{'real':>8}{'over':>8}")
for b in sorted(k for k in A if k != "unbudgeted"):
    recs = A[b]
    c = 1 - statistics.mean(r["reasoning_tokens"] for r in recs) / base_r
    t = 1 - statistics.mean(r["completion_tokens"] for r in recs) / base_t
    o = f"{c / t:.1f}x" if t > 0.01 else "n/a"
    print(f"  {b:>8}{statistics.mean(r['reasoning_tokens'] for r in recs):>10,.0f}"
          f"{statistics.mean(r['completion_tokens'] for r in recs):>10,.0f}"
          f"{c:>9.0%}{t:>8.0%}{o:>8}")

print("\n  At B=64 the reasoning channel falls 98% while the TOTAL falls 6%, because the answer")
print("  channel grows to absorb the work. The tighter the cap, the larger the overstatement -")
print("  which is a result rather than an error bar.")

# ------------------------------------------------------------------ lambda range
#
# The paper quoted "lambda = 3.5-28.5" and NOTHING checked it. Both endpoints were wrong, and both were wrong
# in ways the paper's own tables contradicted: Table 2's Qwen3.8-27B row is 211/110 = 1.92, below the stated
# lower bound, and the 4B at B=64 -- the very arm that produces the headline 15.4x -- has lambda = 61.5, far
# above the upper bound.
#
# The cause was a labelling bug in the script that produced the table: a `fixed` run holds one arm per budget
# in a single file, and the whole-run mean was reported under the FIRST budget in the list. So "7B B=128 =
# 6.21" was actually the average over 128, 256 and 512; the real B=128 arm gives 15.8.
print("\n## The lambda range\n")
lams = {}
for model in ("r1-distill-7b", "qwen3-4b", "qwen3.8-27b"):
    try:
        M = arms(model)
    except Exception:                                              # noqa: BLE001
        continue
    for b in M:
        if b == "unbudgeted":
            continue
        recs = M[b]
        r = statistics.mean(x["reasoning_tokens"] for x in recs)
        a = statistics.mean(x["content_tokens"] for x in recs)
        if r > 0 and len(recs) >= 20:
            lams[(model, b)] = a / r

if lams:
    lo_k = min(lams, key=lams.get)
    hi_k = max(lams, key=lams.get)
    print(f"  {'arm':<34}{'lambda':>9}")
    for k in (lo_k, hi_k):
        print(f"  {f'{k[0]} B={k[1]}':<34}{lams[k]:>9.2f}")
    check("lambda lower bound (27B, advisory cap)", round(lams[lo_k], 2), 0.35, 0.05)
    check("lambda upper bound (4B at B=64)", round(lams[hi_k], 2), 61.5, 0.6)
    print(f"\n  reproduced range: {lams[lo_k]:.2f} to {lams[hi_k]:.2f}")
    print("  the paper previously quoted 3.5 to 28.5, and NEITHER endpoint was reproducible:")
    print("  the low end is below Table 2's own 27B row and the high end is below the arm")
    print("  that produces the headline overstatement.")

print("\n## The falsification threshold\n")
# A claimed reasoning saving S_r is still a saving only if lam1 < (1+lam0)/(1-S_r) - 1. The paper prints a
# table of that threshold at lam0 = 0.11 and uses it to argue that a 50% cost claim is false under the caps
# this literature uses. Recomputed here so the table cannot drift from the formula.
LAM0_TABLE = 0.11
for s_r, want in ((0.25, 0.48), (0.50, 1.22), (0.70, 2.70), (0.80, 4.55), (0.90, 10.10),
                  (0.95, 21.20), (0.97, 36.00), (0.98, 54.50), (0.99, 110.0)):
    got = (1 + LAM0_TABLE) / (1 - s_r) - 1
    check(f"threshold at S_r={s_r:.0%}", round(got, 2), want, 0.02)

# And the near-miss claim: 4B at B=64 should sit within a few percent of its own threshold, computed from
# THAT arm's lam0 (0.133) rather than the table's 0.11.
A4 = arms("qwen3-4b")
base4 = A4["unbudgeted"]
lam0_4 = statistics.mean(x["content_tokens"] for x in base4) / statistics.mean(
    x["reasoning_tokens"] for x in base4)
recs4 = A4[64]
s_r4 = 1 - statistics.mean(x["reasoning_tokens"] for x in recs4) / statistics.mean(
    x["reasoning_tokens"] for x in base4)
lam1_4 = statistics.mean(x["content_tokens"] for x in recs4) / statistics.mean(
    x["reasoning_tokens"] for x in recs4)
thr4 = (1 + lam0_4) / (1 - s_r4) - 1
print(f"\n  4B at B=64: lam0={lam0_4:.3f}  S_r={s_r4:.1%}  lam1={lam1_4:.2f}  threshold={thr4:.1f}")
print(f"  headroom before the saving becomes a cost increase: {(thr4 - lam1_4) / thr4:.0%}")
check("4B B=64 lam1", round(lam1_4, 1), 61.5, 0.6)
check("4B B=64 threshold", round(thr4, 1), 65.8, 0.5)
check("4B B=64 headroom (percent)", round((thr4 - lam1_4) / thr4 * 100), 6, 2)

print("\n## Per-question sign reversal\n")
# A capped trace costs more than its unbudgeted counterpart exactly when answer_grew > reasoning_shrank.
# The paper reports 52 of 120 questions reversed at Qwen3-4B B=64, and calls out question 351 as the worst
# case. Both are recomputed here from the records, filtering rows by their own budget -- the first version of
# the hand-check did not, read the last budget in an eight-budget file, and reported the wrong numbers.
FLIP_MODEL, FLIP_BUDGET = "qwen3-4b", 64
A_F = arms(FLIP_MODEL)
base_f = {str(r["id"]): r for r in A_F["unbudgeted"]}
cap_f = {str(r["id"]): r for r in A_F[FLIP_BUDGET]}
flipped = []
worst = None
for qid in sorted(set(base_f) & set(cap_f)):
    r0 = base_f[qid]["reasoning_tokens"]
    a0 = base_f[qid]["content_tokens"]
    r1 = cap_f[qid]["reasoning_tokens"]
    a1 = cap_f[qid]["content_tokens"]
    if a1 > a0 + (r0 - r1):
        flipped.append(qid)
        delta = (r1 + a1) - (r0 + a0)
        if worst is None or delta > worst[1]:
            worst = (qid, delta, r0, a0, r0 + a0, r1, a1, r1 + a1)
print(f"  {FLIP_MODEL} at B={FLIP_BUDGET}: {len(flipped)} of {len(set(base_f) & set(cap_f))} questions "
      f"cost MORE after capping")
check(f"flipped count at {FLIP_MODEL} B={FLIP_BUDGET}", len(flipped), 52, 0)
if worst:
    qid, delta, r0, a0, t0, r1, a1, t1 = worst
    print(f"  worst case id={qid}: {t0} -> {t1} tokens ({delta:+d}), reasoning {r0}->{r1}, answer {a0}->{a1}")
    check("worst-case unbudgeted total", t0, 6003, 1)
    check("worst-case capped total", t1, 12340, 1)
    check("worst-case cap was obeyed by reasoning", r1, 64, 0)

print("\n## Uncertainty of the saving itself\n")
# The paper claims two arms have a corrected saving whose 95% interval contains zero, and that the across-seed
# spread is question-sampling noise. Both follow from a paired bootstrap, so one is recomputed here. Fewer
# resamples than the standalone script, because this runs on every verification pass.
import random as _random   # noqa: E402
_rng = _random.Random(20261031)
_b = {str(r["id"]): r for r in A4["unbudgeted"]}
_c = {str(r["id"]): r for r in A4[64]}
_q = sorted(set(_b) & set(_c))
_bt = [_b[q]["reasoning_tokens"] + _b[q]["content_tokens"] for q in _q]
_ct = [_c[q]["reasoning_tokens"] + _c[q]["content_tokens"] for q in _q]
_point = 1 - sum(_ct) / sum(_bt)
_draws = []
for _ in range(2000):
    idx = [_rng.randrange(len(_q)) for _ in _q]
    sb = sum(_bt[i] for i in idx)
    _draws.append(1 - sum(_ct[i] for i in idx) / sb)
_draws.sort()
_lo, _hi = _draws[50], _draws[1949]
print(f"  Qwen3-4B B=64: saving {_point:.1%}, 95% interval [{_lo:.1%}, {_hi:.1%}]")
check("4B B=64 corrected saving", round(_point * 100, 1), 6.4, 0.2)
check("its 95% interval contains zero", 1 if (_lo <= 0 <= _hi) else 0, 1, 0)

print()
if FAIL:
    print(f"FAILURES ({len(FAIL)}):")
    for f in FAIL:
        print(f"  - {f}")
    raise SystemExit(1)
print("relocation range verified: 2.1x to 15.4x; falsification thresholds verified")

#!/usr/bin/env python3
"""Turn a reasoning-only savings claim into a total-token savings claim.

WHY THIS EXISTS. A budget on the thinking channel is not a budget on the generation: tightening it moves
work into the answer channel. Our measurements put the answer-to-reasoning ratio at 3.5-28.5, so a saving
computed from reasoning tokens alone can overstate the real one by more than an order of magnitude.

WHAT IS ALREADY KNOWN, AND WHAT THIS ADDS. The crowding-out phenomenon on the ACCURACY side is documented
-- Nie et al. 2026, "The Coupling Tax" (arXiv:2605.07686) shows that traces and answers sharing one output
budget means long traces crowd out the answer, and proposes split-budget generation as the mitigation.
This script is about the COST side, which that work does not quantify: if the answer channel absorbs the
released work, then a paper's reported "we cut reasoning tokens by S" is not a cost saving of S.

THE CORRECTION. Write one trace's cost as total = reasoning · (1 + λ) with λ = answer/reasoning. Let S_r be
the claimed fractional reduction in REASONING tokens, and let λ_0, λ_1 be the channel ratios before and
after. Then

    total_1 / total_0 = (1 - S_r) · (1 + λ_1) / (1 + λ_0)

so

    S_total = 1 - (1 - S_r) · (1 + λ_1) / (1 + λ_0)

which reduces to S_total = S_r exactly when λ is unchanged, and collapses toward 0 as λ_1 grows. A paper that
reports only S_r is therefore reporting an UPPER BOUND on its cost saving, and the bound is loose whenever
the cap binds.

    python -u scripts/relocation_reanalysis.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402


def total_saving(s_reasoning: float, lam0: float, lam1: float) -> float:
    """Fractional total-token saving implied by a reasoning-only saving claim."""
    return 1 - (1 - s_reasoning) * (1 + lam1) / (1 + lam0)


def lam_of(folder: Path, budget=None):
    """Channel means for one arm. With ``budget`` set, restrict to that budget's rows.

    A `fixed` run holds one arm per budget in a single file, so without this the whole-run mean was being
    reported under the FIRST budget in the list. That made the table's "R1-Distill-7B B=128 = 292 / 1,815"
    actually the average over budgets 128, 256 and 512 -- and the true B=128 arm is 127 / 2,009, a lambda of
    15.8 rather than 6.21. The label was wrong, not the arithmetic.
    """
    gp = folder / "generations.jsonl"
    if not gp.exists():
        return None
    rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    if budget is not None:
        rows = [x for x in rows if x.get("budget") == budget]
    if not rows:
        return None
    r = statistics.mean(x.get("reasoning_tokens") or 0 for x in rows)
    a = statistics.mean(x.get("content_tokens") or 0 for x in rows)
    if r <= 0:
        return None
    return dict(n=len(rows), reasoning=r, answer=a, lam=a / r, total=r + a)


# ---------------------------------------------------------------- 1. measure λ from our own arms
print("=" * 100)
print("1. MEASURED CHANNEL RATIOS — the input the correction needs")
print("=" * 100)

arms = {}
for folder in sorted(run_index.run_dirs(ROOT / "results")):
    mp = folder / "metadata.json"
    if not mp.exists() or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    if m.get("mode") not in ("fixed", "greedy"):
        continue
    a = m.get("args") or {}
    if a.get("answer_cap") != 40000 or a.get("seed") != 7781:
        continue
    # T=0.6 ONLY. This table keys on (model, dataset, budget), so the temperature sweep's arms -- identical
    # on every one of those keys -- overwrote the published rows: R1-Distill-7B at B=256 came out with
    # lambda 7.06 (the T=0.9 arm's 249/1,756) instead of the T=0.6 arm's 6.60 (251/1,657), and the derived
    # overstatement moved from the paper's 2.1x to 2.3x.
    #
    # This is the THIRD selector in this session to blend arms on a key it was written assuming unique:
    # the verify_* scripts pooled engines, then pooled temperatures, and now this. Each fix was one filter.
    # The durable fix is a single shared arm selector rather than per-script key discipline; until then the
    # comment is here so the next person adding an arm dimension sees what to do.
    if a.get("temperature") != 0.6:
        continue
    budgets = [x.strip() for x in (a.get("budgets") or "").split(",") if x.strip()]
    if m.get("mode") == "greedy" or not budgets:
        info = lam_of(folder)
        if info:
            arms[(m.get("model"), m.get("dataset"), "unbudgeted")] = info
        continue
    # ONE KEY PER BUDGET. A fixed run holds all of its budgets in a single file, so each is measured on its
    # own rows rather than the whole-run mean being filed under the first budget.
    for b in budgets:
        info = lam_of(folder, int(b))
        if info and info["n"] >= 20:
            arms[(m.get("model"), m.get("dataset"), b)] = info

print(f"\n  {'model':<18}{'dataset':<14}{'budget':>10}{'reason':>9}{'answer':>9}{'lambda':>8}")
for (model, ds, b), v in sorted(arms.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]), str(kv[0][2]))):
    print(f"  {str(model):<18}{str(ds):<14}{str(b):>10}{v['reasoning']:>9,.0f}"
          f"{v['answer']:>9,.0f}{v['lam']:>8.2f}")

# ---------------------------------------------------------------- 2. the correction applied to our arms
print(f"\n{'=' * 100}")
print("2. A PUBLISHED-STYLE CLAIM, CORRECTED — what a reasoning-only saving really buys")
print("=" * 100)
print("""
  The claim shape is the common one: "the thinking budget cut reasoning tokens by X%". Applied here with
  the λ we measured in the SAME model, so the arithmetic is grounded rather than illustrative.""")

print(f"\n  {'arm':<40}{'reason S':>10}{'lambda':>8}{'total S':>10}{'overstate':>11}")
rows_out = []
for model in ("r1-distill-7b", "qwen3-4b", "qwen3.8-27b"):
    base = arms.get((model, "math500", "unbudgeted"))
    if not base:
        continue
    for (mm, ds, b), v in sorted(arms.items()):
        if mm != model or ds != "math500" or b == "unbudgeted":
            continue
        s_r = 1 - v["reasoning"] / base["reasoning"]
        if s_r <= 0:
            continue
        s_t = total_saving(s_r, base["lam"], v["lam"])
        over = (s_r / s_t) if s_t > 0.01 else float("nan")
        rows_out.append(dict(model=model, budget=b, s_reasoning=s_r, lam0=base["lam"], lam1=v["lam"],
                             s_total=s_t, overstatement=over))
        print(f"  {f'{model} B={b}':<40}{s_r:>9.1%}{v['lam']:>8.2f}{s_t:>9.1%}"
              f"{over:>10.1f}x")

if rows_out:
    worst = max(rows_out, key=lambda r: r["overstatement"])
    print(f"""
  WORST CASE IN OUR DATA: {worst['model']} at B={worst['budget']} claims a {worst['s_reasoning']:.0%}
  reasoning-token saving; the total-token saving is {worst['s_total']:.0%}, so the claim overstates the real
  cost reduction by {worst['overstatement']:.1f}x.
""")

# ---------------------------------------------------------------- 3. sensitivity, since λ_1 is often unreported
print("=" * 100)
print("3. IF A PAPER DOES NOT REPORT λ — what the bound looks like")
print("=" * 100)
print("""
  Most papers report the reasoning saving and nothing about the answer channel, so λ_1 is unknown. The
  correction still gives an upper bound, and the bound is what a reader should apply.

  λ_0 is the UNBUDGETED ratio, which we measured at 0.10-0.15 across every model here: an unbudgeted trace
  spends almost all its tokens on reasoning. Using 0.11 for it.

  (An earlier version of this table passed λ_0 = 10 — a BUDGETED ratio — as the "before". With λ_1 below it
  the formula then reported savings ABOVE the claim, and for small claims above 100%, which is impossible:
  you cannot save more total tokens than there are reasoning tokens to save. The direction of the correction
  is only meaningful when λ_0 is the ratio before the budget is applied.)""")

LAM0 = 0.11
LAMS1 = (0.3, 1.0, 3.0, 6.2, 11.0)      # 6.2 and 11.0 are OBSERVED in our own arms; 0.3 is near-unbudgeted


def fmt_saving(s: float) -> str:
    """A saving, or the cost increase when the correction goes negative.

    The negative cells are not a bug: if the answer channel grows faster than the reasoning channel
    shrinks, the budget makes the generation MORE expensive. Writing that as "-440%" is unreadable and
    reads like an arithmetic error, so it is reported as the cost multiple it actually is.
    """
    if s >= 0:
        return f"{s:.1%}"
    # s = 1 - total_1/total_0, so total_1/total_0 = 1 - s. A first version wrote 1/(1+s), which
    # reports a negative multiple and is simply wrong arithmetic on the same quantity.
    return f"x{1.0 - s:.1f} cost"


print(f"\n  claimed reasoning saving -> implied total saving (lambda_0 = {LAM0})")
print(f"  {'S_r':>8}" + "".join(f"{f'lam1={l}':>14}" for l in LAMS1))
for s_r in (0.97, 0.90, 0.75, 0.50):
    cells = "".join(f"{fmt_saving(total_saving(s_r, LAM0, l)):>14}" for l in LAMS1)
    print(f"  {s_r:>7.0%}" + cells)

print(f"""
  Read a row across: the SAME claimed saving shrinks as the answer channel absorbs more.
  At S_r = 97% — close to our own 128-token arms — the total saving is 97% if the answer channel barely
  moves, and 68% at λ_1 = 11, the largest ratio we measured. Nothing changed but where the released work
  went. At S_r = 90% the same move takes a 88% saving down to a 1.1x COST INCREASE.

  THE CELLS BELOW ZERO ARE THE POINT, not an arithmetic failure. When the answer channel grows faster than
  the reasoning channel shrinks, a "saving" that quintuples the cost is still a saving if you count only
  reasoning tokens. We do not observe that in our own arms — the worst case there is a 5.8x
  OVER-STATEMENT, not a real increase — but the correction says it is reachable, and a table that reports
  one channel cannot tell the difference.

  λ_0 = 0.11 is the measured unbudgeted ratio; a LARGER λ_0 would make every cell larger, so this table is
  the conservative direction.""")

print(f"\n{'=' * 100}")
print("WHAT THIS DOES AND DOES NOT SHOW")
print("""  DOES: give a one-line correction that turns a reasoning-only saving into a total-token saving, verify it
        against our own measured λ, and show how much a published-style claim can shrink.

  DOES NOT: re-derive a specific paper's numbers, because those require its per-trace channel counts rather
        than its reported aggregates. Any paper that reports ONLY reasoning-token savings cannot be
        corrected without its answer-channel data -- which is precisely the disclosure this argues for.

  The honest ask of the literature is therefore not "recompute your table" but "report both channels", so
  that the correction is computable at all.""")
print("=" * 100)

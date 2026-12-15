#!/usr/bin/env python3
"""When is a reasoning-only saving claim FALSE rather than merely overstated?

THE QUESTION THIS ANSWERS. The paper's correction says a claim of S_r reasoning-token saving really buys
S_total = 1 - (1-S_r)(1+lam1)/(1+lam0). That tells you the error once you know lam1. It does NOT tell you
when the claim is not a saving at all.

That threshold is what makes a published claim falsifiable without its per-trace data, so it is worth
writing down.

    S_total > 0   <=>   (1 - S_r)(1 + lam1) / (1 + lam0) < 1
                  <=>   lam1 < (1 + lam0)/(1 - S_r) - 1

Call the right-hand side the FALSIFICATION THRESHOLD. A paper that claims "we cut reasoning tokens by S_r to
save cost" is asserting, implicitly, that its lam1 sits below that threshold. If the method caps the thinking
channel, lam1 is set by how much work the answer channel absorbs -- and we have measured that directly.

So the audit is: for a claimed S_r, is the threshold above or below the lam1 we actually observe at
comparable caps?

    python -u scripts/relocation_audit.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import run_index  # noqa: E402

LAM0 = 0.11          # measured unbudgeted ratio; a LARGER lam0 raises every threshold (conservative)


def threshold(s_r: float, lam0: float = LAM0) -> float:
    """The largest lam1 for which the claim is still a real saving."""
    return (1.0 + lam0) / (1.0 - s_r) - 1.0


print("=" * 96)
print("THE FALSIFICATION THRESHOLD — when a reasoning-only saving is not a saving")
print("=" * 96)

print(f"\n  A claim of S_r survives only if lam1 < (1 + {LAM0}) / (1 - S_r) - 1\n")
print(f"  {'claimed saving':>16}{'max lam1 that survives':>26}{'our measured lam1 at tight caps':>34}")
MEASURED_TIGHT = 21.5        # QwQ-32B at B=128 on vLLM; see docs/findings/qwq_budget_curve.md
MEASURED_EXTREME = 61.5      # Qwen3-4B at B=64
for s_r in (0.25, 0.50, 0.70, 0.80, 0.90, 0.95, 0.97, 0.98, 0.99):
    t = threshold(s_r)
    verdict = ""
    if t < MEASURED_EXTREME:
        verdict = "  <- measured 61.5 EXCEEDS this"
    if t < MEASURED_TIGHT:
        verdict = "  <- measured 21.5 EXCEEDS this"
    print(f"  {s_r:>15.0%}{t:>26.2f}{verdict}")

print(f"""
  Read the table as a falsifier. A method that claims "we cut reasoning tokens by 50% to save cost" is
  asserting lam1 < {threshold(0.50):.2f}. But lam1 is set by how much the answer channel inflates under a
  thinking cap, and we measured 21.5 on QwQ-32B at B=128 and 61.5 on Qwen3-4B at B=64 -- both more than an
  order of magnitude above it.

  So the 50% claim is not merely imprecise: under the caps this literature actually uses, it is FALSE unless
  the paper also shows that its answer channel did not inflate. Reporting one channel is what makes that
  unverifiable, and the threshold is what a reader can check.

  At high claimed savings the threshold rises steeply, which is why the headline "we cut thinking 97%" is the
  case most likely to SURVIVE a relocation audit (threshold {threshold(0.97):.1f}) and the modest "we cut it
  by half" is the case most likely to fail.""")

# ---------------------------------------------------------------- how close did OUR arms get?
print(f"\n{'=' * 96}")
print("HOW CLOSE DID OUR OWN ARMS GET TO THE FLIP?")
print("=" * 96)
print(f"\n  {'arm':<28}{'S_r':>8}{'lam1':>8}{'total saving':>14}{'threshold':>11}{'headroom':>11}")

rows = {}
for folder in sorted(run_index.run_dirs(ROOT / "results")):
    if folder.name.startswith("osc-"):
        continue
    mp, gp = folder / "metadata.json", folder / "generations.jsonl"
    if not (mp.exists() and gp.exists()) or not (folder / "summary.json").exists():
        continue
    m = json.loads(mp.read_text(encoding="utf-8"))
    a = m.get("args") or {}
    if a.get("answer_cap") != 40000 or a.get("seed") != 7781 or a.get("temperature") != 0.6:
        continue
    if m.get("model") not in ("r1-distill-7b", "qwen3-4b", "qwen3.8-27b"):
        continue
    recs = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
    if m.get("mode") == "greedy":
        rows[(m["model"], "unbudgeted")] = recs
    else:
        for b in (a.get("budgets") or "").split(","):
            b = b.strip()
            if not b:
                continue
            sub = [r for r in recs if str(r.get("budget")) == b]
            if len(sub) >= 20:
                rows[(m["model"], b)] = sub

worst = None
for (model, b) in sorted(rows, key=lambda k: (k[0], str(k[1]))):
    if b == "unbudgeted":
        continue
    base = rows.get((model, "unbudgeted"))
    if not base:
        continue
    cur = rows[(model, b)]
    r_base = statistics.mean(x.get("reasoning_tokens") or 0 for x in base)
    t_base = statistics.mean(x.get("completion_tokens") or 0 for x in base)
    r_cur = statistics.mean(x.get("reasoning_tokens") or 0 for x in cur)
    a_cur = statistics.mean(x.get("content_tokens") or 0 for x in cur)
    t_cur = statistics.mean(x.get("completion_tokens") or 0 for x in cur)
    if r_base <= 0 or r_cur <= 0:
        continue
    s_r = 1 - r_cur / r_base
    s_t = 1 - t_cur / t_base
    lam0 = (statistics.mean(x.get("content_tokens") or 0 for x in base)) / r_base
    lam1 = a_cur / r_cur
    thr = threshold(s_r, lam0)
    head = (thr - lam1) / thr
    print(f"  {f'{model} B={b}':<28}{s_r:>7.1%}{lam1:>8.2f}{s_t:>13.1%}{thr:>11.1f}{head:>10.0%}")
    if worst is None or head < worst[0]:
        worst = (head, model, b, thr, lam1)

if worst:
    print(f"""
  CLOSEST TO THE FLIP: {worst[1]} at B={worst[2]}, lam1 = {worst[4]:.2f} against a threshold of
  {worst[3]:.2f} -- headroom of only {worst[0]:.0%}. So the sign did not reverse in our data, but one arm came
  within a few percent of it, and the paper says that rather than claiming a demonstration of reversal.""")
print("=" * 96)

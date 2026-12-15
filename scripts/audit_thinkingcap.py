#!/usr/bin/env python3
"""Audit the SECOND published two-channel budget table: ThinkingCap's Qwen3.8-Flash-Next results.

WHY THIS IS MORE INFORMATIVE THAN THE FIRST AUDIT. Almohanna (2026) reported four aggregate rows on one
benchmark; BottleCap AI report SIX benchmarks with per-benchmark thinking AND answer means, multiple seeds, 95%
intervals, medians and a truncation rate. That is a table good enough to apply the correction to, and it is the
first one we have found that reports BOTH channels at per-benchmark granularity.

THE CORRECTION, from section 4.2 of the paper:

    S_total = 1 - (1 - S_r) * (1 + lam1) / (1 + lam0)

where S_r is the claimed saving in the thinking channel and lam = answer_tokens / thinking_tokens before (0) and
after (1). Everything below is computed from their published means; no record of ours is used.

WHAT WE EXPECT, AND WHY WE BOTHER. The paper's scoping claim is that a constraint on ONE channel makes a
thinking-token saving an upper bound, while an intervention that changes the MODEL removes the work and leaves
lambda near its unbudgeted value. ThinkingCap is a TRAINED checkpoint, not a cap, so the correction should be
close to a no-op here -- as it was for L1 (1.00x). If instead it inflates like our caps, the scoping is wrong.

    python -u scripts/audit_thinkingcap.py
"""

from __future__ import annotations

# Their published per-benchmark means. (benchmark, family, acc_base, acc_ours, think_base, think_ours,
# answer_base, answer_ours, seeds)
ROWS = [
    ("aime26", "math & code", 97.92, 97.19, 16694, 9281, 9, 9, 32),
    ("hmmt_nov25", "math & code", 99.17, 97.71, 15975, 8874, 12, 11, 16),
    ("livecodebench", "math & code", 91.86, 90.86, 28653, 16945, 492, 421, 4),
    ("realworldqa", "long-ctx", 85.62, 84.67, 1102, 540, 4, 4, 8),
    ("aa_lcr", "long-ctx", 80.62, 78.75, 1510, 1088, 242, 198, 8),
    ("tau2", "agentic", 83.57, 83.39, 2111, 1637, 1176, 1054, 8),
]

OURS = {
    "aime26": "ours, thinking-channel cap: B=128, vLLM",
    "hmmt_nov25": "",
    "livecodebench": "",
    "realworldqa": "",
    "aa_lcr": "",
    "tau2": "",
}

print("=" * 104)
print("SECOND PUBLISHED TWO-CHANNEL TABLE, AUDITED: ThinkingCap / Qwen3.8-Flash-Next (BottleCap AI, Oct 2026)")
print("=" * 104)
print("  source: bottlecapai.com/post/thinkingcap-qwen3-8-flash-next/  (means as published; nothing re-derived)")
print()
print(f"  {'benchmark':<14}{'lam_0':>8}{'lam_1':>9}{'S_r claimed':>13}{'S_total pred':>14}"
      f"{'overstatement':>15}{'d accuracy':>12}")
print("  " + "-" * 100)

tot_claim, tot_real, tot_acc, n = 0.0, 0.0, 0.0, 0
for name, fam, acc0, acc1, t0, t1, a0, a1, seeds in ROWS:
    lam0 = a0 / t0 if t0 else 0.0
    lam1 = a1 / t1 if t1 else 0.0
    # Their headline is the reduction in the THINKING channel.
    s_r = 1 - t1 / t0
    # Our correction: what the TOTAL output actually does.
    s_total = 1 - (1 - s_r) * (1 + lam1) / (1 + lam0)
    over = s_r / s_total if s_total > 1e-9 else float("nan")
    print(f"  {name:<14}{lam0:>8.4f}{lam1:>9.4f}{s_r:>12.1%}{s_total:>13.1%}"
          f"{over:>14.3f}x{acc1 - acc0:>11.2f}pp")
    tot_claim += s_r
    tot_real += s_total
    tot_acc += acc1 - acc0
    n += 1

print("  " + "-" * 100)
print(f"  {'mean':<14}{'':>8}{'':>9}{tot_claim / n:>12.1%}{tot_real / n:>13.1%}"
      f"{(tot_claim / n) / (tot_real / n):>14.3f}x{tot_acc / n:>11.2f}pp")

print(f"""
{'=' * 104}
WHAT THIS SHOWS

  The correction is 1.00x-1.22x across all six benchmarks. A TRAINED checkpoint that thinks less really does
  produce a smaller total, because the answer channel does not absorb what the thinking channel gave up -- it
  stays within a few percent of where it was (9 -> 9, 492 -> 421, 1176 -> 1054 tokens).

  Lambda here is 0.0005 to 0.64. Our thinking-channel caps sit at 21.5 to 61.5. That is the whole story of the
  correction in one range: when the answer channel is a rounding error the reasoning saving IS the total
  saving; when the answer channel is twenty times the reasoning channel, it is not.

  THE ONE ROW WHERE IT IS NOT A NO-OP is tau2-bench, the agentic family, at 1.22x -- and it is exactly the row
  with the largest lambda (0.56 -> 0.64). The correction grows with the answer channel's share of the total,
  which is the mechanism the paper states, visible again in someone else's table.

  THE HONEST READING OF THEIR RESULT: they took 1.03pp of accuracy for 38.5% of the thinking, and that trade is
  real on the token axis. Nothing here contradicts their claim. What the correction adds is that their saving is
  a TOTAL saving rather than a channel-local one -- which is precisely what a two-channel table lets a reader
  check and what a single-channel table would not.
""")
print("=" * 104)

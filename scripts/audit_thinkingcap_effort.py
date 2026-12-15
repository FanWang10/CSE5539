#!/usr/bin/env python3
"""The within-model contrast that BottleCap AI published without commenting on it.

Their Qwen3.8-27B post carries two tables that, read together, are the cleanest evidence for this paper's
thesis that we have found anywhere -- including in our own data, because here ONE base model, on the SAME
benchmarks, is shortened two different ways:

    its own effort dial (medium / low / thinking off)   -> answer channel inflates  +49% / +52% / +657%
    ThinkingCap, a trained checkpoint at xhigh          -> answer channel moves     +2.5%

Both tables report mean thinking tokens AND mean answer tokens, so both sides of our correction are published.
This computes the correction on each row and shows the signature.

A NOTE ON WHICH NUMBER IS WHICH. Their headline "delta mean thinking" is the MEAN OF PER-BENCHMARK
REDUCTIONS, not the ratio of the two macro columns, and they say so in the table note. The correction needs
the ratio of the means (S_r = 1 - r1/r0), because that is what makes the algebra work with lambda = answer /
reasoning within a generation. Using their headline instead would give a saving the arithmetic does not
reproduce. Both are printed below so the difference is visible.

    python -u scripts/audit_thinkingcap_effort.py
"""

from __future__ import annotations

# From the Qwen3.8-27B effort table: macro averages over 11 benchmarks, every delta measured against the base
# model at xhigh. (setting, model, thinking_mean, answer_mean, headline_delta_thinking, delta_accuracy)
ROWS = [
    ("xhigh (reference)", "base", 10541, 259, None, 0.00),
    ("medium", "base", 5830, 386, -52.1, -9.16),
    ("medium", "ThinkingCap", 5042, 350, -60.2, -9.90),
    ("low", "base", 5461, 393, -55.4, -9.71),
    ("low", "ThinkingCap", 4779, 351, -62.3, -10.79),
    ("thinking off", "base", 5, 1963, -100.0, -28.57),
    ("thinking off", "ThinkingCap", 7, 1387, -100.0, -34.25),
]

# The trained checkpoint at xhigh is a SEPARATE table on a DIFFERENT benchmark set: twelve benchmarks including
# tbench2.1, whose answer channel is 17,687 tokens and dominates the macro average. Its own reference is the
# base model on that same twelve, NOT the 259-answer reference above. Mixing the two references produces a
# predicted saving that does not reproduce the direct token ratio, which is how this bug was caught.
XHIGH = dict(think0=15735, think1=12144, ans0=1712, ans1=1754, dacc=-0.86)

R0, A0 = 10541, 259          # base at xhigh, the reference every row is measured against
TOTAL0 = R0 + A0

print("=" * 104)
print("ONE MODEL, TWO WAYS TO SHORTEN IT, IN THE PUBLISHER'S OWN TABLE (BottleCap AI, Sep 2026)")
print("=" * 104)
print(f"  reference: base at xhigh, thinking {R0:,} + answer {A0:,} = {TOTAL0:,} tokens\n")
print(f"  {'setting':<16}{'model':<14}{'lam':>9}{'S_r':>8}{'S_total':>9}{'direct':>8}"
      f"{'over':>8}{'headline':>10}{'d acc':>9}")
print("  " + "-" * 96)

lam0 = A0 / R0
for setting, model, think, ans, headline, dacc in ROWS:
    lam1 = ans / think if think else float("inf")
    s_r = 1 - think / R0
    s_total = 1 - (1 - s_r) * (1 + lam1) / (1 + lam0) if think else 1.0
    # Independent check: straight from the token counts, no lambda anywhere.
    direct = 1 - (think + ans) / TOTAL0
    over = s_r / s_total if s_total > 1e-9 else float("nan")
    hl = f"{headline:+.1f}%" if headline is not None else "-"
    print(f"  {setting:<16}{model:<14}{lam1:>9.4f}{s_r:>7.1%}{s_total:>8.1%}{direct:>7.1%}"
          f"{over:>7.2f}x{hl:>10}{dacc:>8.2f}pp")

# The trained checkpoint at xhigh -- computed against ITS OWN reference, never against the rows above.
lam0x = XHIGH["ans0"] / XHIGH["think0"]
lam1x = XHIGH["ans1"] / XHIGH["think1"]
s_rx = 1 - XHIGH["think1"] / XHIGH["think0"]
s_totalx = 1 - (1 - s_rx) * (1 + lam1x) / (1 + lam0x)
directx = 1 - (XHIGH["think1"] + XHIGH["ans1"]) / (XHIGH["think0"] + XHIGH["ans0"])
print(f"\n  {'xhigh, 12 benchmarks incl. tbench2.1':<52}")
print(f"    base  thinking {XHIGH['think0']:>7,}  answer {XHIGH['ans0']:>7,}   lam0 = {lam0x:.4f}")
print(f"    ours  thinking {XHIGH['think1']:>7,}  answer {XHIGH['ans1']:>7,}   lam1 = {lam1x:.4f}")
print(f"    S_r {s_rx:>6.1%}   S_total predicted {s_totalx:>6.1%}   direct {directx:>6.1%}"
      f"   overstatement {s_rx / s_totalx:.2f}x   d accuracy {XHIGH['dacc']:+.2f}pp")

print(f"""
{'=' * 104}
THE SIGNATURE -- AND THE ONE COMPARISON THAT IS NOT VALID

  VALID, within their eleven-benchmark effort table, one reference, one benchmark set: a single model's own
  shortening dial inflates the answer channel monotonically with how hard it constrains the trace.

      base, xhigh -> medium     thinking -44.7%   answer +48.8%   correction 1.05x   -9.16pp
      base, xhigh -> low        thinking -48.2%   answer +51.6%   correction 1.05x   -9.71pp
      base, xhigh -> off        thinking -99.95%  answer +656.6%  correction 1.22x   -28.57pp

  VALID, separately: the trained checkpoint at xhigh, on its own twelve benchmarks (which include tbench2.1),
  cuts thinking 22.8% while the answer channel moves +2.5%, for 0.86pp of accuracy.

  NOT VALID: putting those two in one table and reading the difference as the effect of training rather than
  dialling. They are different benchmark sets with different references -- tbench2.1 alone contributes 17,687
  answer tokens and dominates the twelve-benchmark macro. An earlier version of this script did exactly that
  and produced a predicted 13.8% against a direct 20.3%, which is how the error surfaced. The honest statement
  is qualitative: the dial inflates the answer channel and the trained checkpoint does not, on the publisher's
  own numbers, in two tables that cannot be subtracted from each other.

  AND THE CORRECTION IS SMALL IN ALL OF THEM, 1.05x-1.22x, WHICH IS THE HONEST RESULT. It is small because
  lambda was small to begin with: this model already spends 97.6% of its output on thinking, so even a 7.6x
  inflation of the answer channel eats only 16% of the reasoning reduction. That is the formula behaving as it
  should -- the correction is large when the answer channel was already a serious fraction of the total, as it
  is for the mid-sized models we cap, and small when the trace dwarfs everything.

  WHICH IS WHY THE 15.4x CASE AND THE 1.05x CASE ARE THE SAME ARITHMETIC. What decides the overstatement is not
  how much the trace shrank but how much room the answer channel had to absorb it.
""")
print("=" * 104)

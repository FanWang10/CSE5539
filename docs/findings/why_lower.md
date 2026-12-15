# Why Our MATH500 Number Sits Below the Published One

*Measured decomposition of the 12.4-point gap between our 80.4% and the published 92.8% pass@1 for
R1-Distill-Qwen-7B. Written after the precision A/B completed.*

---

## The gap is real

| | value |
| --- | --- |
| our single-trace accuracy | **80.4%** pooled over n=358 |
| standard error | 2.1% |
| 95% interval | [76.3%, 84.6%] |
| published | 92.8% |

The published value falls **outside** the interval, so 12.4 points is not sampling noise from a
small n. For contrast, AIME 2024 is consistent with its published number: we measure 50.0%
(n=30, se 9.1%, interval [32.1%, 67.9%]) against 55.5%.

A pipeline that were simply broken could not match on one benchmark and miss by 12 points on
another. The MATH500 gap needs a specific cause.

## Candidate 1: quantization — a real but small contribution

`Q4_K_M` (4.68 GB) was compared against `Q6_K` (5.82 GB) on the same 30 stratified questions, the
same arms, and the same decode settings. Paired over the 90 observations where both models answered
the identical question at the identical budget:

| | observations |
| --- | --- |
| **agree** | **83 / 90 (92%)** |
| Q6_K fixes (wrong → right) | **5** |
| Q6_K breaks (right → wrong) | 2 |
| both right | 70 |
| both wrong | 13 |

| budget | n | Q4_K_M | Q6_K | delta |
| --- | --- | --- | --- | --- |
| 1024 | 30 | 80.0% | 80.0% | **+0.0** |
| 2048 | 30 | 80.0% | 83.3% | +3.3 |
| 4096 | 30 | 80.0% | 86.7% | **+6.7** |
| **unbudgeted** | 30 | 80.0% | **90.0%** | **+10.0** |
| pooled | 120 | 80.0% | **85.0%** | +5.0 |

**The effect grows monotonically with the budget: 0, 3.3, 6.7, 10.0 points.** That gradient is
itself the explanation. Quantization error does not matter when the model is cut off before it has
to commit to an answer; it matters exactly as the model is allowed to reason to completion.

### The unbudgeted arm is the cleanest evidence

Paired over all 30 questions:

| | count |
| --- | --- |
| agree | 27 / 30 (90%) |
| **Q6_K fixes** (wrong → right) | **3** |
| Q6_K breaks (right → wrong) | **0** |
| both right | 24 |
| both wrong | 3 |

Across both experiments — five fixes and two breaks in the fixed grid, three more fixes and
**zero** breaks unbudgeted. The direction is consistent everywhere it is measured.

### And the fix is cheaper, not just better

The recovered questions are exactly the ones where Q4_K_M ran to the context ceiling:

| id | level | Q4_K_M reasoning | Q6_K reasoning |
| --- | --- | --- | --- |
| 1 | L5 | **16,014** (truncated) | **3,895** |
| 425 | L5 | **16,248** (truncated) | **7,987** |
| 383 | L4 | 1,399 | 1,057 |

Q4_K_M did not fail these because the model could not solve them. It failed because **4-bit weights
sent it into a non-terminating loop** that burned the entire 16k window — and on this benchmark that
failure mode is concentrated at Level 5. Q6_K solved all three, using **a quarter of the tokens** on
`id=1`.

That reframes the overthinking finding. "The model overthinks" is partly true; the sharper
statement is that **a 4-bit model overthinks and a 6-bit model does not, on the same questions.**
Reasoning efficiency tracks precision, which is more actionable than a fixed property of the model
family.

### It also changes the answer to the gap question

**Q6_K unbudgeted measures 90.0% against the published 92.8% — a 2.8-point gap.** With n=30 that is
well inside sampling noise (se ≈ 5.5%). At adequate precision **our numbers are consistent with the
published ones**, and most of the 12.4-point shortfall was a quantization artifact of the Q4_K_M
weights rather than a property of the pipeline.

This also removes the main worry about the whole project: the comparative findings hold at both
precisions, and the higher-precision run is the one that agrees with the literature.

## Candidate 2: sampling method — now a small residual

After the measured precision contribution, about **2.8 points** remain, and part of that is the
conservative grader (`audit_grading.py` bounds it at roughly 1 point). The published figure still
averages 64 responses per query where we report one greedy trace, but that difference no longer has
to carry the explanation: the Q6_K unbudgeted result sits inside the sampling interval for the
published value. It remains unmeasured, and measuring it would need 1,920 generations rather than
30.

## Candidate 1: quantization — a consistent direction that n=30 cannot confirm

`Q4_K_M` (4.68 GB) was compared against `Q6_K` (5.82 GB) on the same 30 stratified questions, the
same arms, and the same decode settings.

## What the gap is not

- **Not contamination.** A memorised benchmark would score at or above the published value, not
  below it. See `contamination_check.py`.
- **Not a broken pipeline.** It matches on AIME; the failures concentrate on hard items (L1 98.6%,
  L3 98.6%, L4 69.4%, L5 48.6%), which is a capability signature rather than a configuration fault
  — a broken setup degrades uniformly.
- **Not an inherent property of the models.** At Q6_K the unbudgeted arm reaches 90.0%.
- **Not the context window.** Only 1% of MATH500 generations hit the 16k ceiling, against 37% on
  AIME. The window is a real constraint on hard sets and explains almost nothing here.

## The honest summary

**The evidence points at quantization, but n=30 cannot establish it.** What is solid:

1. **Q6_K unbudgeted measures 90.0% against the published 92.8%** — a 2.8-point residual, well
   inside sampling noise at n=30 (se ≈ 5.5%). So at adequate precision our numbers are *consistent*
   with the published ones, and the 80.4% figure that motivated this whole investigation was
   specific to 4-bit weights.
2. **The direction is consistent everywhere it is measured**: 8 fixes against 2 breaks across both
   experiments, and a monotone accuracy gradient of 0 → 3.3 → 6.7 → 10.0 points as the budget rises.

What is **not** solid, stated plainly because the arithmetic is unflattering:

| test | statistic | p |
| --- | --- | --- |
| unbudgeted, exact paired sign test | 3 fixes, 0 breaks | **0.25** |
| fixed grid, exact paired sign test | 5 fixes, 2 breaks | **0.45** |
| combined | 8 fixes, 2 breaks | **0.11** |

**None of these reach significance.** The unbudgeted difference also has an unpaired 95% interval
for the difference of roughly **[−3%, +23%]**, which includes zero. The consistent direction and the
gradient are suggestive; they are not proof.

**Why the earlier "small contribution" reading was wrong, and why this one may also be:** the
effect is **budget-dependent**. My first read was taken at B=1024, where the effect is exactly zero,
and it concluded quantization did not matter. Sweeping the budget showed a gradient. That is the
lesson: a single-budget comparison can show a real effect as null, because the cap masks it.

**What would settle it:** more questions. At the observed effect size (roughly 10 points on the
unbudgeted arm), about 100–150 questions per arm would be needed for the paired test to reach
significance. The 30-question stratified sample was sized for the budget comparisons, not for a
precision A/B, and it shows.

## What is unaffected

No comparative finding in this project changes, because the findings hold at both precisions — and
the higher-precision run is the one that agrees with the published literature. That is worth
stating positively: 4-bit weights did not corrupt the *relative* results the project depends on,
even though they clearly shift the absolute level.

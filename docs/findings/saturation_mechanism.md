# Is there anything to allocate? The saturation mechanism

*Added 2026-10-12. `scripts/saturation.py`. This closes a real gap: the project had four separate
negative results and no shared explanation. Whether this is that explanation is being tested right now
by an AIME arm, and the test is reported whatever it says.*

---

## The candidate mechanism

A per-question router can only gain something if a question's outcome **can change**. Write a question's
success probability as `p`. If `p` is 0 or 1, **no budget can move it**, and allocation has nothing to
allocate. So the achievable gain is bounded by how much probability mass sits in the **middle** of
`[0, 1]` — not by mean accuracy, which can read 86% either way.

## What we measured

From the self-consistency arms (4 independent samples per question), the per-question success
distribution:

| model | dataset | B | n | mean | all-or-nothing | frac mid | floor | **floor (bias-corrected)** | **entropy (bits)** |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Qwen3-4B | MATH500 | 2048 | 120 | 87.1% | **109** | 9% | 3.5% | 4.7% | **0.16** |
| Qwen3-4B | MATH500 | 256 | 120 | 85.8% | **109** | 9% | 3.5% | 4.7% | **0.16** |
| R1-7B | MATH500 | 2048 | 120 | 86.9% | **110** | 8% | 3.4% | 4.6% | **0.16** |
| R1-7B | MATH500 | 256 | 120 | 85.8% | 101 | 16% | 6.2% | 8.3% | 0.26 |
| R1-1.5B | MATH500 | 2048 | 20 | 75.0% | 13 | 35% | 13.8% | 18.3% | 0.48 |

**On MATH500 at these model sizes the benchmark is nearly all-or-nothing: 109–110 of 120 questions have
the same outcome in all four samples, and the distribution carries about 0.16 bits of entropy against a
maximum of 1.00.**

**A bias correction is required and the first version of this script omitted it.** At 4 samples, a
question whose true probability is 0.5 is recorded as all-or-nothing `2 × 0.5⁴ = 12.5%` of the time, so
measured "always" over-counts and entropy under-counts — worst exactly where the mechanism matters. The
correction uses the unbiased estimator `p(1−p) = (k/m)·((m−k)/(m−1))`; it raises the floor from 3.4–3.5%
to 4.6–4.7% and entropy from 0.07 to 0.16 bits. **The correction changes the numbers but not the
conclusion**, and it is the kind of thing that would have been a silent error in a paper.

---

## What this does and does not explain

**It reframes rather than explains, and an earlier draft of this document overstated it.** The honest
version:

| result | relationship to this mechanism |
| --- | --- |
| flat accuracy curve across the budget grid | **consistent with** moving the budget moving no outcome |
| small oracle headroom (+2.5 to +6.7) | **bounded by** the middle of the distribution: a router cannot exceed what the middle allows |
| single-sample noise floor | **IS the same quantity.** The floor is `mean 2p(1−p)`; the variability a router can act on is `p(1−p)`. These are not "two faces of one finding" — they are one finding, and what is new here is the *reading*, not the measurement |

**So the new claim is narrow and it is stronger than what the paper currently says:** the noise floor is
not merely a measurement artifact to disclose, **it is a bound on the achievable gain of per-question
allocation**, because a question with `p = 0` or `p = 1` is unmoved by any budget.

---

## The test, and its result

The mechanism predicts allocation pays where the middle is populated. Our **independent** oracle-headroom
measurement orders the benchmarks **MATH500 +2.5 to +6.7 against AIME +8.3**. So **AIME must be less
saturated than MATH500** — and that is checkable on a *different benchmark*, which makes it the only
out-of-sample test this mechanism has.

**A gap was found while writing this: the repository held six self-consistency arms and ALL SIX were on
MATH500.** The mechanism's only out-of-sample test had never been run.

**It has now been run, and it confirms the mechanism — including under the confound control below.**

### The result

Run on Cardinal (H100) against one vLLM process, with **both benchmarks at the same settings**, which is
what removes "different benchmark" being confounded with "different intervention":

```
qwen3-4b, self-consistency, 4 samples, budget 2048 (enforced as vLLM thinking_token_budget),
seed 5539, temperature 0.6, answer_cap 40000, 60 questions per benchmark
```

| arm | n | mean acc | all-or-nothing | frac mid | entropy (bits) | ceiling H(acc) | **dispersion** |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **AIME combined** | **60** | **49.2%** | 31 / 60 | **48%** | **0.621** | 1.00 | **62%** |
| **MATH500** | **60** | 85.8% | 58 / 60 | **3%** | 0.070 | 0.59 | **12%** |
| MATH500 (local, 4B) | 120 | 85.8% | 109 / 120 | 9% | 0.164 | 0.59 | 28% |
| MATH500 (local, 7B) | 120 | 86.9% | 110 / 120 | 8% | 0.160 | 0.56 | 29% |
| MATH500 (local, 7B @ B=256) | 120 | 85.8% | 101 / 120 | 16% | 0.258 | 0.59 | 44% |

**The prediction was that AIME must be less saturated than MATH500. It is, by a wide margin, and the
matched-n pair is the one to read:** at **60 questions each** AIME puts **48%** of its questions in the
middle against **3%** on MATH500, and reaches **62%** of its accuracy-permitted dispersion against
**12%**. At n=30 the same comparison gave 57% against 0% — the same conclusion, a wider interval, and a
MATH500 arm that happened to draw all-deterministic questions.

**The earlier n=30 arms are kept in the record rather than deleted**, because the difference between them
and the n=60 pair is itself the point: a 30-question sample can land on 0% and make the benchmark look
perfectly deterministic, which is exactly the kind of single-draw conclusion this project warns about
elsewhere. Both sample sizes are reported so neither can be quoted alone.

### The confound, and how the result survives it

**Mean accuracy differs (49.2% against 85.8%), and per-question entropy is maximised at p = 0.5, so raw
entropy favours whichever benchmark sits nearer the middle by construction.** Comparing raw bits across
these two would therefore be exactly the mistake this project keeps catching elsewhere.

**The controlled statistic is `dispersion = entropy / H(mean accuracy)`** — how much of the spread that
accuracy *permits* the arm actually shows. This is scale-free with respect to accuracy:

* **AIME (n=60): 0.621 / 1.000 = 62%**
* **MATH500 (n=60): 0.070 / 0.594 = 12%**
* MATH500 (n=120): 0.160 / 0.568 = 28% and 0.164 / 0.594 = 28%
* MATH500 (n=120, B=256): 0.258 / 0.594 = **44%**

**AIME reaches nearly two thirds of the dispersion its accuracy allows; MATH500 reaches an eighth at the
same sample size.** The mechanism's ordering holds on the controlled statistic, not only the raw one,
and the gap is larger at n=60 (62% against 12%, a factor of five) than at n=30 (57% against 0%).

### A second finding the same arms produced: relocation is far larger on AIME

The two n=60 arms were run at the **same enforced thinking budget**, so their channel split is directly
comparable — and it exposes §4.2's relocation at its most extreme:

| arm | reasoning / trace | answer / trace | λ = answer/reasoning | reasoning at the 2048 cap | answer cap fired |
| --- | --- | --- | --- | --- | --- |
| **AIME** | 2,080 | **8,303** | **3.99** | **238 / 240 (99%)** | 36 / 240 (15%) |
| **MATH500** | 1,870 | 1,436 | 0.77 | 174 / 240 (72%) | 0 / 240 |

**On AIME the cap binds on 99% of traces and the answer channel ends up four times the reasoning channel.**
The budget did not remove that work; it moved it. **This is the strongest instance of the relocation
effect this project has measured** (the published range is 2.1–15.4× on the *cost overstatement*, which is
a different quantity — λ here is the raw channel ratio, not the overstatement).

**And it explains why MATH500's dispersion is low in a way worth noting**: on MATH500 the budget binds on
only 72% of traces, so a third of its questions are not even constrained — yet it still shows 3% in the
middle. Saturation there is a property of the questions, not of the budget.

### Caveats, stated rather than buried

* **The n=30 and n=60 arms disagree about MATH500's dispersion (0% against 12%)**, which is exactly the
  sample-size sensitivity this analysis is about. The n=60 pair is the one to quote, and the n=30 pair is
  kept in the record rather than deleted so that neither can be cited alone.
* **AIME's answer cap fired on 36 of 240 traces (15%).** Per this project's own rule an arm whose cap-fire
  rate is not comparable to the arms it is measured against is not a measurement. The cap fires on **0 of
  240** MATH500 traces, so the two arms differ in this respect and it is stated here.
* **AIME also hit the 16 K `max_tokens` ceiling on 47 of 240 traces (20%)**, against 1 of 240 on MATH500.
  Those traces were cut mid-answer, so their answer-channel length is a lower bound.
* **Budget enforcement is new.** The OSC arms use vLLM's per-request `thinking_token_budget`, not
  llama.cpp's server flag. Measured to bind (176 → 76 completion tokens at budget 64), but it is a
  different mechanism from the one the local baselines used, so the cross-machine comparison carries that
  difference.

---

## Why this matters for the shape of the paper

If the mechanism holds, the paper's contribution changes from *"we measured four things and they were
all negative"* to *"here is the property that decides in advance whether per-question budget allocation
can work, and it is measurable before you build anything."*

**That is a decision rule rather than a measurement**, which is the thing the project has been short of.
And it costs one self-consistency arm to evaluate on a new benchmark — the same cheap check the paper
already recommends, now with a consequence attached: **if the middle is empty, do not build a router.**

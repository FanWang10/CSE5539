# Model and Dataset Recommendation

*Written after the negative result was confirmed. Answers one question: is the failure to find a
usable difficulty signal a property of the models, the datasets, or the idea?*

> **What is measured and what is not.** Every accuracy figure in §1 and §2 is measured on this
> machine and is in `results/`. The AMC23 and AIME accuracies in §3 are **estimates marked as
> such** — those runs have not executed. The recommendations in §3–§5 are proposals, not results.
> Nothing in this document has been validated beyond §1 and §2.

---

## 1. The diagnosis: it is the item set, not the model size

A difficulty estimator needs **outcome variance to explain**. Measured on MATH500:

| model | overall | L1–L3 | L4–L5 |
| --- | --- | --- | --- |
| R1-Distill-Qwen-1.5B | 82% | 92% (n=24, **2 failures**) | 69% (n=16, 5 failures) |
| R1-Distill-Qwen-7B | 80% | 94% (n=54, **3 failures**) | 58% (n=36, 15 failures) |

**Both models sit at 80–82% overall.** Levels 1–3 are effectively saturated: 5 failures out of 78
observations. A level where everything is correct contributes almost no contrast no matter how many
questions you add to it.

This is why the permutation test returned p = 0.16–0.92 for every feature on every run. It is not
that the estimators were badly designed; there was almost nothing in the data to predict.

**There is a second, harder problem: absolute counts.** Even restricting to L4–L5, the 30-question
sample yields only **12 independent questions** (15 failures across 3 budgets = 5 distinct
questions). A threshold or weight fitted on 5 positives is fitting noise, and that is exactly what
`calibrate.py` was caught doing — which is why it now refuses to endorse a direction the
permutation test has not established.

---

## 2. Model size: neither direction helps

The intuition "use a bigger model" and "use a smaller model" are **both wrong**, and the data shows
why. What matters is where the model's accuracy lands *on the item set*:

- A **larger** model pushes items toward "solved", shrinking the failure set further. The measured
  7B already saturates L1–L3 at 94%.
- A **smaller** model pushes items toward "unsolvable" uniformly rather than selectively. The
  measured 1.5B has a *worse* informative band (69% at L4–L5) than the 7B (58%), and it fails in the
  same places for the same reasons — which is what a capability limit looks like.

Both directions therefore **reduce** contrast on a fixed benchmark. The target is not "bigger" or
"smaller"; it is **the sub-range where the model's accuracy sits near 50%**.

### What to actually use

| choice | verdict |
| --- | --- |
| Keep **7B** as primary | **Yes.** It has the best informative band measured (L4–L5 at 58%), and it is 67 tok/s at 10 GB. |
| Try **27B+** | **No, and not on these datasets.** It would need a *harder* item set to produce any contrast at all, and the hardware cannot serve it: QwQ-32B at 24/64 GPU layers measured 12.2 GB VRAM and left **1.1 GB of system RAM**, which forced an abort. |
| Try **1.5B** | Only as a cheap negative control. Its band is worse, not better. |
| **Qwen3-4B** | Worth one run. Different family, so it tests whether failure location is model-specific or benchmark-wide. Already downloaded and fit-measured. |

**Conclusion: do not change model size. Change the items.** Buying a bigger model to fix this would
make the signal *weaker*, not stronger.

---

## 3. Which datasets

The requirement is a set where the model's accuracy sits roughly in the **40–70%** band, with
**enough absolute failures** to fit something.

### Priority 1 — the hard tail, already ingested and unrun

| dataset | n | expected 7B accuracy | why |
| --- | --- | --- | --- |
| **AMC23** | 40 | ~30–55% (untested) | Sits between MATH L5 and AIME. The informative band, with enough failures to count. |
| **AIME 2024** | 30 | ~10–25% (untested) | The hard extreme. Likely *too* hard for a 7B, which would saturate it the other way. Useful as the upper bound, not as the calibration set. |
| **AIME validation (2022–24)** | 90 | ~10–25% | Three times the sample of AIME 2024 alone, still very hard. |

These are the experiments already queued as phase 3. They are the right first move because the
data is in hand and the run costs a few hours.

### Priority 2 — make the set difficulty-diverse *by construction*

This is the structural fix. Do not sample uniformly from a benchmark; **stratify by the model's own
pass rate**:

1. Run each candidate question K times at a generous budget.
2. Keep questions whose pass rate is strictly between 0 and 1 — solved sometimes, not always.
3. Calibrate and evaluate only on those.

That targets the mid-range directly instead of hoping a benchmark happens to land there. It also
makes the sample size a *chosen* quantity rather than whatever the dataset offers.

### Priority 3 — expand the pool so the counts work out

Working from the measured failure rates:

| set | failure rate | questions needed for ~30 failures |
| --- | --- | --- |
| MATH500 (all levels) | 20% | ~150 |
| MATH500 L4–L5 only | 42% | ~70 |
| AMC23 | ~50% (expected) | ~60 — **more than exists (40)** |
| AIME 2024 | ~80% (expected) | ~38 — **more than exists (30)** |

**No single available benchmark supplies enough informative items on its own.** That is the real
constraint, and it is why the recommendation is to **pool** across MATH500 L4–L5 + AMC23 + AIME
2022–2024 (262 candidate items) and then pass-rate-filter down to a set of ~100–150. That is a
defensible calibration set; 12 questions is not.

### Priority 4 — datasets not yet ingested

| dataset | n | why it is worth considering |
| --- | --- | --- |
| AIME 2025 | 30 | Postdates most releases, so it is also the cleanest contamination test. Not currently ingested. |
| OlympiadBench | ~8k | Broad olympiad-level pool; large enough to pass-rate-filter down to the mid-range. |
| Omni-MATH | ~4.4k | Explicit difficulty labels and a wide range, which is exactly what stratification needs. |
| MATH (train split) | 7.5k | The only *large* source of MATH-style items. Available and not yet used. |

The last one matters most: **MATH's training split is 7,500 items at the same difficulty scale as
MATH500.** Pass-rate filtering it would produce a real calibration set of any required size. The
project currently uses only a 500-item GSM8K subset for calibration, which cannot support a
difficulty estimator.

---

## 4. A stronger signal that needs no outcome labels

Correctness is a **binary outcome on a benchmark the model mostly gets right**, which is why it is
a poor calibration target. There is a better one already in the recorded data.

**Thinking-length variance across repeated samples of the same question.** A question whose
reasoning trajectory is unstable across samples is one that sits at the model's capability
boundary — exactly where allocation could matter. This is:

- **continuous**, so it does not need a large count of failures to be measurable;
- **available without labels**, so it can be computed on the calibration split before any outcomes
  are known;
- **already recorded**: the self-consistency runs store four independent traces per question, and
  the client records reasoning tokens and step entropies for each.

Testable right now from existing data: compute per-question coefficient of variation in reasoning
length, then check whether it predicts (a) correctness, (b) whether a larger budget changes the
outcome. If it does either, the estimator has a target that does not depend on the benchmark being
hard.

The same applies to the **step-entropy trajectory** already captured per reasoning token. The
earlier observation was that entropy falls within a trace (0.44 → 0.61 → 0.38 → 0.27); whether the
*shape* of that fall differs between solvable and unsolvable items has not been tested.

---

## 5. Recommended sequence

1. **Let phase 3 run** (AMC23, AIME 2024). It answers whether the signal exists at all on a hard
   set, for a few hours of compute and no new code.
2. **Pass-rate filter.** Run MATH500 L4–L5 + AMC23 + AIME K=4 times and keep items with mixed
   outcomes. This produces a calibration set sized to the requirement instead of to the benchmark.
3. **Test the variance signal** on ALREADY RECORDED data before generating anything new. It costs
   nothing and may remove the dependency on hard items entirely.
4. **Add MATH's training split** as a large filtering pool if 2 needs more items than exist.
5. **Keep the 7B.** Do not buy a bigger model to fix a dataset problem.

---

## 6. What this does not fix

Pass-rate filtering and a variance signal would make the *estimator* fittable. They would not by
themselves make allocation *valuable*, because the per-question measurement showed the budget barely
changes any individual outcome (2 of 30 questions flipped across a 4× budget range).

The honest framing remains: allocation can only pay when a cheap budget fails where an expensive one
succeeds. **That condition has not been demonstrated on any set tested so far.** The right next
experiment is therefore not "fit a better estimator" but "find items where the budget actually
changes the outcome" — and pass-rate filtering at multiple budgets is exactly how to find them.

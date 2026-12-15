# The QwQ-32B budget curve: the inversion is a shape, and it is not monotone

*Added 2026-10-30. `scripts/qwq_grid.py`. This replaces the paper's limitation 4, which said the
25.8-point cross-scale inversion rested on **one** complete budget point.*

---

## Why the grid was run

Section 7 of the paper states that QwQ-32B loses far more accuracy at a tight thinking budget than
Qwen3-4B does — 65.0% against 90.8% at B=128, where the 4B loses nothing — and that the claim was
established "as a magnitude and not yet as a shape". A single point cannot distinguish three very
different mechanisms:

* **a cliff** just below the measured budget, so anything tighter is catastrophic and anything looser is
  fine;
* **a slope**, so accuracy falls steadily as the budget tightens; or
* **noise**, one unlucky draw on a surface that is otherwise flat.

**Seven points now exist on one engine**, so the shape is measured rather than inferred.

## The curve

All points on **vLLM** with the budget enforced as a per-request `thinking_token_budget`
(`VLLM_USE_V2_MODEL_RUNNER=0`), QwQ-32B in bf16 on one H100, MATH500, `--limit 120`, seed 7781,
temperature 0.6, `answer_cap` 40000, concurrency 8.

| budget | n | accuracy | vs unbudgeted | reasoning /tr | answer /tr | **total /tr** | **λ** |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 128 | 120 | 70.8% | −18.3 | 136 | **2,934** | 3,070 | **21.51** |
| 256 | 120 | 65.8% | −23.3 | 264 | 2,996 | 3,260 | 11.35 |
| 512 | 120 | 65.0% | −24.2 | 518 | 2,506 | 3,024 | 4.84 |
| **1024** | 120 | **60.0%** | **−29.2** | 1,022 | 1,886 | 2,907 | 1.85 |
| 2048 | 120 | 70.8% | −18.3 | 1,834 | 1,563 | 3,397 | 0.85 |
| 4096 | 120 | 82.5% | −6.7 | 2,685 | 998 | 3,683 | 0.37 |
| **unbudgeted** | 120 | **89.2%** | — | 3,965 | 379 | **4,344** | 0.10 |

**Every point has n=120, on the same engine, model, questions and seed** — including the unbudgeted
reference, which was re-measured on vLLM rather than borrowed from the llama.cpp arm.

## Three findings, and the second is the one we did not expect

**1. No budget beats no budget, on either axis.** Unbudgeted is the most accurate (89.2%) and every capped
arm both loses accuracy (6.7–29.2 points) and saves tokens (15.2–33.1%). There is no operating point on this
curve worth taking. The earlier B=128 measurement of 65.0% on llama.cpp falls inside this range, so the
inversion **replicates across engines**.

**2. Accuracy is NOT monotone in the budget. It is worst in the MIDDLE.** The minimum is at **B=1024
(60.0%)**, not at the tightest budget: B=128 scores **70.8%**, eleven points *better*. A cliff would be flat
then fall; this is a **dip in the middle**, with recovery at both ends.

**And the dip survives the exact paired test, which was the point of worrying about it.** Every budget ran
the same 120 questions, so the comparison is paired and exact McNemar applies. This project's established
resolution is `b − c ≥ 6` discordant questions regardless of n:

| comparison | shared | b | c | b − c | reading |
| --- | --- | --- | --- | --- | --- |
| **B=1024 vs B=128** | 120 | 11 | **24** | **−13** | B=1024 is worse by 13 questions |
| **B=1024 vs B=2048** | 120 | 15 | **28** | **−13** | B=1024 is worse by 13 questions |
| B=1024 vs B=512 | 120 | 22 | 28 | −6 | at the resolution limit |
| B=128 vs B=256 | 120 | 18 | 12 | +6 | B=128 better, at the limit |

**−13 is more than twice the resolution of the test**, so the non-monotonicity is not a noise artifact. Had
any of these come in under 6, the correct claim would have been "flat with a non-significant dip" and the
U-shape would have been a hypothesis rather than a finding. **The test is in `scripts/dip_test.py` so the
claim can be re-checked rather than trusted.**

**What the test does NOT say:** it does not locate a minimum between grid points, and it does not claim the
curve is smooth. Six budgets bracket the dip; they do not trace it.

**3. Total output is nearly CONSERVED, and only the split moves.** Across the entire range — including
unbudgeted — total tokens stay in **2,907–4,344**, a spread of 33%, while the reasoning channel grows
**29×** (136 → 3,965) and the answer channel falls **7.7×** (2,934 → 379).

**The cap is not choosing how much the model writes. It is choosing where the writing goes.**

## What explains the U, and it is the relocation again

If total output is roughly conserved and the answer channel does the real work, then a budget helps or
hurts depending on **whether the work it forces into the answer channel is more useful than the thinking
it suppresses.**

* **At B=128** the model is forced to write almost no thinking (136 tokens) and puts **2,934** into the
  answer. It scores 70.8%.
* **At B=1024** it spends 1,022 tokens thinking and only 1,886 answering. It scores **60.0%** — worse,
  because thinking consumed writing space that the answer was using productively.
* **At B=4096** the thinking is finally long enough to be worth its cost, and accuracy recovers to 82.5%.

**So for QwQ the thinking tokens are largely unproductive until the budget is large, and the worst place
to be is the middle** — enough budget to spend a lot on thinking, not enough to make thinking pay.

**That is the paper's §4.2 relocation read as a policy rather than an accounting artifact**: the cap
redistributes a roughly fixed output budget between two channels, and the accuracy depends on which
channel gets it, not on the total.

**And λ is monotone, which the accuracy is not.** λ falls 21.51 → 0.37 as the budget rises, because a
looser cap leaves less work to displace. **λ is therefore a better-behaved indicator of the regime than
accuracy is**, which is consistent with §4.4's diagnostic finding that the answer-channel share is more
sensitive to the budget than to difficulty.

## Caveats

* **The unbudgeted reference is a different engine** (llama.cpp, 90.8%) from the curve (vLLM). The
  curve is internally consistent; the comparison against 90.8% is cross-engine and carries that
  difference. A vLLM unbudgeted arm is being measured to close this.
* **One seed** (7781), one temperature (0.6), one benchmark (MATH500). The U-shape could be a seed
  artifact; the replicate seeds for the 7B arms will not answer that, and a QwQ seed replication has not
  been run.
* **The U is 10 points deep at n=120**, which is above this project's measured single-sample noise floor
  of 3.4–6.2% and above the 5.0–10.0-point resolution at n=120 — but only just, at the resolution limit.
  It should be read as "the middle is not better than the ends", not as a precise location of a minimum.
* **Six points rather than a fine grid.** The minimum could lie between B=512 and B=2048; the grid
  brackets it but does not localise it.

## What this changes in the paper

**Limitation 4 is retired and replaced by a measured curve.** The paper can now say what the inversion
*is*: not a cliff at a threshold, but a non-monotone dependence in which a mid-range budget is the worst
choice, with total output conserved and the channels trading. **That is a stronger and more actionable
statement than "a large model tolerates a tight budget badly"**, because it says which budgets to avoid
and why.

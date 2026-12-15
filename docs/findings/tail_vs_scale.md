# Does "P90 down 45%" mean the tail was cut?

*2026-10-07. A check on the [Coder390 model card](https://huggingface.co/nerkyor/Qwen3.8-27B-Coder390-EfficientThink-Opus5.5-GPT6Astra-Grok4.7-DSV4Pro-K3-SFT-RLOO-MTP-DFlash2)
(a mirror is on [ModelScope](https://modelscope.cn/models/Merkyor/Qwen3.8-27B-Coder390-EfficientThink-Opus5.5-GPT6Astra-Grok4.7-DSV4Pro-K3-SFT-RLOO-MTP-DFlash2)).
All numbers below are transcribed from that card; the analysis is `scripts/tail_vs_scale.py`.*

---

## The claim, and why it needs a shape statistic

The card reports reasoning-length percentiles per benchmark, and **P90 falls 50,577 → 26,431 on GPQA
(−47.7%)**. The natural reading of a P90 reduction is *the tail was cut* — which is what the card's
own framing claims: it says it is built to fix a model that *"keeps re-running the same derivation with
Wait / Actually until the context is full, and the final answer is empty."*

**But a P90 reduction is ambiguous between two different achievements:**

* **a real tail cut** — P50 barely moves, P90 falls hard, so the *redundant loops specifically* went;
* **a uniform scale-down** — P50 and P90 fall by the **same fraction**, so the model was made terser
  everywhere and nothing specific to the unproductive tail was removed.

**The discriminator is the scale-free shape statistic `P90/P50`.** If it is unchanged, the reduction
is uniform.

---

## GPQA: uniform, not a tail cut

| arm | P50 | P70 | P90 | **P90/P50** | P50 drop | P90 drop | gap |
| --- | --- | --- | --- | --- | --- | --- | --- |
| original Qwen3.8-27B (FP8) | 5,299 | 12,607 | 50,577 | **9.54** | — | — | — |
| BF16 (post-trained) | 3,196 | 8,200 | 28,417 | **8.89** | 39.7% | 43.8% | +4.1 |
| dynamic FP8 | 2,815 | 8,371 | 27,744 | **9.86** | 46.9% | 45.1% | −1.7 |
| static FP8 | 2,966 | 7,832 | 26,431 | **8.91** | **44.0%** | **47.7%** | **+3.7** |

**P50 falls 44% and P90 falls 48% — a gap of under four points — and the shape statistic moves at most
6.8% relative, in *both* directions across the three precisions.** That is a **uniform scale-down**: the
model got terser everywhere.

**Note also that dynamic FP8 has a *larger* P90/P50 than the original** (9.86 vs 9.54), so the
"tail-cutting" reading is not merely weak, it is unsupported at that precision.

## LCB: this one *is* a tail cut

| arm | P50 | P70 | P90 | **P90/P50** | P50 drop | P90 drop | gap |
| --- | --- | --- | --- | --- | --- | --- | --- |
| original | 8,388 | 24,241 | 94,208 | **11.23** | — | — | — |
| BF16 | 5,073 | 16,033 | 38,911 | **7.67** | 39.5% | **58.7%** | **+19.2** |
| dynamic FP8 | 4,791 | 15,866 | 41,168 | **8.59** | 42.9% | 56.3% | +13.4 |
| static FP8 | 4,511 | 16,027 | 43,992 | 9.75 | 46.2% | 53.3% | +7.1 |

**Here P90 falls 59% against P50's 40%, an 19-point gap, and the shape statistic drops 32%.** **That
is the tail being cut**, and it is consistent with the card's own strongest result: the original had
**13 LCB 94K-truncations and all 13 produced no code at all**, while the post-trained tiers have 0–4.

**So the same intervention cuts the tail on one benchmark and uniformly shrinks the distribution on
the other, and a single "P90 down 45%" conceals which.**

**The honest form of the claim is a truncation count, not a percentile.** `13 truncations, 13 empty
answers → 0–4` is unambiguous; a percentile ratio is not.

---

## The same statistic on a budget, where the failure is the opposite one

Our arms cap the *thinking channel*, so the shape statistic moves violently — and in the direction that
explains why a budget relocates rather than removes work:

| model | unbudgeted P90/P50 | under the tightest cap | shape change |
| --- | --- | --- | --- |
| Qwen3-4B | **3.27** | **1.00** (P90 = P50 = the cap) | **−69%** |
| R1-Distill-7B | **4.72** | **1.00** | **−79%** |
| Qwen3.8-27B @ B=128 | **16.49** | **1.00** | **−94%** |

**A hard cap does not cut the tail — it flattens the whole distribution onto the cap, so P50 and P90
become the same number.** Every trace gets the same reasoning length regardless of whether it needed
more or less, which is exactly the mechanism behind §4.4 of the paper: *a binding cap makes every
question cost the same amount of thinking, so productive and unproductive reasoning become
indistinguishable.*

**So the two interventions bracket the problem, and neither is "a smaller budget":**

| | GPQA | LCB | displacement |
| --- | --- | --- | --- |
| **trained reduction** (Coder390) | uniform scale-down | **tail cut** | none — the whole trace is shorter |
| **hard cap** (ours) | shape collapses (P90/P50 → 1.00) | — | **large**: the work moves to the answer channel, 2.1–15.4× cost overstatement |

**A trained reduction can remove the tail without displacing anything, because it changes what the
model generates. A cap cannot, because it changes only when generation stops** — and the work that was
in progress still has to go somewhere. That is precisely our relocation result, and it is why the
frontier trains this (Kimi K3's reward override, [arXiv:2607.24653](https://arxiv.org/abs/2607.24653))
rather than prompting or capping it.

---

## The reporting recommendation this adds to the paper

Our §4.1 recommends reporting a **noise floor** beside any per-question effect. **This adds a second,
independent disclosure that costs nothing when the percentiles are already reported:**

> **Report the shape, not only the level.** Any claim that an intervention shortened *unproductive*
> reasoning has to show `P90/P50` (or another scale-free shape statistic) moving, because P50 and P90
> can fall by the same fraction while nothing specific to the tail is removed. Where a truncation
> count is available, report it — it is unambiguous where a percentile is not.

**Both recommendations have the same structure**: a single summary number is consistent with two
mechanisms, and the cheap discriminator has to be reported or the claim is unfalsifiable. In §4.1 the
number is a mean accuracy and the discriminator is the floor; here the number is a percentile and the
discriminator is the shape.

**One caveat on our side, stated because the comparison invites it.** The two rows above are not
controlled: the Coder390 numbers are the vendor's, on GPQA and LCB with a 94K cap; ours are ours, on
MATH500 with a 40K answer cap. **The direction of the comparison is what we claim — a cap flattens the
distribution and a trained reduction shifts it — not a magnitude comparison between the two.** Their
percentiles, their protocol; our percentiles, ours.

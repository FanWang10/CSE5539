# Reasoning Length Carries a Signal That a Budget Destroys

*Added 2026-10-07. This began as a check on someone else's model card and it corrected our own
headline contribution. It is computable on data we already had.*

---

## Where this came from

The [Coder390 model card](https://huggingface.co/nerkyor/Qwen3.8-27B-Coder390-EfficientThink-Opus5.5-GPT6Astra-Grok4.7-DSV4Pro-K3-SFT-RLOO-MTP-DFlash2)
describes training against exactly the failure our project measures. Their problem statement:

> **"after the model already has a local answer, it keeps re-running the same derivation with
> Wait / Actually until the context is full, and the final answer is empty. In most of these cases
> the model can solve the problem; it just does not stop."**

**That is a length-control problem, and it is the mirror image of ours.** We measure what a budget
does to the length distribution; they train the distribution so that unproductive tails stop existing.
Their reward is worth reading because of what it does *not* do:

| case | reward |
| --- | --- |
| short and correct (<24K) | +1.05 |
| **long and correct** | **+1.0** |
| short and wrong | −0.2 |
| wrong, 24K–48K | −0.5 |
| wrong, ≥48K | −0.7 |
| reached the cap with an answer, but wrong | −0.9 |
| empty answer | −1.0 |

**Correctness is rewarded at any length** — long correct reasoning keeps a positive reward, so
necessary long reasoning is not suppressed — **while length only modulates the penalty on WRONG
answers.** The signal is *length conditional on being wrong*, not length.

**And they report it working**: 94K truncations fall **4 → 1 on GPQA** and **13 → 3 on LCB** with no
suite regressing, and **all 13 of the original LCB truncations ended with no code at all** — the
textbook unproductive tail.

## The idea we can test, and it corrected us

Their card also reports accuracy **by reasoning-length bucket**, and their GPQA buckets slope:
`80/85` below 2K, `66/68` at 2–12K, `12/18` at 24–48K, `3/7` at 48K+.

**If accuracy depends on reasoning length, then "accuracy is flat in the budget" can be two different
things**, and they have opposite implications:

* **(a) each question's accuracy really is insensitive** to how long the model thinks — our paper's
  current framing, and it supports the diagnostic claim that a budget is a channel knob;
* **(b) shorter traces get worse while longer traces get better, and the average cancels** — in which
  case our flat curve is an artefact of averaging and the model claim is weaker than we stated.

**We ran it on data we already had** (`scripts/length_buckets.py`, `scripts/length_buckets_all.py`,
`scripts/length_signal.py`). The answer is neither, and it is more interesting than either.

## The result: the budget erases the signal

**Correlation between reasoning length and correctness**, per model and regime:

| model | budgeted arms | unbudgeted | median reasoning, correct vs wrong (unbudgeted) | ratio |
| --- | --- | --- | --- | --- |
| R1-Distill-7B | **−0.00 to −0.00** | **−0.57** | 1,542 vs 7,955 | **5.2×** |
| Qwen3-4B | **−0.05 to −0.01** | **−0.60** | 2,449 vs 10,256 | **4.2×** |
| QwQ-32B | **+0.05 to +0.05** | **−0.36** | 2,283 vs 6,753 | **3.0×** |
| Qwen3.8-27B | −0.08 to −0.08 | −0.20 | **202 vs 165** | **0.8×** |

**Two findings, and the first is the one that corrects us.**

**1. In every arm where the cap BINDS the correlation is ~0 — but not for the reason we would have
claimed.**
The cap makes reasoning length a *constant*: median reasoning equals the budget for **both** correct
and wrong traces, in every bounded model. On the 4B at B=64 the median is 64 for right answers and 64
for wrong ones; at B=768 it is 768 and 768. **There is no length variation left for correctness to
correlate with, so the budget did not show that length is irrelevant — it removed length from the
model's behaviour entirely.**

**The word "binds" was added after the QwQ grid showed the original wording was too strong.** All the
arms in the table above happen to bind, so "every budgeted arm" looked safe. The QwQ vLLM grid spans
budgets high enough that traces start stopping on their own, and there the correlation comes back:

| budget | 128 | 256 | 512 | 1024 | 2048 | 4096 | unbudgeted |
| --- | --- | --- | --- | --- | --- | --- | --- |
| traces below cap | 0% | 0% | 0% | 3% | **33%** | **69%** | — |
| `r(length, correct)` | +0.017 | +0.036 | −0.124 | −0.133 | **−0.333** | **−0.406** | **−0.554** |

So a budget set above the model's natural trace length is not a binding cap, and the unbudgeted regime
is reachable **from above** by raising the budget. The mechanism is "a binding cap removes the signal",
not "a cap does" — and this also explains Qwen3.8-27B below without a separate account.

**2. In every unbudgeted arm the correlation is strongly negative.** Wrong answers take **3–5× longer**
than correct ones. Reasoning length is not noise; **it is one of the clearest single correlates of
correctness we have measured in this project**, and it is available for free at inference.

**So our insensitivity result is about the budgeted regime, and it must be stated that way.** The
paper currently says accuracy is insensitive to the budget and the reading was "a budget is a
channel-structure knob, not an accuracy knob." **That reading is still true, but the mechanism is not
what the sentence implies.** The mechanism is that **a binding cap pins the length distribution, and
pinning it destroys the signal that separates productive from unproductive reasoning.** Accuracy is
then flat because there is nothing left for the model to trade.

**Put the other way: a budget does not stop the model thinking productively or unproductively — it
makes every question take the same amount of thinking, so which one happened no longer shows up in
the length.**

## The exception, which we report rather than smooth

**Qwen3.8-27B inverts the unbudgeted relationship:** correct answers take a median of **202** tokens
against **165** for wrong ones (ratio **0.8×**), and its unbudgeted correlation is only **−0.20**
against −0.57 and −0.60 for the other models. Its budgeted arms also have the *strongest* negative
budgeted correlations in the table (−0.19 to −0.27 at B=128–1024) — because its budget is
**advisory**, so those arms still carry length variation.

**So the rule is not "long reasoning signals failure." It is regime-dependent and model-dependent**,
and the 27B is the counterexample that keeps us from over-generalising. That is consistent with
everything else we have measured about it: it is the model where a budget **both** raises accuracy
**and** lowers cost, and the model whose cap never binds.

## What this changes in the paper

| item | before | after |
| --- | --- | --- |
| contribution 3 | "accuracy is nearly insensitive to the budget, while channel structure is not" | same measurement, **with the mechanism corrected**: a binding cap pins length and erases the length–correctness signal |
| contribution 2 (relocation) | the cap moves work between channels | **and it flattens the length distribution**, which is a second, independent cost of capping |
| §4.1 noise floor | floor is length-dependent (0.6% short half / 6.2% long half) | **now explained**: variance concentrates where the model is uncertain, and uncertainty is where reasoning runs long |
| limitations | — | **the length–correctness correlation is unbudgeted-only for three of four models**, so it does not license a length-based router |

**That last row matters for honesty.** The obvious next step would be to use reasoning length as a
cheap difficulty signal — it is free, and r = −0.6 is a strong correlate. **We did not, because the
correlation is measured in the regime with no budget, and using it requires running unbudgeted, which
is the cost we were trying to avoid.** The signal is real and it is not actionable within a budget,
because the budget is what removes it.

## What we take from the other artifact

**The arXiv paper ([2609.39137](https://arxiv.org/abs/2609.39137)) is not about budgets.** It is
`ID Balancing`, load control for sparse MoE routing, which unifies DeepSeek's auxiliary-loss-free
method and Kimi K3's Quantile Balancing as **incomplete PID controllers** and proposes an
integral-derivative controller. There is one genuine connection and it is worth one related-work
sentence, not more:

**Our budget controller was a proportional controller and we tested it as such.** We measured the
answer-channel share ρ as an error signal and asked whether raising the budget while ρ is high
converges — a P controller on an error that **never approaches zero** (ρ falls 98.4% → 77.4% against
an uncapped target of 11.7%). **A permanent large error is exactly the case where a P term saturates
and an I term accumulates**, so the PID framing predicts the failure we measured rather than being
contradicted by it. **It does not rescue the controller**: an integral term on a permanently large
error drives the budget to the ceiling, which is the uncapped arm. **But it names our negative result
correctly — the error signal is not stabilisable to zero — which is a better sentence than "it does
not work".**

**The model card's other reusable pieces, for reference:**

* **`usage.reasoning_tokens` and P50/P70/P90 buckets**, plus explicit **truncation counts and empty
  answers** — the reporting format our own hazard table already recommends, from an independent
  source that adopted it.
* **Accuracy by reasoning-length bucket** — the analysis that corrected us here.
* **Their quantization ablation reports reasoning length across precisions** and finds it changes
  while accuracy is identical (GPQA and LCB identical across BF16, dynamic FP8 and static FP8, with
  P50 moving 3,196 → 2,815 → 2,966). **That is a second independent instance of our own Q4/Q6
  finding**: accuracy identical at matched budget while the channel structure differs. Worth citing.

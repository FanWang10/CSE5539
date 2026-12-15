# Budget-Constrained Reasoning: Mid-Project Check-In (Draft)

Ziqi Wang, Fan Wang · The Ohio State University · CSE 5539 · November 5, 2026

## 1. Introduction and what changed since the proposal

**A saving measured in reasoning tokens is not a cost saving.** Reasoning models let a deployment trade thinking tokens for accuracy by imposing a thinking budget `b`. Our proposal assumed that choosing `b` per question, from an estimate of difficulty, would cut cost at no accuracy loss, and it committed to a difficulty-aware allocator with step-level early stopping, compared against greedy decoding, a fixed budget and fixed-step self-consistency.

We built the baselines and tested the premise before building the allocator. It did not hold in the form proposed, and the reason became the project's main result: a tighter cap does not remove work, it moves it from the reasoning channel into the answer channel.

| Proposal commitment | Status at mid-point |
| --- | --- |
| Three baselines (greedy, fixed budget, SC@N) | Run, matched on seed, temperature and answer cap (Table 1) |
| Four models | Five configurations: R1-Distill-Qwen 1.5B and 7B, Qwen3-4B, Qwen3.8-27B, QwQ-32B |
| Five datasets | MATH500 and AIME run; GSM8K-Platinum, AMC23, StrategyQA not yet |
| Difficulty estimator and early stopping | Not built. We measured what a perfect allocator could gain first: +2.5 to +6.7 points on MATH500, about the size of the noise |
| Savings reported in tokens | Reframed: reasoning-token savings overstate real savings by 2.1x to 15.4x |

The proposal had already named the hazard: a model may commit early enough that it "pads the answer channel, in which case total cost rises rather than falls." The mid-point work turns that worry into a correction formula, a falsification test and a per-question measurement.

**Contributions so far, in the order we would lead with them:**

1. **A single-sample noise floor.** Most budget tables use one sample per cell, and that cannot resolve the per-question effects the allocation literature claims.
2. **The relocation correction.** `total = reasoning x (1 + lambda)`, with lambda measured per arm.
3. **A diagnostic, not a controller.** Cheap checks at inference time for whether a cap bound at all.
4. **A negative result.** Prompt-only budget prediction emits no usable number.

## 2. Response to proposal feedback

The feedback asked two linked questions: how do you control the length of a model trained for adaptive reasoning, and if the model stops early while the budget is higher, do you force it to keep generating? Answering them changed two of our October conclusions.

**Do we force generation? No, and the cost of not forcing is now measured.** The cap is a ceiling and the model may always stop below it. We call the share of traces that stop without touching the cap the *escape fraction*. On QwQ-32B it is 0 / 0 / 0 / 3 / 33 / 69% at budgets 128 to 4096. At a loose budget the cap is inert for most traces, which is the reviewer's scenario in its extreme form. At a tight budget it binds and the work relocates.

**How do we control the length of an adaptive model? We do not try to; we diagnose whether the cap bound.** The answer-channel share is free on the same generation and tells us which regime we are in.

**Where our October evidence overstated things, in both directions:**

- **Qwen3-4B.** Accuracy is flat across a 12x budget range (85.0 to 89.2%), but so is the saving. At B=64 the corrected token saving is 6.4%, with a 95% bootstrap interval of [-1.4%, 13.5%] that contains zero.
- **QwQ-32B.** The 25.8-point loss at B=128 came from one llama.cpp arm. A nine-point vLLM grid gives 18.3 points, and the curve is non-monotone with its minimum in the middle (B=1024). "Catastrophic when tight" was the wrong shape.
- **Our headline.** The 32.3% total-token saving on R1-Distill-7B holds as a point estimate but carries a +/-6-point interval, and 21% of individual questions at that budget became more expensive.

Two of the proposal's own open items are also closed. The server does return per-token log-probabilities for reasoning tokens (399 entries on a pure-thinking trace). The 4096 grid ceiling was too low: on AIME, 47 of 240 traces hit the 16k `max_tokens` limit, so every arm now records `answer_cap` and `length_finish`. The scope reduction from five benchmarks to two is a deliberate trade: one arm at n=120 with several seeds supports a conclusion better than one arm on five benchmarks.

## 3. Related work

Several papers anticipate parts of this project, so we state for each what is theirs and what we add.

**Flat accuracy against budget is published; we replicate it.** [Nie et al., The Coupling Tax (arXiv:2605.07686)](https://arxiv.org/abs/2605.07686) show that when reasoning and answer share one output budget, non-thinking mode matches or beats thinking mode at every budget up to 2048 tokens on GSM8K and MATH-500. [Ma et al., NoThinking (arXiv:2504.09858)](https://arxiv.org/abs/2504.09858) report the same on DeepSeek-R1-Distill-Qwen, our model family. [Oladri et al. (arXiv:2607.21433)](https://arxiv.org/abs/2607.21433) find accuracy essentially flat across budgets on R1-Distill-7B. Our flat MATH500 curve is a replication. What differs is the intervention: we impose a forced reasoning cap, not a mode switch, and that produces a different mechanism with a similar symptom.

**The two-channel split has been measured, but never used as a correction.** [Elastic Reasoning (arXiv:2505.05315)](https://arxiv.org/abs/2505.05315) plots thinking against solution tokens per budget. It uses separate budgets, which protect the answer channel, so its answer tokens stay roughly stable. Ours inflate by 5 to 28x because the budget is shared. Relocation is therefore the cost of coupling, and split budgets are a mitigation we do not claim. [Kaiser et al., Beyond Accuracy (arXiv:2602.09805)](https://arxiv.org/abs/2602.09805) warn that visible tokens understate total compute. We show the opposite failure: reasoning tokens overstate savings. We claim novelty only for lambda as a named correction factor applied to someone else's cost claim.

**Allocation is the closest prior art for our decision question.** [Snell et al. (arXiv:2408.03314)](https://arxiv.org/abs/2408.03314) allocate compute by difficulty, but their bins come from 2,048 samples per question, a cost they leave off the axis. [Zuo and Zhu (arXiv:2506.12721)](https://arxiv.org/abs/2506.12721) show theoretically that headroom is governed by how much per-question required compute varies. [Brown et al. (arXiv:2602.01237)](https://arxiv.org/abs/2602.01237) state the same gate we use, that an adaptive method must beat the non-adaptive baseline, and report that adaptive loses at higher budgets. [Zhang et al., Budget Boundary Effects (arXiv:2609.38699)](https://arxiv.org/abs/2609.38699) recommend that budget curves jointly state the cap and the realized cost. We add the channel-level decomposition they do not measure.

**Where we differ.** We use the oracle to test whether a gain exists, not to compute one, and we report the noise floor beside every oracle figure. We also withdrew our own earlier claim that MATH500 has zero headroom. That claim came from an n=30 arm with a binding cap, and at n=120 the oracle is a Pareto improvement. What survives is that the headroom is small and sits at the noise floor.

## 4. Setup and methods

**Models.** DeepSeek-R1-Distill-Qwen-7B (Q4_K_M primary, Q6_K control) and 1.5B, Qwen3-4B, Qwen3.8-27B and QwQ-32B. The main engine is local `llama.cpp` with a server-side `--reasoning-budget`. QwQ-32B also ran a full grid on OSC H100s under vLLM with a per-request `thinking_token_budget`.

**Data and protocol.** MATH500 (n=120 per arm, stratified) and AIME. All arms are matched on seed 7781, temperature 0.6 and `answer_cap` 40000. No model is trained or fine-tuned. Every claim carries a Wilson interval, and verifier scripts recompute each headline number from per-question records rather than from cached summaries.

**Cost accounting.** With reasoning saving `S_r` and answer-to-reasoning ratios lambda0 (before) and lambda1 (after) the cap, the real saving is:

$$
S_{total} = 1 - (1 - S_r)\,\frac{1 + \lambda_1}{1 + \lambda_0}
$$

The formula gives 0.376 where direct measurement gives 0.375 on our own traces. Setting `S_total > 0` gives a falsification test that needs only numbers a paper already reports: a claim survives only if `lambda1 < (1 + lambda0)/(1 - S_r) - 1`.

**Table 1. The three proposed baselines, costed per query.**

| Model | Baseline | Budget | Samples/q | Accuracy | Tokens/query |
| --- | --- | --- | --- | --- | --- |
| R1-7B | greedy (unbudgeted) | none | 1 | 85.8% | 3,378 |
| R1-7B | fixed budget | 128 | 1 | 85.0% | 2,148 |
| R1-7B | fixed budget | 256 | 1 | 83.3% | 1,914 |
| R1-7B | fixed budget | 512 | 1 | 85.8% | 2,286 |
| R1-7B | self-consistency | 2048 | 4 | 86.9% | 12,113 |
| Qwen3-4B | greedy (unbudgeted) | none | 1 | 86.7% | 4,283 |
| Qwen3-4B | fixed budget | 192 | 1 | 89.2% | 3,642 |
| Qwen3-4B | self-consistency | 2048 | 4 | 87.1% | 14,869 |

Self-consistency must be costed per query, not per trace. SC@2048 on the 7B buys 1.1 points over greedy for 3.6x the tokens.

## 5. Preliminary results

**Budgeting relocates work.** At a 128-token thinking budget, 94% of generated tokens are answer tokens, against 10% unbudgeted. The ratio lambda rises from 0.10-0.15 unbudgeted to between 0.35 and 61.5 under a cap.

**Table 2. Claimed versus real savings.**

| Setting | Claimed reasoning saving | Real total saving | Overstatement |
| --- | --- | --- | --- |
| R1-7B, B=512 | 84% | 32% | 2.6x |
| R1-7B, B=256 | 92% | 43% | 2.1x |
| Qwen3-4B, B=128 | 97% | 12% | 7.9x |
| Qwen3-4B, B=64 | 98% | 6% | 15.4x |

The B=64 saving does not survive its own interval: a paired bootstrap over the 120 questions gives [-1.4%, 13.5%], which contains zero. Token totals are heavy-tailed, so a saving is about twice as noisy as an accuracy from the same questions.

**The aggregate hides reversals.** Between 17% and 44% of individual questions cost more after capping, across three models and two engines. The worst case is a Qwen3-4B question where a 64-token thinking budget produced a 12,340-token trace, 106% more than the same question cost with no budget.

**A published two-channel table behaves differently.** Almohanna's audit of L1-Exact (Zenodo 10.5281/zenodo.23355265; 32,000 generations) has lambda of 0.085 to 0.200, because L1 caps the complete output. Our correction predicts 88.7% total saving against 88.7% measured, an overstatement of 1.00x. Lambda differs by a factor of 308 between a total-output cap and a reasoning-only cap. "The budget saves X%" is therefore not well posed without saying which channel it caps.

**There is a noise floor.** Two independent single samples of the same question disagree on 3.4-3.5% of questions in three cells and 6.2% in the fourth. Two whole-arm re-runs differ by 1.7-3.3 points at n=120. Between-budget disagreement is 6.7-14.2%, the same order, so a one-sample table cannot attribute it to difficulty structure.

**Is allocation worth building?** The oracle headroom is the accuracy of a perfect, free per-question budget minus the best fixed budget.

| Benchmark | Oracle headroom | Reading |
| --- | --- | --- |
| MATH500 | +2.5 to +6.7 points | same order as the noise floor |
| AIME | +8.3 points | allocation may pay |

**But that headroom is measured in the wrong currency, and the cost-side headroom is larger.** Using the same paired records, let `t0` be a question's total tokens unbudgeted and `t1` under the cap. The accuracy-safe oracle takes the capped trace only when it is cheaper *and* no less correct:

| Arm | Always cap vs none | Accuracy-safe oracle vs none | Oracle beats always-cap by | Ratio |
| --- | --- | --- | --- | --- |
| Qwen3-4B, B=64 | -6.4% | **-16.0%** | -10.3% | **2.5x** |
| Qwen3-4B, B=128 | -12.6% | **-19.9%** | -8.3% | **1.6x** |
| R1-7B, B=512 | -32.3% | **-38.9%** | -9.6% | **1.2x** |

Routing the cap decision is therefore worth 1.2-2.5x the cap's own saving, and on the arm where the cap nearly fails (B=64: 6.4% with an interval containing zero) it is worth 2.5x as much. **So the answer splits by currency: allocation is not worth it in accuracy points, but it is in tokens** — and the token headroom comes from deciding *whether* to cap a question, not *how large* the budget should be.

**That prize is real and we cannot reach it.** Flip status separates by under one pooled standard deviation on every signal a deployment has: difficulty level (flip rates non-monotone, 38/33/38/71/38% across levels 1-5), time to first token (0.07-0.52 sd), mean log-probability (-0.14 to +0.45 sd), prompt length (0.00-0.52 sd) and the four-bin step-entropy profile (-0.02 to -0.44 sd). A fitted logistic regression, cross-validated with training-only standardisation so no question is scored by a model that saw it, reaches out-of-fold AUC 0.38-0.69 and captures only **0-9%** of the oracle's gain. A streaming abort rule would have to fire within 12-26% of a trace to pay for the prefix it abandons, so those figures are an upper bound. The headroom is large and not linearly separable from cheap features.

On QwQ-32B, accuracy is non-monotone in the budget: 70.8% at B=128, 60.0% at B=1024, 70.8% at B=4096 and 89.2% unbudgeted. The dip at B=1024 is confirmed against both neighbours by exact McNemar.

**Removing a loop versus capping it: measured, and it exposes a hole in our own diagnostic.** The released weight-edited checkpoint of Qwen3.5-0.8B and its base were both run on MATH-500 at n=120 (jobs 16377849/16377850, 120 of 120 questions, zero failures), one sample, temperature 0.6, `max_tokens` 8192, each channel counted through the server's tokenizer:

| checkpoint | reasoning/trace | answer/trace | answer characters, all 120 | lambda |
| --- | --- | --- | --- | --- |
| base | 2,837 (median 915) | **0** | **0** | **0.000** |
| edited | 3,202 (median 868) | 9 | 2,784 | **0.003** |

**Both checkpoints think and then answer essentially nothing.** The base model emitted zero characters of answer across all 120 questions. So lambda came out at 0.003, against the cap's 21.5-61.5 — **the prediction held, but for the wrong reason: there was no answer channel for the work to move into.**

**That is a limitation of this project's own test.** Both the correction and the falsification test assume the answer channel exists; when it is empty, lambda is near zero and every test reports the best possible outcome while the model produces nothing. **Every lambda-based claim needs a companion check that the model answered at all.** We are adding that check, and it is the sharpest thing this side-experiment produced.

This does not refute the published result: they report 32,768 tokens and four to sixteen samples per problem, where we used 8,192 and one. A weaker protocol producing a weaker outcome is expected, and the follow-up is a bounded rerun at their settings with our grader.

## 6. Limitations and plan to the final report

**Limitations.** Most arms are single-sample at temperature 0.6, so the noise floor applies to our own tables too. Two engines (llama.cpp and vLLM) give different results for QwQ-32B, and the 25.8 against 18.3 point gap shows the confound is real. AIME has only 30 questions per year, so its intervals are wide. We have not run a trained allocator, and the proposal's early-stopping component is untested.

| Priority | Item | Why |
| --- | --- | --- |
| High | One arm each on GSM8K-Platinum and StrategyQA | Generality check that answers the scope reduction |
| High | A minimal allocator (bin by trace length and confidence), scored as a fraction of oracle headroom | Gives the proposal's two components a direct answer |
| High | Finish the loop-removal versus capping experiment | Tests whether relocation is the cost of capping or of the pathology |
| Medium | Re-run one QwQ budget point on llama.cpp | Removes the cross-engine confound |
| Medium | Densify the AIME budget grid | AIME is the only place headroom looks promising |
| Low | Feasibility probe for step-level early stopping | The proposal's second component |

**Ethics and reproducibility.** All models were trained on web-scale corpora and may have seen MATH-style problems, which is why AIME is included. No human subjects, personal data or training are involved. Every number here is recomputed by verifier scripts from `results/**/generations.jsonl`.

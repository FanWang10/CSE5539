# Mid-Project Check-In: Cost Accounting for Reasoning Budgets

**Ziqi Wang, Fan Wang** · The Ohio State University · CSE 5539 · November 2026

> **NOTE TO AUTHORS — DELETE BEFORE SUBMISSION.** This is the 3–4 page check-in, structured along the
> proposal's own sections. Every number is recomputed from per-question records by the scripts listed in §9.
> **I do not have the written proposal-stage feedback in the repository**, so §3 answers the proposal's own two
> open TODOs plus the review risk we had recorded ourselves. If you have the actual feedback text, §3 is the
> section to rewrite.

---

## 1. Background and Main Goal

Reasoning models let a deployment trade thinking tokens for accuracy by imposing a thinking budget `b`: once
the allotted reasoning is spent, the model must commit to an answer. The allocation literature builds on one
assumption — that **choosing `b` per question saves cost without costing accuracy**.

The proposal committed to building a framework that (1) assigns a per-question thinking budget from perceived
difficulty and (2) stops redundant attempts once reasoning steps converge, reporting accuracy, token usage and
latency against three baselines: greedy decoding, a fixed thinking budget, and fixed-step self-consistency.

What the mid-point work has established is that **the dangerous step is not the allocator but the accounting.**
A thinking budget does not remove work; it moves work from the reasoning channel into the answer channel.
Consequently:

> **A saving computed from reasoning tokens is not a cost saving. It can be overstated by 15×, and it can
> fail to exist at all.**

This reoriented the project from *building an allocator* to *making the measurement correct first, and then
deciding whether allocation is worth building*. §2 states what changed and why, §5 gives preliminary results.

## 2. What changed since the proposal, and why

| Proposal commitment | Status | Evidence |
| --- | --- | --- |
| Difficulty estimator + step-level early stopping | **Not built as specified**; the *decision criterion* is now measured: perfect per-question routing is worth **+2.5 to +6.7 points** on MATH500, inside the noise floor | §5.7 |
| Three baselines (greedy / fixed budget / SC@N) | **All three run**, matched on seed, temperature and answer cap | §4 |
| Five datasets | **MATH500 primary + AIME**; GSM8K-Platinum, AMC23, StrategyQA not yet run | §4, §6 |
| Four models | **Five run**: R1-Distill-Qwen 1.5B and 7B (Q4_K_M, Q6_K), Qwen3-4B, Qwen3.8-27B, QwQ-32B | §4 |
| Savings measured in tokens | **That measurement is itself the error**, see §5.3–5.6 | main result |

The pivot is not an abandonment of the proposal — the proposal had already named the hazard, writing that a
model may commit *"early enough that it abandons reasoning and pads the answer channel, in which case total
cost rises rather than falls."* **We turned that qualitative worry into a correction formula, a falsification
test, and a per-question measurement.** That is worth more than an additional allocator, because it changes
the standing of other papers' tables rather than adding one more number to ours.

## 3. Response to the proposal-stage feedback

The review asked one question with two parts:

> *"Current models like qwen 3 are trained with 'adaptive' reasoning. How would you control their length? If
> the model stops early but your budget is higher, do you force it to keep generating?"*

**Our October answer was that we never force generation — the budget is a ceiling, not a target — and that
adaptivity is real but model-dependent.** Both halves survive, and **measuring them changed our conclusion
about what a cap actually buys.** We report the revision rather than only the confirmation, because it is the
larger result.

### 3.1 "Do you force it to keep generating?" — no, and we can now quantify what that costs us

**The design choice is unchanged:** the model is allowed to stop below the cap, always. What October conceded
only in words — *"where the model already stops below the cap, the cap buys us nothing at all"* — is now a
measured quantity. We call it the **escape fraction**: the share of traces that stop without touching the cap.

| budget | 128 | 256 | 512 | 1024 | 2048 | 4096 |
| --- | --- | --- | --- | --- | --- | --- |
| traces escaping the cap (QwQ-32B) | 0% | 0% | 0% | 3% | 33% | **69%** |

**At a loose budget the cap is inert for most traces** — 69% of them at B=4096 — which is the reviewer's
scenario in its extreme form. **At a tight budget it binds and the work relocates** (§5.2–5.3). **And in
between it is actively worse than either**, because QwQ-32B's accuracy is **non-monotone with its minimum at
B=1024**, confirmed against both neighbours (§5.7).

**So the answer to "how would you control their length" is that we do not try to.** We ask the reviewer's own
question — *where does the cap stop binding* — and answer it **cheaply at inference** from the answer-channel
share ρ, which is free on the same generation (§4.4 of the full paper). **That reframes the contribution from a
controller to a diagnostic**, which is the weaker claim and the one the data supports.

### 3.2 "Adaptive reasoning" — real, but our October evidence overstated it in both directions

October reported two measurements: **Qwen3-4B flat across a 12× budget range (85.0–89.2%)**, and **QwQ-32B
catastrophic (90.8% → 65.0% at B=128, a 25.8-point loss)**. Neither is wrong, and both need qualifying:

- **Qwen3-4B.** The accuracy is indeed flat. **But so is the saving.** The corrected token saving at B=64 is
  **6.4%, with a 95% bootstrap interval of [−1.4%, 13.5%] that contains zero** (§5.3). **So the 4B is a model
  on which the cap neither costs nor saves anything measurable** — "flat" was carrying more weight than we
  realised, and it is flat in *both* channels of the result.
- **QwQ-32B.** The 25.8 points came from a single llama.cpp arm at B=128. A nine-point grid on vLLM gives
  **89.2% unbudgeted against 70.8% at B=128 — 18.3 points** (§5.7), and, more importantly, **the curve is not a
  cliff at a threshold but non-monotone, worst in the middle.** "Catastrophic when tight" was the wrong shape.

**A model whose adaptive training holds is a model where the cap is a no-op; a model where it fails is one where
the cap is worst in the middle.** Neither case is "the cap is a length control".

### 3.3 What the feedback produced that the proposal did not contain

Chasing the reviewer's question is what produced the paper's main result. October's headline was *"32.3%
total-token saving at exactly unchanged accuracy"* on R1-Distill-7B. **That remains true as a point estimate,
and it is now stated with three qualifications we could not make then:**

1. **The saving has an interval.** 95% bootstrap half-width is **±6 points** on that arm, because token totals
   are heavy-tailed; a cost figure from 120 questions is roughly **twice** as noisy as an accuracy figure from
   the same questions (§5.3).
2. **The aggregate hides per-question reversals.** At that budget **21% of individual questions became more
   expensive**, because the reasoning channel empties and the answer channel absorbs the work. Our close-out
   figure: the 36.4% saving at B=128 is accompanied by 17% of questions costing more.
3. **The saving is not a cost saving on every model.** On Qwen3-4B at B=64 a 98% reasoning-token cut is a 6.4%
   total cut with an interval containing zero, and on a published complete-output-length model the same
   correction is a **no-op at 1.00×** (§5.6).

**None of that was visible in October.** The reviewer's question about forcing generation is what made us look
at where the cap binds, and looking there is what revealed the relocation.

### 3.4 Two other concerns, closed

The proposal's own TODOs are both resolved: the local server **does** return per-token log-probabilities
including for reasoning tokens (399 entries on a pure-thinking trace), so a confidence-based estimator is
feasible but of doubtful value (§5.7); and the 4096 grid ceiling was **too low**, since on AIME **47 of 240
traces hit the 16k `max_tokens` limit**, truncating the answer channel. Every arm now records `answer_cap` and
`length_finish` and is checked against both before comparison. **Scope** shrank from five benchmarks to MATH500
+ AIME — a trade, not an omission: one arm at n=120 with multiple seeds and temperatures supports a conclusion
better than one arm on five benchmarks, and the two omitted benchmarks return as generality checks (§6).

## 4. Setup and baselines

**Models.** `DeepSeek-R1-Distill-Qwen-7B` (Q4_K_M primary, Q6_K control), `1.5B`, `Qwen3-4B`,
`Qwen3.8-27B`, `QwQ-32B`. Local `llama.cpp` with a server-side `--reasoning-budget` is the main engine;
QwQ-32B additionally ran a full grid on OSC H100s under vLLM with a per-request `thinking_token_budget`.
**Data.** MATH500 (n=120 per arm, stratified) and AIME. **No training or fine-tuning.**

**Table 1. The three baselines the proposal committed to**, matched on seed 7781 / T=0.6 / `answer_cap` 40000.

| Model | Baseline | Budget | Samples/q | Accuracy | Tokens/trace | **Tokens/query** |
| --- | --- | --- | --- | --- | --- | --- |
| R1-7B | greedy (unbudgeted) | — | 1 | 85.8% | 3,378 | **3,378** |
| R1-7B | fixed budget | 128 | 1 | 85.0% | 2,148 | **2,148** |
| R1-7B | fixed budget | 256 | 1 | 83.3% | 1,914 | **1,914** |
| R1-7B | fixed budget | 512 | 1 | 85.8% | 2,286 | **2,286** |
| R1-7B | self-consistency | 256 | 4 | 85.8% | 2,157 | **8,626** |
| R1-7B | self-consistency | 2048 | 4 | 86.9% | 3,028 | **12,113** |
| Qwen3-4B | greedy (unbudgeted) | — | 1 | 86.7% | 4,283 | **4,283** |
| Qwen3-4B | fixed budget | 192 | 1 | **89.2%** | 3,642 | **3,642** |
| Qwen3-4B | fixed budget | 512 | 1 | 86.7% | 3,079 | **3,079** |
| Qwen3-4B | self-consistency | 2048 | 4 | 87.1% | 3,717 | **14,869** |

Two observations matter for the final report. **First, the fixed budget barely moves accuracy** — 85.0 / 83.3 /
85.8 against 85.8 unbudgeted on the 7B, and an 8-point 4B grid spanning 4.2 points with its optimum at B=192
rather than at the largest budget — while token counts fall. **Second, self-consistency must be costed per
query, not per trace.** SC@2048 on the 7B buys +1.1 points over greedy for **12,113 tokens per query, 3.6× the
greedy cost**. Reporting only tokens per trace would make it look free, which is precisely the error this
project is about.

## 5. Preliminary results

### 5.1 First establish resolution: the single-sample noise floor

Nearly every budget table is one sample per cell at temperature > 0. The expected disagreement between two
independent single samples of the same question is **3.4–3.5%** in three cells and **6.2%** in the fourth; two
whole-arm re-runs differ by **1.7–3.3 points** at n=120; and the floor is **length-dependent within an arm**
(0.6% on the shorter half of our questions against 6.2% on the longer half). **A one-sample-per-cell table
therefore cannot resolve a per-question effect of the size the allocation literature claims** — and reporting
the floor is cheap: one self-consistency arm at the same seed, cap and temperature.

### 5.2 Budgeting relocates work rather than removing it

At a fixed thinking budget the reasoning channel empties and the answer channel inflates: **94%** of generated
tokens are answer tokens at a 128-token thinking budget against **10%** unbudgeted, and the measured
answer-to-reasoning ratio **λ rises from 0.10–0.15 unbudgeted to 0.35–61.5**.

### 5.3 The correction, and why the corrected number can fail to exist

With a claimed reasoning saving `S_r` and channel ratios `λ₀` (before) and `λ₁` (after):

> **`S_total = 1 − (1 − S_r)·(1 + λ₁)/(1 + λ₀)`**

Verified against our own traces: the formula gives **0.376** where direct measurement gives **0.375**.

**Table 2. Corrected savings.**

| Setting | Claimed reasoning saving | Real total saving | **Overstatement** |
| --- | --- | --- | --- |
| R1-7B B=512 | 84% | 32% | 2.6× |
| R1-7B B=256 | 92% | 43% | 2.1× |
| Qwen3-4B B=128 | 97% | 12% | **7.9×** † |
| **Qwen3-4B B=64** | **98%** | **6%** | **15.4×** |

† This is the one cell that pools two runs: two overlapping 4B grids each contributed a complete 120-question
arm at B=128, and the quoted 7.9× averages all 240 records. The two runs individually give **8.3× and 7.7×** —
they differ by two questions of accuracy, which is the between-run spread showing up inside one cell. Pooling
replicates of an identical configuration is the right way to reduce variance; doing it silently would not be.
The range endpoints (2.1× and 15.4×) come from arms with no replicates.

**And the 6.4% does not survive its own interval.** A paired bootstrap (10,000 resamples of the 120 question
indices, keeping each question's baseline/capped pair together) puts its **95% interval at [−1.4%, 13.5%],
which contains zero**; a second arm (4B B=256, 10.0%) gives **[−0.4%, 19.6%]**, also containing zero. **So a
98% reasoning-token claim corrects to a saving that is not distinguishable from none at n=120.** That is a
stronger conclusion than overstatement.

The same bootstrap yields an asymmetry worth stating: **the sampling noise on a saving is about twice the noise
on an accuracy** from the same questions (3.4–7.3 points against 1.7–3.3). Token totals are heavy-tailed — a
few questions run past 12,000 tokens — so a cost figure from 120 questions is intrinsically less precise than
an accuracy figure from the same 120.

### 5.4 The correction is also a falsification test

Setting `S_total > 0` and rearranging gives a test that needs **only the numbers a paper already reports**:

> **`λ₁ < (1 + λ₀)/(1 − S_r) − 1`**

| Claimed saving | Largest `λ₁` that survives | Our measured `λ₁` |
| --- | --- | --- |
| 50% | **1.22** | **21.5** → falsified |
| 90% | 10.10 | 21.5 → falsified |
| 99% | 110.0 | 61.5 → survives |

**This inverts the usual intuition: the modest claims are the ones that cannot be true.** A claim of "we cut
thinking by half" requires `λ₁ < 1.22` and is falsified by our measurements; "we cut it by 99%" requires
`λ₁ < 110` and survives, because a small fraction of a small number is easily swamped by the answer channel.

### 5.5 The aggregate hides a per-question reversal

A capped trace is more expensive than its unbudgeted counterpart exactly when **the answer channel grew by more
than the reasoning channel shrank** — a test with no free parameters. **Between 17% and 44% of individual
questions cost more after capping, on three models and two engines.** The worst single case: Qwen3-4B question
351, where a **64-token** thinking budget produced a **12,340-token** trace — **193× the cap and 106% more than
the same question cost with no budget at all** — with the reasoning channel obeying the cap exactly.

**The net saving a table reports is the sum of questions that got cheaper and questions that got dearer.** On
the 4B at B=64 the net is 6.4% while **43% of questions became worse**, so a method validated on the aggregate
is wrong on nearly half of individual deployments. That is a larger problem than the saving being optimistic.

### 5.6 Auditing a published two-channel table

We found one published table that reports both channels. Almohanna (2026, Zenodo 10.5281/zenodo.23355265)
audits L1-Exact on **all 500 MATH-500 problems with 16 seeds per budget — 32,000 generations** — reporting mean
delimited reasoning length alongside mean complete-output length:

| Request | Reasoning | Complete output | **Answer** | **λ** |
| --- | --- | --- | --- | --- |
| 512 | 356 | 400 | **44** | 0.124 |
| 1024 | 865 | 1,038 | **173** | 0.200 |
| 2048 | 1,773 | 2,040 | **267** | 0.151 |
| 3600 | 3,259 | 3,537 | **278** | **0.085** |

Tightening from 3,600 to 512 claims an **89.1%** reasoning saving; the real total saving is **88.7%**, an
overstatement of **1.00×** — and our formula predicts 88.7%, matching the direct measurement.

**The correction is a no-op here, and that is the result.** L1 is trained to a complete-output length objective,
so its budget sits on the **total**: shortening reasoning shortens everything and the answer channel never
inflates. Beside our own thinking-channel arms the two regimes separate by a **factor of 308 in λ on the same
benchmark family**:

| Regime | λ | Overstatement |
| --- | --- | --- |
| L1, budget on the complete output | **0.085–0.200** | **1.00×** |
| our Qwen3-4B at B=64, budget on reasoning only | **61.5** | **15.4×** |

**So "the budget saves X%" is not a well-posed claim without saying which channel it caps** — and reporting the
1.00× case is what makes the 15.4× case mean something. The test of §5.4 also discriminates correctly here:
their `λ₁` of 0.124 sits far below the 8.94 permitted at their claimed saving, so their claim survives, as it
should.

### 5.7 Scale: is allocation worth building?

**Table 3. Oracle headroom** — the accuracy of a perfect, free, clairvoyant per-question budget minus the best
single fixed budget.

| Benchmark | Chain-tail saturation `F_L` | **Oracle headroom** | Reading |
| --- | --- | --- | --- |
| MATH500 | 0.94–0.98 | **+2.5 to +6.7 points** | same order as the noise floor |
| AIME | 0.97–1.00 | **+8.3 points** | allocation may pay |

**Both tails are saturated, so the tail is not what distinguishes the benchmarks — the headroom is.** This
refines the proposal's early-stopping component: saturation says a budget is *cheap to impose*, headroom says
whether allocating it *buys anything*. On MATH500 the oracle is nonetheless a **Pareto improvement** — higher
accuracy with fewer tokens than the most accurate fixed budget on two of three models — so "allocation cannot
help" is false; what fails is the **cheap** estimator, since Snell et al.'s probe costs 2,048 samples per
question against our entire per-question budget of 1,200–3,400 tokens.

**And on QwQ-32B, more thinking is not monotonically better.** A nine-point grid at n=120 per point on one
engine reads 70.8 / 65.8 / 65.0 / 65.8 / **60.0** / 69.2 / 70.8 / 82.5% against **89.2% unbudgeted** — **worst
in the middle**, at B=1024, confirmed against *both* neighbours by exact McNemar (`b−c = −7` and `−9` against a
resolution of 6). Total output stays in **2,907–4,344** tokens while reasoning grows **29×**: the cap selects
*where* the tokens go, not how many there are.

## 6. Work remaining before the final report

| Priority | Item | Why |
| --- | --- | --- |
| High | One arm each on GSM8K-Platinum and StrategyQA | the proposal's generality check; answers the scope reduction |
| High | A minimal allocator (bin the unbudgeted trace by length and confidence), reported as a fraction of oracle headroom | gives the proposal's two components a direct answer |
| Medium | Re-run one QwQ budget point on llama.cpp | removes the cross-engine confound (already quantified: λ differs 1.03×) |
| Medium | Densify the AIME budget grid | AIME is the only place headroom looks promising |
| Low | A feasibility probe for step-level early stopping | the proposal's second component |

## 7. Ethics

**Contamination.** All models were trained on web-scale corpora and have likely seen GSM8K- and MATH-style
problems, which is why the proposal proposed adding AIME 2025. We keep that commitment, with a caveat we have
measured: AIME has 30 questions, so a single arm at n=30 has wide intervals — our own n=30 and n=60 pairs
disagree on MATH500 dispersion (0% against 12%), which is the sample-size hazard itself.
**No human subjects, no personal data, and no model was trained.** Compute footprint is small: roughly 40 runs
across one 16 GB consumer card and allocated HPC time on two 32 GB-class GPUs.

## 8. Reproducibility

```
python -u scripts/checkin_baselines.py      # Table 1, costed per query
python -u scripts/noise_floor.py            # §5.1
python -u scripts/relocation_reanalysis.py  # Table 2, lambda
python -u scripts/relocation_audit.py       # §5.4 thresholds
python -u scripts/flip_per_question.py      # §5.5 per-question reversal
python -u scripts/audit_published.py        # §5.6 published-table audit
python -u scripts/decide.py --model r1-distill-7b --dataset math500   # Table 3
python -u scripts/qwq_grid.py && python -u scripts/dip_test.py        # §5.7 scale
```

Every number in this report is recomputed by the six `scripts/verify_*.py` verifiers from
`results/**/generations.jsonl`, not read from a cached summary.

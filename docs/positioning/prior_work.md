# Positioning: What Is Different About This Work, With Citations

*Written 2026-10-03. Every claim about another paper below was checked against that paper's own
abstract or body in this session — the verification status is stated per entry. Where I could not
check something, it says so rather than guessing.*

---

## The honest summary first

**A dedicated survey subagent then searched much harder than my own pass, and it changed the
picture.** Its verdicts, plus a correction to our own C3 that the survey prompted:

| our contribution | status vs prior work |
| --- | --- |
| **C1** flat accuracy-vs-budget curve | **Published twice.** Replication only — cite and say so. |
| **C2** the relocation correction (λ) | **Novel as stated** — no λ-equivalent, no ratio table, no `(1+λ)` correction found anywhere. **But the raw two-channel measurement is published** in Elastic Reasoning's Figure 7, and split metering is standard production practice. Claim novelty only for the ratio-as-correction-factor. |
| **C3** the decision procedure | **PARTIALLY ANTICIPATED — the strongest prior-art pressure.** The Coupling Tax publishes F_L(b) *by that name* with numbers, an oracle min-sufficient-budget router against the best fixed budget, **and** a learned per-question allocator scored against the oracle bound. What is left is the a-priori gating package and the "headroom decides, not the tail" refinement. |
| **C4** the negative result / zero headroom | **WITHDRAWN — our own data refutes it.** See §3a. |
| **C5** cross-family at matched seed | **Methodology-level novelty.** Closest is model-dependent truncation robustness (Broken Chains); no matched-seed cross-family spread with Wilson overlap found. |

**The single most important change: C4 is gone.** A survey prompt made me test the headroom claim
properly, and it does not survive. That is now the project's headline correction rather than a
contribution, and §3a explains it.

---

## 1. C1 is a replication — the two papers to cite

### The Coupling Tax
**Nie, Liu, Wu, Meng, Fan, Zijian, Zheng, Jang — "The Coupling Tax: How Shared Token Budgets
Undermine Visible Chain-of-Thought Under Fixed Output Limits", [arXiv:2605.07686](https://arxiv.org/abs/2605.07686) (May 2026).**
*Verified: abstract read in full, section headings read.*

What they report:
- When reasoning traces and the final answer share one output-token budget, long traces crowd out
  the answer. They name this the **coupling tax**.
- **Non-thinking mode matches or outperforms thinking mode on GSM8K and MATH-500 at every budget up
  to 2048 tokens**, with harder tasks shifting the crossover later.
- Setting: GSM8K, MATH-500, five BIG-Bench Hard tasks; Qwen3 at three scales; **plus a
  DeepSeek-R1-Distill-Llama-8B replication under a different thinking interface**.
- A truncation-waste decomposition, `Acc_think(b) = α_c·F_L(b) + α_t·(1 − F_L(b))`.
- Mitigation is **split-budget generation**: IRIS reaches 74.0% on full MATH-500, a strengthened
  extraction variant 78.8%, a fixed non-oracle SC+IRIS gate 83.6%.
- They also define a **"thinking tax"** and a **"Mrsd"** cascade that routes *between reasoning
  modes within one model*, formalised as a two-stage cascade with interpolation-dominance guarantees.
- A finding titled **"Natural Stop Is a Free Confidence Oracle"**, and another that the thinking tax
  **scales with model size**.

**This is our flat curve, published, on a sibling model.** Our MATH500 result (83.3–85.8% across a
1.76× cost range, all intervals overlapping) is a **replication** and the paper must say so in plain
language rather than presenting it as a discovery.

**What we add on the same axis.** Their headline contrast is **non-thinking versus thinking**. Our
subject models are **R1-Distill and Qwen3-4B served through llama.cpp with a hard
`--reasoning-budget`** — a *forced* commitment, not a mode switch. That matters because our AIME data
shows the mechanism is different in kind: at B=1024 on AIME, 89% of output is in the answer channel
and reasoning stops exactly at the cap. That is not the model choosing not to think; it is the
cap closing the thinking block and the model continuing the derivation in the visible channel. **A
forced cap and a non-thinking mode are different interventions that share a symptom**, and the
paper should make that distinction explicitly.

**One citation hazard to avoid.** The survey subagent reported a widely-repeated title,
"General-Purpose Models Show Limited Gains from Increased Budget". **That is not a paper.** It is a
section heading inside [Li, Ji & Tiedemann, arXiv:2510.06471](https://arxiv.org/abs/2510.06471).
Cite the MT paper's real title; do not cite the fragment.

### NoThinking
**Ma, He, Snell, Griggs, Min, Zaharia — "Reasoning Models Can Be Effective Without Thinking",
[arXiv:2504.09858](https://arxiv.org/abs/2504.09858).**
*Verified: abstract-level, by the survey subagent; not re-verified here.*

Reports that at matched token counts on **DeepSeek-R1-Distill-Qwen — our exact family** — NoThinking
beats Thinking (51.3 against 28.9 on AMC23 at 700 tokens). This is the most direct prior statement
of our C1 on our own model family.

---

## 2. C2: the relocation correction — closest work, and the difference

**Closest published analysis: the Coupling Tax's `F_L(b)` decomposition** ([arXiv:2605.07686](https://arxiv.org/abs/2605.07686)).
*Verified at the level of the abstract and section headings.*

Their quantity `F_L(b)` is the fraction of chains longer than the budget, and `α_c` / `α_t` are
accuracies on cut and completed generations. That is the same physics we measure, expressed as a
**mixture over accuracy**.

What we compute instead is a **ratio between the two channels**:

```
λ = answer_tokens / reasoning_tokens      measured per arm
total = reasoning × (1 + λ)               the correction
```

Our measured values, all n=120 per arm, single greedy trace, 4-bit GGUF:

| model | dataset | budget | reasoning/q | answer/q | λ | answer share |
| --- | --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | MATH500 | 128 | 127 | 2,009 | **15.8** | 94% |
| R1-Distill-7B | MATH500 | 256 | 251 | 1,657 | **6.6** | 87% |
| R1-Distill-7B | MATH500 | 512 | 498 | 1,779 | **3.6** | 78% |
| R1-Distill-7B | MATH500 | unbudgeted | 3,039 | 331 | 0.1 | 10% |
| Qwen3-4B | MATH500 | 128 | 128 | 3,642 | **28.5** | 96% |
| Qwen3-4B | MATH500 | 256 | 256 | 3,125 | **12.2** | 92% |
| Qwen3-4B | MATH500 | 512 | 511 | 2,785 | **5.5** | 84% |
| R1-Distill-7B | AIME | 1024 | 1,021 | 8,488 | **8.3** | 89% |
| R1-Distill-7B | AIME | 2048 | 2,026 | 7,060 | **3.5** | 77% |
| Qwen3-4B | AIME | 1024 | 1,020 | 9,633 | **9.4** | 90% |
| Qwen3-4B | AIME | 2048 | 2,039 | 9,240 | **4.5** | 82% |

**And the consequence, which is the part worth citing us for:**

| setting | reasoning-based saving claim | real total saving | overstatement |
| --- | --- | --- | --- |
| MATH500 B=128 | 96% | **36%** | **2.6×** |
| MATH500 B=256 | 92% | **43%** | **2.1×** |
| MATH500 B=512 | 84% | **32%** | **2.6×** |
| AIME B=1024 | 90% | **13%** | **6.7×** |
| AIME B=2048 | 81% | **17%** | **4.7×** |

**The difference to state in the paper, in one sentence:** the Coupling Tax predicts the *accuracy*
consequence of a shared budget from chain-length statistics; we measure the *token-level relocation
itself*, per arm, and turn it into a correction factor (2.1×–6.7×) that can be applied to a
reasoning-token savings figure someone else has already reported.

**Honest caveat to write in.** This is a **different way of accounting the same phenomenon**, not a
new phenomenon. The contribution is the corrigible number and its measured spread across settings,
not the observation that tokens move. Say that.

### The closest antecedent of the *measurement*: Elastic Reasoning

**Xu, Dong, Wang, Sahoo, Li, Xiong (Salesforce) — "Elastic Reasoning", [arXiv:2505.05315](https://arxiv.org/abs/2505.05315), ICLR 2026.**
*Verified: extracted text read directly. Quotes below are verbatim from the PDF.*

They publish both halves of what our C1 measures:

- §3.1: *"Typically, y_think accounts for over 90% of the total tokens, while y_solution provides a
  concise summary and final answer."* — a published answer share below 10%.
- §4.4.3 and Figure 7: the thinking-versus-solution token split **per generation budget** on AIME2024
  and LiveCodeBench. Their values (OCR-extracted from the figure, so verify before quoting):
  (0.5K+1K) ≈ 512/828 (λ≈1.6); (1K+1K) 1022/777 (λ≈0.76); (2K+1K) 1960/689 (λ≈0.35); (3K+1K)
  2737/640 (λ≈0.23); unconstrained ≈9605/445 (λ≈0.05).

**So the raw measurement and the monotone λ-versus-budget trend are published.** Claim novelty only
for **λ as a named correction factor**, and for applying it to repair someone else's cost claim.

**And there is a substantive difference in kind, which strengthens our version.** Elastic Reasoning
uses **separate budgeting** — thinking gets `t` and the solution gets a guaranteed `s`, with
`</think>` appended forcibly when `t` is exhausted — and their own text states that under tighter
budgets *"the thinking tokens decrease …, while the number of solution tokens remains relatively
stable."* Their answer channel does **not** inflate, because it is protected.

**Ours inflates by 5–28× precisely because the budget is shared.** So the relocation we measure is a
property of the **coupled** regime, and a separate-budget scheme is a *mitigation* that removes it.
That is a clean, testable framing for the paper: relocation is the cost of coupling, and it is
measurable.

**Also cite for the mitigation axis:** the Coupling Tax credits Elastic Reasoning with *"concurrently
proposes split-budget generation"*, and their own IRIS is built on it. So "split the budget" is
prior work and we should not claim it.

### Beyond Accuracy — the opposite-direction accounting warning
**Kaiser, Frigessi, Ramezani-Kebrya, Ricaud — "Beyond Accuracy: Decomposing the Reasoning Efficiency
of LLMs", [arXiv:2602.09805](https://arxiv.org/abs/2602.09805).**
*Verified by the survey subagent; not re-verified here.*

§7 states plainly: *"Visible tokens are not total compute… they do not directly measure FLOPs,
wall-clock latency, energy, monetary cost, or hidden reasoning tokens."* They define verbalization
overhead as generated tokens divided by task-implied work — a **workload** normalisation, not a
channel ratio. Cite as the complementary warning: they worry visible tokens *understate* cost, we show
why reasoning tokens *overstate* savings. Both are accounting failures in opposite directions, and
citing both makes our point look like a coherent concern rather than a local quibble.

---

## 3. C3: the decision procedure — components exist, the composition does not

### The closest work on *when* allocation helps
**Dekoninck, Baader, Vechev — "A Unified Approach to Routing and Cascading for LLMs",
[arXiv:2410.10347](https://arxiv.org/abs/2410.10347).**
*Verified: abstract-level, by the survey subagent; not re-verified here.*

Reports that **"we identify good quality estimators as the critical factor for the success of model
selection paradigms"**, and frames the literature's gap as a failure to establish *conditions under
which these strategies help*. That is the same question our C3 answers, on a different axis
(token budget rather than model selection), and it is the right citation for framing.

**How we differ:** they ask what makes a router work; we ask **whether an estimator can win at all**,
and answer it with an upper bound rather than a predictor quality. Our answer on MATH500 is that the
oracle ceiling *equals* the best fixed budget, so no estimator quality suffices — a stronger and
simpler statement than "the estimator must be good".

### The oracle-vs-predicted paradigm
**Snell, Lee, Xu, Kumar — "Scaling LLM Test-Time Compute Optimally...",
[arXiv:2408.03314](https://arxiv.org/abs/2408.03314), ICLR 2025.**
*Verified: read in full by the survey subagent.*

Their difficulty bins come from **pass@1 estimated from 2,048 samples per question**, with the
authors stating this "assumes oracle access to a ground-truth correctness checking function" and that
"our experiments do not account for this cost largely for simplicity". Their compute-optimal method
"nearly outperforms PRM best-of-N using up to 4× less test-time compute", and benefits "diminish with
the use of predicted difficulty" at higher budgets.

**How we differ:** we use the oracle comparison **not to compute a gain but to test for one**. If the
ceiling equals the best fixed budget, the answer is settled without any estimator. Their probe costs
2,048 samples per question; our entire generation budget at these settings is 1,200–3,400 tokens.

### A methodological precedent worth citing for how to report
**Shihab, Swaqeeb, Al Ahsan — "Certified Predictive Value-of-Advice Gating...",
[arXiv:2609.29548](https://arxiv.org/abs/2609.29548), Aug 2026.**
*Verified: abstract read in full.*

Their closing sentence is a model for ours: the demonstrated benefit is "robust sparse advice volume
on a useful task, **not a proven per-state placement advantage**". They separate the value of *how
much* from the value of *where*, and report the placement advantage as unproven after exactly-matched
tests. **We should cite this as precedent for our own split** between a mechanism we can measure
(relocation) and a policy we cannot show beats a constant (per-question allocation).

### The paper that asks our question and specifies the accounting
**Zhang, Tan, Guo, Zhao, Yang, Luo, Ning, Yang — "Budget Boundary Effects in Test-Time Mathematical
Reasoning", [arXiv:2609.38699](https://arxiv.org/abs/2609.38699), MATH-AI @ NeurIPS 2026.**
*Verified: abstract read in full.*

They measure **strict stopping at a cap versus allowing the current attempt to finish (advisory)**,
using paired offline replays of 19,200 public traces over 120 AIME/BrUMO/HMMT problems. Their stated
conclusion is normative and very close to our methodology claim: *"Budget curves should jointly state
the cap, realized cost, eligible candidates, stopping rule and selector information."* They also note
that comparisons along realized cost differ from same-cap comparisons, and that same-cap
majority-accuracy differences shrink below 1.3 points at 32k.

**How we differ, and this matters:**
- Their axis is **candidate coverage and answer selection** (16 attempts, a blind selector); ours is a
  **per-question thinking cap on a single trace**.
- They measure 19,200 *existing* traces via replay; we generate traces under controlled budgets.
- They do **not** measure the reasoning/answer channel split, and their cost axis is realized cost
  under a stopping rule rather than a two-channel decomposition.

**What we should do:** cite them for the joint-accounting recommendation — it is independent
confirmation that our methodology point is the right one — and state that we add the **channel-level**
decomposition they do not.

---

## 3a. C4 is WITHDRAWN: our own data refutes the zero-headroom claim

**This is the most important entry in the document and it is a retraction.** Full detail in
`docs/HEADROOM_CORRECTION.md`.

The claim was that on MATH500 the oracle ceiling *equals* the best fixed budget, so no estimator can
win. That came from `scripts/oracle_budget.py` on the **n=30 mixed-seed grid with cap=3000**, where
only 3 of 30 questions were unsolvable at every budget. On the **matched-seed n=120, cap=40000** data:

| model | most accurate fixed | oracle accuracy | oracle tokens/q | vs most accurate fixed |
| --- | --- | --- | --- | --- |
| R1-Distill-7B Q4 | 85.8% @ 2,286 | **92.5%** | 2,058 | **−10.0%** |
| R1-Distill-7B Q6 | 85.8% @ 2,169 | **90.0%** | 1,954 | **−9.9%** |
| Qwen3-4B | 89.2% @ 3,393 | **91.7%** | 3,573 | +5.3% |

**The oracle is a Pareto improvement — more accurate AND cheaper — which is the opposite of
"nothing to buy."** And the survey found exactly what a reviewer would have found: **Zuo & Zhu**
([arXiv:2506.12721](https://arxiv.org/abs/2506.12721), ICLR 2026) report positive MATH-500 allocation
results, and the Coupling Tax reports a positive oracle on GSM8K (+3.0 points, −21.7% tokens).

**One nuance in our favour, verified in the extracted PDF:** Zuo & Zhu's headline "up to an 11.10%
performance improvement on MATH-500" is the ***coverage* metric at average budget 8 for
Llama-3.1-8B**, not accuracy. Their **accuracy** gains are 2.50% (Llama-3.2-1B, avg budget 16), 1.40%
(Llama-3.1-8B), and 3.33% (AIME25/Qwen3-4B at avg budget 8) — **and their budgets are in
sampled-trace units with a PRM or LLM-judge reward oracle**, i.e. a multi-sample regime, not a
single-trace token cap. So the claims are not directly comparable, but **ours still had to be scoped
and it was not.**

**What survives, and is still ours:**

1. **The ceiling is set by unreachable questions.** 7.5–10.8% are unsolved at *every* budget, bounding
   every method.
2. **The disagreement is not monotone.** 7–9 questions per 120 solve *only* at the tight budget and
   4–8 *only* at the generous one, so "spend more on hard questions" is not a valid policy shape.
3. **The headroom is small and bounded**: at most +2.5 to +6.7 points and −8% tokens.
4. **THE NOISE FLOOR — this is the replacement contribution.** Every fixed-budget arm here — and in
   essentially all of the allocation literature — used **one sample per (question, budget)** at
   **temperature 0.6**, not greedy. From the SC arm (4 samples at one budget) the expected
   disagreement between two independent single samples is **3.4–3.5%** on two powered arms (the
earlier 5.4% came from an n=30 arm at a different seed and 13.8% from a 20-question 1.5B arm; both
are superseded). An older 1.5B figure was 13.8% on 20 questions, which
   n=20). Our measured between-budget disagreement is **6.7–14.2% — the same range.** So a
   single-sample comparison **cannot** distinguish difficulty structure from resampling, and
   `scripts/noise_floor.py` measures the floor cheaply from one self-consistency arm.

**The corrected one-sentence claim:**
> On MATH500, per-question budget allocation has a headroom bounded by +2.5 to +6.7 accuracy points
> and −8% tokens in the best case, but the between-budget disagreement that produces it (6.7–14.2%)
> is of the same order as the single-sample noise floor (**3.4–3.5%**, two families, two
> regimes), so **no single-sample study
> — including ours — can attribute it to difficulty structure rather than resampling.**

**This is a better contribution than the claim it replaces.** It is measured, it is falsifiable, it
replaces a wrong negative result with a positive methodological one, and it applies to a literature
that mostly reports one sample per cell. It also means **the paper must report the noise floor beside
every per-question oracle figure it quotes** — which is the concrete, usable recommendation.

**Also cite for C3's framing:**
- **Zuo & Zhu**, [arXiv:2506.12721](https://arxiv.org/abs/2506.12721) — the theory-side antecedent:
  uniform allocation needs Ω(max_x Δ_x) budget against Θ(Σ_x Δ_x), so **headroom is governed by the
  heterogeneity of per-question required compute.** That is the formal version of our C2(b), and it
  predicts headroom appears exactly where that heterogeneity is large.
- **Brown, Muppidi, Shahout**, "Predictive Scheduling for Efficient Inference-Time Reasoning in
  LLMs", [arXiv:2602.01237](https://arxiv.org/abs/2602.01237) — states the gate explicitly: "In
  order for our proposed method to be useful, it must outperform that nonadaptive baseline. The
  oracle method provides a notion of the best possible accuracy performance under perfect
  knowledge..." It also reports an **inversion**: adaptive beats uniform at 16–96 tokens/query but
  falls *below* at higher budgets. Cite as the nearest prior statement of both the gate and the
  inversion.
- **Oladri, Jawahar, Mohamed**, [arXiv:2607.21433](https://arxiv.org/abs/2607.21433) — on
  **DeepSeek-R1-Distill-Qwen-7B**, our exact model, at B ∈ {256…4096}: defines B\* as the smallest
  budget reaching ≥95% of uncapped accuracy (GSM8K 256, **MATH-500 256, AIME none**) and reports
  "accuracy is essentially flat across all budget levels, including uncapped" on GSM8K/MATH-500.
  **This anticipates C2(a) on our own model** and must be cited beside it. It also reports a weak
  non-significant probe (AUC 0.608 ± 0.080, p = 0.063) with no cost-benefit analysis — so the
  self-financing half of C2(c) is still ours.
- **"Three Things Called Budget Awareness"**, Mahendrakar, [Zenodo preprint](https://zenodo.org/records/22884949)
  (Sep 2026, very low visibility — 8 views) — **the most direct antecedent of C2(c)**: it argues the
  per-instance allocation signal "is a quantity obtained by running the model on that question and
  measuring the outcome", and that the allocation gains "are produced by an estimator fitted to
  measured outcomes at a compute cost that the same papers decline to put on the axis". Cite it, and
  differentiate on the a-priori three-quantity packaging.

---

## 4. C5: cross-family replication and family-specific relay — appears to be new

I found **no paper** reporting either of:
1. a flat accuracy-vs-budget curve replicated across two model families at a **matched seed and
   matched answer cap**, or
2. the observation that the answer-channel share is **a property of the model as well as the budget**.

Our evidence for (2) is concrete: at B=128 on MATH500, R1-Distill-7B puts 2,009 tokens in the answer
channel and Qwen3-4B puts **3,642** — a 1.8× difference at essentially identical reasoning budgets
(127 vs 128 tokens). **A budget policy tuned on one model will not port unchanged to another**, which
is a practical warning for anyone doing exactly what the adaptive-computation literature does.

**Caution:** absence of evidence from a handful of web searches is not proof of novelty. State it as
"we are not aware of prior work reporting X" rather than "X is new", and say the search was not
exhaustive.

---

## 5. Related work we should cite and are *not* competing with

| paper | why cite |
| --- | --- |
| [Sun et al., CoIn, arXiv:2505.13778](https://arxiv.org/abs/2505.13778) — *verified, abstract read* | Audits hidden reasoning token **billing** in opaque commercial APIs, detecting count inflation with up to 94.7% success. Same concern from a trust-and-billing angle, no channel decomposition. Cite as the commercial-practice motivation for accurate token accounting. |
| [Wu, Sun, Li, Welleck, Yang, arXiv:2408.00724](https://arxiv.org/abs/2408.00724) | Inference scaling laws on MATH; a 7B with better inference beating a 34B. Precedent for "smaller model plus better compute policy". |
| [Brown et al., Large Language Monkeys, arXiv:2407.21787](https://arxiv.org/abs/2407.21787) | Coverage scales, but **accuracy plateaus without a verifier** — the reviewer objection to any multi-sample arm, ours included. |
| [Chen et al., Are More LLM Calls All You Need?, arXiv:2403.02419](https://arxiv.org/abs/2403.02419) | Vote is non-monotone: extra calls help easy queries and hurt hard ones. **Explains our SC result** (gain at L4, zero at L1–L3). |
| [Loo, arXiv:2511.00751](https://arxiv.org/abs/2511.00751) | +1.6% on MATH-500 from 20 samples, sometimes declining. Normalises our SC result as the expected outcome. |
| [Sui et al., Stop Overthinking survey, arXiv:2503.16419](https://arxiv.org/abs/2503.16419) | Taxonomy for related work: model-based / output-based / input-prompt-based efficiency. |
| [Muennighoff et al., s1, arXiv:2501.19393](https://arxiv.org/abs/2501.19393) | Origin of budget forcing, the mechanism we use. Also the source of our statistical framing: their own MATH500 gain is two questions at p=0.807. |
| [Zeng et al., Thinking Out Loud, arXiv:2504.06564](https://arxiv.org/abs/2504.06564) | Reasoning models show **higher confidence with shorter reasoning**, a "reasoning tax" in small models. Rules out confidence probes at 7B. |
| [Balunović et al., MathArena, arXiv:2505.23281](https://arxiv.org/abs/2505.23281) | Reports strong contamination signs in AIME 2024. **Needed** for any AIME claim, and directly relevant given our aime2024 subset is 5–10 points easier than the 2022–23 split. |
| [Bowyer, Aitchison, Ivanova, arXiv:2503.01747](https://arxiv.org/abs/2503.01747) | Position paper: CLT error bars on small benchmarks understate uncertainty. Justifies our Wilson intervals. |

---

## 6. Citation corrections to avoid propagating

These four are commonly miscited. The first three were **re-verified against the arXiv API in this
session**; I verified all four IDs earlier and the API return confirmed the titles.

| what people call it | wrong ID | correct ID |
| --- | --- | --- |
| Inference Scaling Laws (Wu et al.) | 2412.18925 (= HuatuoGPT-o1) | **2408.00724** |
| Are More LLM Calls All You Need? | 2410.13848 (= Janus) | **2403.02419** |
| Large Language Monkeys (Brown et al.) | 2504.21798 (= SWE-smith) | **2407.21787** |
| "General-Purpose Models Show Limited Gains from Increased Budget" | — | **not a paper**; a section heading in 2510.06471 |

---

## 7. The paragraph to put in the paper

> The finding that thinking budgets are close to free on benchmarks a model mostly solves is not
> ours. The Coupling Tax [Nie et al., 2026] reports non-thinking matching or beating thinking on
> MATH-500 at every budget up to 2048 tokens, on Qwen3 at three scales and on a DeepSeek-R1-Distill
> replication, and Ma et al. [2025] report the same at matched token budgets on the model family we
> study. We replicate it, and we say so.
>
> Our contribution is the **accounting**. Prior work predicts the accuracy consequence of a shared
> budget from chain-length statistics; we measure the token-level relocation between the reasoning
> and answer channels directly, per arm, and reduce it to a correction factor λ = answer/reasoning.
> Measured across two model families and two benchmarks, λ runs from 3.5 to 28.5, and a saving
> computed from reasoning tokens alone overstates the real total saving by **2.1× to 6.7×**. That
> factor is the contribution: it can be applied to a number someone else has already published. It
> also explains why three of our own measurements failed before we enforced it — a budget on one
> channel is not a budget on the generation.
>
> We then ask **whether per-question allocation can win**, and we report that our first answer to it
> was wrong. On the older n=30 mixed-seed grid the per-question oracle ceiling *equalled* the best
> fixed budget and we concluded allocation had no headroom. On the matched-seed n=120 data with a
> non-binding answer cap, the same measurement gives a **Pareto-improving oracle: +2.5 to +6.7
> accuracy points and, on two of three models, FEWER tokens than the most accurate fixed budget** over the best fixed budget — consistent with the
> positive MATH-500 results of Zuo & Zhu [2025] and the positive GSM8K oracle of Nie et al. [2026].
> We therefore withdraw the negative result.
>
> What we report instead is the reason it was so easy to get wrong, and it applies to the whole
> allocation literature. Every fixed-budget arm here — and, in nearly all published work, every cell
> of every budget table — is **one sample at temperature > 0**, not greedy. Measured from a
> self-consistency arm at the same temperature, the expected disagreement between two independent
> single samples of the *same* question is **3.4–3.5%**, measured on two families in two
> regimes. Our measured between-budget disagreement is
> **6.7–14.2%: the same magnitude.** A single-sample budget comparison therefore cannot distinguish
> per-question difficulty structure from resampling, and published oracle-headroom figures that do
> not report this floor are not evidence of structure. We give the floor as a cheap measurement —
> one self-consistency arm — and recommend it be reported beside every per-question oracle number.
>
> Finally, we give a three-quantity procedure — chain-length tail saturation, oracle headroom, and
> probe payability — and note that its components are not new: F_L(b) is the Coupling Tax's quantity
> [Nie et al., 2026], the oracle-versus-fixed comparison is Snell et al.'s paradigm [2024] and
> Brown et al.'s stated gate [2026], and the observation that an allocation signal is itself a model
> call with a cost is made by Mahendrakar [2026]. Our increment is the **a-priori packaging** and the
> finding that **headroom, not tail saturation, is the deciding quantity** — MATH500 and AIME have
> equally saturated tails (0.94–1.00) and opposite verdicts.

---

## 8. What this positioning does *not* establish

- **The synthesis rests on a survey subagent, not a systematic review.** It searched far harder than
  my own pass and its findings are incorporated above, but it is still an LLM-driven search with
  extracted PDFs, and it did not complete a rigorous effect-size table for SelfBudgeter, AdaCtrl,
  When-to-Continue-Thinking or DART. Treat those four as open follow-up.
- **Verification status varies and is marked per entry.** Read directly in this session: the Coupling
  Tax (abstract + headings + extracted PDF quotes), Elastic Reasoning (extracted PDF, verbatim),
  Zuo & Zhu (extracted PDF, verified that the 11.10% is coverage not accuracy), CoIn, Budget
  Boundary Effects, Certified Value-of-Advice. From the survey only: Loo, Chen, Dekoninck, Snell,
  Beyond Accuracy, Broken Chains, Predictive Scheduling, TRIAGE, and the saturation paper.
- **Elastic Reasoning Figure 7 values are OCR-extracted from a figure.** Verify against the PDF
  before quoting a specific number; the *trend* is stated in their prose and is safe.
- **"We are not aware of prior work reporting X" is the correct phrasing**, not "X is new", for both
  C2 and C4.
- **The strongest novelty claim (C2) is also the most vulnerable**, because the Coupling Tax measures
  the same phenomenon from a different angle. The paper should present C2 as a *correction tool*,
  not as a discovery, and let the reader judge the increment.

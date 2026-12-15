# How to Set the Budget: A Recommendation

> ## ⚠️ Status: HISTORICAL — one of its two decision rules was refuted
>
> **Read [`HEADROOM_CORRECTION.md`](../findings/headroom_correction.md) before using anything below.** This
> document recommends deciding by two quantities, and the second one is wrong as stated:
>
> | this document says | what measurement showed |
> | --- | --- |
> | "if the ceiling equals the best fixed accuracy, no estimator can help" | **The ceiling does NOT equal it.** At matched seed and a non-binding cap, a per-question oracle is a **Pareto improvement**: +2.5 to +6.7 accuracy points, and on two of three models *fewer* tokens than the most accurate fixed budget. The old "+0.0" came from an n=30 grid with a binding answer cap. |
> | "compute the oracle headroom" | Still the right first step — but the headroom is small and must be compared against the **3.4–3.5% single-sample noise floor** before it is read as structure. |
>
> **What survives:** the chain-length-tail check, the power analysis, and the finding that a larger
> context made AIME *worse*. **What does not:** the conclusion that allocation can be dismissed
> outright. Current position: [`README.md`](../README.md) and
> [`WHAT_TO_BUILD.md`](../findings/what_to_build.md).
>
> Kept because the refutation is part of the result, and because the "compute the headroom first"
> advice in it is what led us to discover the ceiling was not where we thought.

*Answers the question "what mechanism should choose the per-question budget?" using this project's
measurements rather than intuition. Every number below is from `results/`; the scripts that
produce them are named so each can be re-run.*

---

## The short answer

> **Novelty warning, updated after a literature check.** The flat accuracy-vs-budget curve on
> MATH-500 is **already published**, including on an R1-Distill model - see the Coupling Tax
> section below. Treat it as a replication, not a discovery. What is ours is the token-level
> relocation measurement (answer share 9% to 94%) and the three-times-reproduced observation that
> a coupled budget corrupts evaluation.

**Do not build a difficulty estimator. Measure the accuracy-vs-budget curve once, pick the cheapest
budget that holds, and use it for every question.**

Three independent lines of evidence in this project converge on that, and each one closes off a
different alternative design.

| candidate design | verdict | evidence |
| --- | --- | --- |
| per-question budget from a probe | **no** | no probe budget is both non-saturating and reusable; allocation-only is worse on both axes |
| small model as a router | **no** | its probe costs more than the saving it could unlock |
| early stopping on a live signal | **no** | the signal fires on mostly-correct answers; P(correct \| fired) is 50–90% |
| cost-based escalation | **only if the set is hard enough** | needs a signal that predicts *escalation gains*, not confidence |
| **one fixed budget, chosen by measurement** | **yes** | accuracy is flat across a 2.4× cost range on MATH500 |

---

## Why each alternative fails, with the specific measurement

### 1. A probe cannot both see difficulty and be cheap

The estimator needs a rollout to measure, and the rollout is the cost. Measured: at a probe budget
of 4096 the probe was never reusable (every allocation was below it), so the arm paid double and
measured a fixed ~4,096-token generate. At 1024, **28 of 30 probes saturated at the ceiling**, so
the allocator assigned the same budget to 29 of 30 questions and the allocation carried no
information. There is no probe budget that satisfies both constraints.

The allocation-only ablation, at the one setting where the accounting is honest, is **worse on both
axes than the fixed budget it would replace**: 76.7% at 1,636 tokens against B=1024's 80.0% at
1,510.

### 2. A small-model router cannot pay for itself

This was the most promising of the alternatives and the arithmetic kills it. Using measured
throughput on this machine (1.5B at 213 tok/s, 7B at 67.4 tok/s, `scripts/probe_payoff.py`) and the
oracle headroom from `scripts/oracle_budget.py`:

| benchmark | oracle saving | wall-clock saved | break-even 1.5B probe | typical probe | verdict |
| --- | --- | --- | --- | --- | --- |
| MATH500 | 2,243 → 1,809 tok | 6.4 s | **1,372 tokens** | ~1,600 | **not payable** |
| AIME | 8,752 → 8,782 tok | −0.4 s | **nothing to pay with** | ~1,600 | **net loss** |

The 1.5B is 3.2× faster, which is not enough: the oracle saving is only 434 big-model tokens on
MATH500, so the probe must finish in under 1,372 of its own tokens, and a real probe on a hard
question does not.

**And there is a hardware constraint an API-style analysis misses.** Both models share one GPU.
Serving them concurrently is not possible — the 7B leaves ~7 GB of RAM free against the 1.5B's
~6.2 GB need — and evicting the solver to run a probe costs 20–30 s of reload against savings of
seconds. On a single-GPU deployment a router is not merely marginal, it is structurally
unavailable.

### 3. Early stopping on a live signal fires on the wrong questions

This one is subtle and worth stating precisely, because the signal is **real**. Answer length
separates outcomes strongly (`scripts/prefix_signal.py`):

| arm | correct | wrong | AUC | permutation p |
| --- | --- | --- | --- | --- |
| MATH500 B=768 | 968 | 6,194 | 0.136 | 0.035 |
| AIME B=2048 | 3,702 | 9,670 | 0.160 | **0.0011** |
| AIME B=1024 | 4,982 | 10,872 | 0.213 | 0.0078 |

But a separating statistic is not a policy. Evaluating "stop once the answer channel exceeds T"
against recorded generations (`scripts/stop_rule_bound.py`) shows why:

| stop at | tokens saved | accuracy lost | **P(correct \| the rule fired)** |
| --- | --- | --- | --- |
| 3,949 | 19.9% | −3.3 pt | 50% |
| 1,554 | 34.8% | −10.0 pt | 60% |
| 641 | 47.1% | −26.7 pt | 73% |
| 126 | 61.3% | −86.7 pt | 90% |

**The rule fires on questions that are mostly correct.** The only lossless threshold saves 14.7%
while firing on one question out of thirty.

The condition a stopping rule must satisfy is that `P(correct | it fires)` be low. Measured on
MATH500 it is 50–90%. On AIME at B=2048 there is a genuine lossless region — stopping above 10,286
tokens saves 7.4% across 9 of 30 questions with no accuracy change — because a 50%-correct arm has
real failures among its long generations. **So early stopping is viable only where the model
already fails often, which is the opposite of the regime where you would want to save compute.**

### What survives

One fixed budget, chosen by measuring the curve. On MATH500 that budget is **256 tokens**:

| budget | accuracy | tok/query | vs unbudgeted |
| --- | --- | --- | --- |
| 256 | 83.3% | **1,264** | **−64%** |
| 384 | 83.3% | 1,764 | −50% |
| 768 | 90.0% | 2,243 | −37% |
| unbudgeted | 80.0% | 3,559 | — |

No break-even point appears anywhere in the tested range (128–1024), so the choice is "the cheapest
budget that does not lose accuracy", and that is measurable in a single sweep rather than
predicted.

---

## The honest caveats, which change the recommendation

**1. The right budget is benchmark-specific and must be re-measured per set.** AIME needs ~11,164
reasoning tokens per query against MATH500's 2,251. The same 1,024 budget that costs MATH500
nothing costs AIME about 7 points. A fixed budget is not a portable constant; it is a property of
the (model, item set) pair.

**2. Selection by accuracy alone is too coarse at n=30.** The MATH500 budgets span 80–90% with
about 6.8 points of standard error, so B=256 (83.3%) and B=768 (90.0%) are **not distinguishable**,
and choosing between them on accuracy would be choosing on noise. The defensible rule is: **pick
the cheapest budget whose accuracy is not significantly below the best.** On this data that is 256.

**3. If the item set is hard, the calculus inverts.** `scripts/oracle_budget.py`:

| benchmark | accuracy ceiling | best fixed | oracle cost | best fixed cost |
| --- | --- | --- | --- | --- |
| MATH500 | 90.0% | 90.0% (**+0.0**) | 1,809 | 2,243 (**−19.3%**) |
| AIME 2024 | 63.3% | 50.0% (**+13.3**) | 8,782 | 8,752 (**−0.3%**) |

On MATH500 allocation is a pure cost play with **zero** accuracy upside. On AIME it is a pure
accuracy play — up to 13.3 points — with **zero** cost saving, because 11 of 30 questions fail at
every budget and are charged the maximum. Allocation is never both.

So the recommendation is conditional, and the condition is measurable before building anything:
**compute the oracle headroom.** If the ceiling equals the best fixed accuracy, allocation cannot
help and you are done. If the ceiling is materially higher, there is something to chase, and on
AIME the chase is worth up to 13.3 points — but it needs a signal that predicts *escalation gains*,
which is a harder target than confidence and is **not demonstrated in this project**.

**4. The AIME ceiling rests on four questions.** 63.3% against 50.0% is 4 extra questions out of 30.
It is the strongest argument for continuing to work on hard sets, and it is far too small a base to
build a method on.

---

## The sample size is the binding limitation, not the idea

A power check (`scripts/power_check.py`; Wilson intervals, because CLT intervals understate
uncertainty at small n per Bowyer et al. [arXiv:2503.01747](https://arxiv.org/abs/2503.01747)) shows
that **no 30-question comparison in this project reaches significance**:

| comparison | difference | responsible questions | unpaired p |
| --- | --- | --- | --- |
| MATH500 B=256 vs unbudgeted | +3.3 pp | 1 | 0.739 |
| MATH500 B=768 vs unbudgeted | +10.0 pp | 3 | **0.278** |
| Q6_K vs Q4_K_M, unbudgeted | +10.0 pp | 3 | **0.278** |
| AIME B=1024 vs unbudgeted | −8.3 pp | 5 | 0.454 |

**A 10-point effect on 30 questions is three questions.** This does not weaken the negative
findings — a flat curve is what *absence* of a detectable difference looks like — but it makes every
*positive* claim provisional:

| claim | status |
| --- | --- |
| the thinking cap is strictly respected (0/30 exceed) | **solid**, mechanical and binary |
| the answer-cap artifact is real | **solid**, binary |
| answer-token share rises 9% → 94% | **solid**, a within-arm measurement needing no between-arm test |
| accuracy is flat across the budget grid | **supported by absence** — which is what flat means |
| Q6_K is more accurate than Q4_K_M | **not significant** (p = 0.278) |
| AIME budgets cost accuracy | **not significant** (p = 0.454) |
| per-level differences (L4/L5) | **not significant**, six questions per level |

**A framing device worth borrowing.** s1-32B reports MATH500 93.0 with budget forcing against 92.6
without, on 500 questions — **two questions, p = 0.807**. Their AIME24 50.0 → 56.7 is also two
questions, p = 0.605. So the canonical budget-forcing paper demonstrates budget forcing through
*Control* and *Scaling slope*, not through a significant accuracy gain, and reports a budget curve
rather than a single comparison. That is the same claim shape available here, and it is a defensible
one.

## The literature, and what it does to our novelty position

Two anchors a reviewer will expect, plus one paper that **substantially overlaps this project and
must be cited as prior work**.

### The flat curve is already published — we replicated it

**The Coupling Tax: How Shared Token Budgets Undermine Visible Chain-of-Thought Under Fixed Output
Limits** ([Nie et al., arXiv:2605.07686](https://arxiv.org/abs/2605.07686), May 2026) identifies our
central observation and names it. When reasoning traces and the final answer share one output-token
budget, long traces crowd out the answer they support. Across GSM8K, MATH-500 and five BIG-Bench
Hard tasks with Qwen3 at three scales — **plus a DeepSeek-R1-Distill-Llama-8B replication** — they
find non-thinking mode matches or beats thinking mode on GSM8K and MATH-500 at every budget up to
2048 tokens, with harder tasks shifting the crossover later.

**That is our flat MATH500 curve, published first, including on an R1-Distill model.** We cannot
claim it as a discovery. What we add is a measurement they do not report: the **quantitative
relocation** — answer-token share of output rising from 9% to 94% as the thinking budget tightens,
with reasoning falling monotonically while the total does not. That is the coupling tax
characterised token-by-token on a 7B distill, and it is a real increment rather than a restatement.

They also report the mitigation we have not tried: **split-budget generation**, decoupling the
reasoning and answer budgets. Their numbers on full MATH-500 are IRIS 74.0%, a strengthened
extraction variant 78.8%, and a fixed non-oracle SC+IRIS gate 83.6%. Their framing sentence is ours:
*"test-time reasoning should be evaluated as a budget-allocation problem, not only as a question of
whether longer traces are available."*

**This is the single most useful pointer the survey produced**, and it is the recommended next
experiment (see below).

### Why self-consistency gained only at Level 1

Two papers explain our SC@N=4 result — 3.3 points for 5.1× compute, entirely at the easiest level:

- **Self-Consistency Is Losing Its Edge** ([Loo, arXiv:2511.00751](https://arxiv.org/abs/2511.00751)) reports +1.6% on MATH-500 from 20 samples with cost scaling linearly, plateauing early and sometimes *declining* at high sample counts.
- **Are More LLM Calls All You Need?** ([Chen et al., arXiv:2403.02419](https://arxiv.org/abs/2403.02419)) explains the mechanism: Vote and Filter-Vote are **non-monotone** in the number of calls, because more calls help *easy* queries and hurt *hard* ones — producing an inverted-U on a task that mixes both.

**Our level breakdown is a clean instance of that prediction**, and it means the SC result should be
reported as a function of difficulty bin rather than in aggregate. Our aggregate 3.3 points hides
that all of it is at L1 and that L4/L5 gain nothing.

### The compute-optimal paper does not count its own probe

**Scaling LLM Test-Time Compute Optimally** ([Snell et al., arXiv:2408.03314](https://arxiv.org/abs/2408.03314), ICLR 2025) is the standard reference for difficulty-conditioned allocation. Its difficulty bins are the model's **pass@1 rate estimated from 2048 samples per question**, and the authors state that this "assumes oracle access to a ground-truth correctness checking function" and that "our experiments do not account for this cost largely for simplicity." Their reported gain is roughly 4× less compute (16 vs 64 generations), and they describe compute-optimal as only "nearly" outperforming best-of-N, with benefits diminishing under *predicted* (non-oracle) difficulty in the high-budget regime.

**Their probe costs 2048 samples per question — orders of magnitude more than the entire generation
budget at our 128–1024 token scale.** This lets us make the probe-cost objection with a citation
instead of asserting it, which is a stronger position than the one we had.

### Citation corrections, all verified against the arXiv API

Four commonly-miscited IDs. Verified by querying the arXiv API directly, not taken on trust:

| paper | commonly miscited as | correct |
| --- | --- | --- |
| Inference Scaling Laws (Wu, Sun, Li, Welleck, Yang) | 2412.18925 (= HuatuoGPT-o1) | **2408.00724** |
| Are More LLM Calls All You Need? | 2410.13848 (= Janus) | **2403.02419** |
| Large Language Monkeys (Brown et al.) | 2504.21798 (= SWE-smith) | **2407.21787** |
| "General-Purpose Models Show Limited Gains from Increased Budget" | — | **not a paper**; a section heading inside the MT paper [2510.06471](https://arxiv.org/abs/2510.06471) |

### What the survey says about our novelty, and it is unusually specific

The survey's own conclusion: it could **not find any paper whose headline negative result is
"adaptive per-question thinking-token allocation does not beat a uniform fixed thinking-token budget
at matched average cost."** The nearest work is the Coupling Tax, Mirage of Test-Time Scaling, the
self-consistency results, and the non-monotone Vote paper. On that basis **this experiment may be
the first clean matched-compute test of that specific claim at 7B scale** — which is a stronger and
more defensible position than "adaptive allocation did not work".

It also could not find **any** published method that uses a substantially smaller model's difficulty
estimate to set a larger model's per-question thinking-token budget. DiffAdapt
([arXiv:2510.19669](https://arxiv.org/abs/2510.19669)) probes the *served* model's own hidden state;
UAB ([arXiv:2605.26849](https://arxiv.org/abs/2605.26849)) uses the served model's own log-probs;
SelfBudgeter, L1 and DART train the budget in. rBridge
([arXiv:2509.21013](https://arxiv.org/abs/2509.21013)) is transfer evidence at *dataset-ranking*
level only. **The smaller-model-per-question-transfer question is open** — which is what makes the
router idea an opportunity rather than a settled dead end, and is also why our cost calculation
matters: it is the argument that the opportunity is not worth taking on this hardware.

### The strongest published support for the model family, and a warning

**Reasoning Models Can Be Effective Without Thinking** ([Ma et al., arXiv:2504.09858](https://arxiv.org/abs/2504.09858))
runs **NoThinking on DeepSeek-R1-Distill-Qwen — our family** — and, controlling for tokens, finds
NoThinking **beats** Thinking: 51.3 against 28.9 on AMC23 at 700 tokens. That is the most direct
published precedent for our answer-channel finding.

The counterweight is **Thinking Out Loud** ([Zeng et al., arXiv:2504.06564](https://arxiv.org/abs/2504.06564)):
reasoning models have a *diminished* awareness of their own knowledge boundaries and express **higher
confidence with shorter reasoning**, with a "reasoning tax" specifically **in small-scale models**.
At 7B that rules out confidence-based probes on its own.

### Do not conflate our result with "Thinking Hard, Not Smart"

**Thinking Hard, Not Smart** ([Fan et al., arXiv:2608.07968](https://arxiv.org/abs/2608.07968), Aug
2026) shows models **cannot self-ration** a shared budget across questions: they default to greedy
sequential solving, prioritise presentation order, and ignore point value. That is a statement about
*self*-allocation. Ours tests whether an *external* per-question policy can do better. The
distinction belongs in the introduction, or this project looks redundant with an August 2026 paper.

### And the two papers that explain why our signal failed

**DiffAdapt** reports a **U-shaped entropy pattern** across reasoning traces — high entropy on *easy*
problems despite high accuracy, low on medium, high on hard, with a 22–25% entropy drop from easy to
medium. That is the mechanism behind our permutation-test failure: **in the regime where our model
sits, entropy and log-prob are uninformative or inverted**, which is also why UAB's log-prob signal
works mainly "in low-resource settings". Combined with our own p = 0.16–0.92 result this becomes a
claim rather than a failure: *on benchmarks a strong model mostly solves, the popular cheap
difficulty signals do not work, and there is a published reason why.*

**When More is Less** ([Wu et al., arXiv:2502.07266](https://arxiv.org/abs/2502.07266)) supplies the
theory for a flat region: the optimal CoT length **increases with task difficulty but decreases with
model capability**. A capable model on an easy set therefore has a *short* optimal length, and a flat
accuracy curve from 128 tokens upward is the predicted shape rather than an anomaly.

### The baseline list a reviewer will demand

Matched-compute comparison is now an explicit published norm — **How Inference Compute Shapes
Frontier LLM Evaluation** ([McFadyen et al., arXiv:2606.17930](https://arxiv.org/abs/2606.17930))
states that evaluations should "compare model generations over a large shared compute range at
matched budgets". The controls that follow:

- **uniform fixed budget at the same average token cost** — non-negotiable, and it is the baseline
  Snell, UAB and the fair-alignment protocol all use
- **unbudgeted / NoThinking** — with token control, not a naive "no cap"
- **oracle per-question budget** as the upper bound; if the oracle barely beats uniform, the adaptive
  claim is dead, and reviewers ask this first
- **random budget drawn from the same distribution as the policy** — isolates the value of the probe
  from the value of the budget distribution
- **best-of-N / self-consistency at matched compute**, since the Mirage paper argues parallel
  thinking is the better use of the same budget
- **decontamination on MATH500 and AIME** — MathArena
  ([arXiv:2505.23281](https://arxiv.org/abs/2505.23281)) reports "strong signs of contamination in
  AIME 2024", which bears directly on our 50% AIME reading
- **the thinking interface stated explicitly** — GGUF quantization, chat template, the tokenizer
  used to *count* thinking tokens, and `</think>` stop-string handling. The Coupling Tax paper
  replicated on an R1 distill specifically "under a different thinking interface", so the interface
  is a material variable, not a detail

### s1 and budget forcing

**s1: Simple test-time scaling** ([Muennighoff et al., EMNLP 2025](https://aclanthology.org/2025.emnlp-main.1025/), [arXiv:2501.19393](https://arxiv.org/abs/2501.19393)) is the origin of *budget forcing* — appending `Wait` to extend, forcing `</think>` to stop early. That is the mechanism used here and the canonical citation for it. Two details matter: s1's headline use is **scaling up**, not capping down; and they frame no break-even point at all — their reported failure is flattening and repetitive loops at the *top* end, where our flat region at the *bottom* is the mirror image and is unaddressed by them.

> **Provenance.** The Coupling Tax abstract was fetched directly. s1 and Snell were read in full by
> the survey subagent, and the four citation corrections above were re-verified against the arXiv API
> in this session. The remaining papers are verified at abstract level only — check the bodies before
> citing specific figures, particularly the Mirage paper's 20% parallel-thinking number and the
> RouteLLM "85% cost reduction" figure, which the survey could not find in the abstract.

---

### The split-budget idea applies to AIME, not MATH500 — and that is measurable in advance

Before spending hours on a split-budget arm, `scripts/coupling_binding.py` checks whether the shared
output budget actually **binds**. The coupling tax is a competition for one limit; if the limit is
never approached, there is nothing to decouple.

| arm | mean total tokens | % of the 16k ceiling | generations hitting it |
| --- | --- | --- | --- |
| MATH500, all budgeted arms | 1,264 – 2,372 | **8 – 14%** | **0 – 1 of 30** |
| MATH500, unbudgeted | 3,559 | 22% | 3 of 30 |
| AIME, unbudgeted | 10,983 | **67%** | **21 of 60** |
| AIME, B=1024 | 9,554 | 58% | 6 of 30 |

**The shared budget binds on AIME and does not on MATH500.** That distinction changes what our
headline measurement means: the answer channel grows as the thinking budget tightens in *both*
cases, but on MATH500 the cause is the budget **forcing `</think>` closed early**, not the answer
competing with the trace for room. Same visible symptom, different mechanism. The Coupling Tax names
the competition; our MATH500 result is the forcing.

Two consequences, both recorded **before** running anything:

1. **MATH500 should not get a split-budget arm.** It has nothing to decouple.
2. **AIME should**, and a 32k window is the closest available approximation — and it is also the
   published evaluation's own setting for this model, so it makes our AIME number comparable to the
   published 55.5 for the first time.

### Precision and budget: the n=30 gradient does not survive n=120

At n=30 the precision × budget grid suggested the two were not independent — Q4_K_M appeared to need
B=768 for its best accuracy while Q6_K reached the same at B=128. **At n=120 that mostly disappears.**
`scripts/precision_budget_matrix.py`, both precisions, same seed, so the comparison is paired:

| budget | Q4_K_M (n=120) | Q6_K (n=120) | delta |
| --- | --- | --- | --- |
| 128 | 84.0% @ 2,122 | 84.7% @ 1,928 | **+0.7** |
| 256 | 83.3% @ 1,784 | 82.7% @ 1,718 | **−0.7** |
| 512 | 85.3% @ 2,274 | 86.0% @ 2,073 | **+0.7** |
| unbudgeted | 84.7% @ 3,414 | 90.0% @ 3,195 | +5.3 |

**At the low budgets the two precisions are within a point of each other** — the n=30 gradient was
sample noise. The one place precision still separates cleanly is unbudgeted (84.7% vs 90.0%, p =
0.165, not significant but consistent in direction).

The honest summary of precision is therefore much smaller than the n=30 table implied: **about +5
points on the unbudgeted arm, and nothing measurable at the low budgets.** The n=30 version of this
table is retained below only as a record of how misleading 30 questions can be.

<details>
<summary>The n=30 version, superseded</summary>

| budget | Q4_K_M | Q6_K | delta |
| --- | --- | --- | --- |
| 128 | 80.0% @ 2,020 | 90.0% @ 1,745 | +10.0 |
| 256 | 83.3% @ 1,264 | 86.7% @ 1,337 | +3.3 |
| 384 | 83.3% @ 1,764 | 90.0% @ 1,843 | +6.7 |
| 512 | 83.3% @ 2,229 | 86.7% @ 1,689 | +3.3 |
| 768 | 90.0% @ 2,243 | — | |
| 1024 | 80.0% @ 1,510\* | 80.0% @ 1,802 | +0.0 |
| 2048 | 80.0% @ 1,903\* | 83.3% @ 2,383 | +3.3 |
| 4096 | 80.0% @ 2,372\* | 86.7% @ 2,569 | +6.7 |
| unbudgeted | 80.0% @ 3,559\* | 90.0% @ 2,836 | +10.0 |

\* answer cap differed from 40000, so those token counts are not comparable.

</details>

### A larger context window makes AIME *worse*

The 32k run was meant to test whether the window was AIME's binding constraint — the coupling check
showed the shared budget was used at 67% with 21 of 60 generations hitting the 16k ceiling outright.
It was, and removing the constraint did not help:

| AIME 2024, same 30 questions | accuracy | tok/query | hit the ceiling |
| --- | --- | --- | --- |
| 16,384 context | **50.0%** | 10,801 | 10 / 30 |
| 32,768 context | **43.3%** | **13,089** | 1 / 30 |

Paired by question: 32k **fixed 3 and broke 5**, a net **−2 questions**.

**Doubling the window cut truncation from 10 generations to 1 and made accuracy worse while spending
21% more tokens.** So the ceiling was not what was costing AIME accuracy — the model given more room
simply generates more reasoning, and the extra reasoning does not help. This is the overthinking
pattern in its clearest form: more compute, less accuracy, and the failure is not a truncation
artifact because there is almost no truncation left.

That also removes the last mechanistic explanation I had offered for AIME. The 16k window was a real
constraint on the number of *completed* generations, but it was not the constraint on *accuracy*.

## Recommended design, concretely

1. **Sweep the budget once** on the target (model, item set): `scripts/budget_floor.py`, which now
   defaults to a non-binding answer cap for the reason below.
2. **Choose the cheapest budget not significantly below the best accuracy**, using the paired
   per-question comparison rather than the aggregate. On MATH500 that is 256 tokens.
3. **Report the oracle headroom** (`scripts/oracle_budget.py`) as the justification for stopping
   there. If the ceiling equals the best fixed accuracy, no estimator can help and that is a
   result, not a gap.
4. **Only escalate to a signal-driven method if the headroom is large**, and then target
   escalation gains rather than confidence — and budget the whole generation, not just the thinking
   channel.
5. **Re-measure per item set.** The budget is a property of the pair, not a universal constant.

### The next experiment, and it is not an estimator

The Coupling Tax paper's mitigation is **split-budget generation** — an explicit reasoning budget
and a separate answer budget, instead of one shared output limit. That is the one intervention with
published evidence behind it that this project has not tried, and it is cheap: it needs the
`--ctx` override and a decoupled answer cap, both of which now exist.

It is also the honest response to our own result. We measured the relocation and then concluded
"stop allocating"; the paper that named the mechanism says the fix is to **stop budgeting them
together**. Our `--answer-cap` is already half of that design — and getting it *wrong* corrupted
three measurements in this project, which is itself evidence that the coupling is the operative
constraint rather than the thinking budget.

### The one design rule that would have saved this project three failed measurements

**Budget the whole generation, not the thinking channel.** Measured: capping thinking at 1,024 on
AIME cuts the total from 11,164 to 9,557 tokens — a 14% saving where the reasoning channel alone
suggests 91% — because the answer channel grows to absorb the work, rising from 9% to 94% of output.
A policy that caps only the thinking channel is not controlling cost; it is controlling where the
tokens are counted. See [ANSWER_RELOCATION.md](../findings/answer_relocation.md).

This is not merely a design preference: in this project the un-decoupled budget corrupted a
measurement **three separate times** (the first AIME grid, the first floor sweep, and the 1.5B
pilot). Each time the cap silently truncated exactly the runs under test. A coupling that
manufactures plausible wrong numbers is a coupling worth removing.

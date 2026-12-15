# Findings So Far

*Consolidated statement of what has been measured, what it means, and what remains open.
Every number here is from `results/`; the machine-generated tables are in
`results/analysis/SUMMARY.md`.*

---

## 1. The thinking budget can be cut hard at no accuracy cost

| budget | mean tokens/query | accuracy |
| --- | --- | --- |
| unbudgeted | 3,559 | 80.0% |
| 4096 | 2,372 | 80.0% |
| 2048 | 1,903 | 80.0% |
| **1024** | **1,510** | **80.0%** |

**Four configurations, identical accuracy, 2.4× spread in cost.** Unbudgeted generation spends
3,559 tokens per query to reach the same score that 1,510 buys.

This is not an artifact of the parameter being ignored. The cap is strictly respected —
**0 of 30 questions exceed their budget at any setting** — and thinking length scales
monotonically with it (mean reasoning 888 → 1,397 → 1,926 tokens at B = 1024 → 2048 → 4096).

The practical reading: on this task the model reasons substantially more than the problems
require, and a large share of that reasoning can be removed without loss.

## 2. Almost no individual question is affected by the budget

Paired across the grid, since every budget ran the same 30 questions:

| category | questions | share |
| --- | --- | --- |
| correct at every budget | 23 | 77% |
| wrong at every budget | 5 | 17% |
| correct at 1024, wrong at 4096 | 1 | 3% |
| wrong at 1024, correct at 4096 | 1 | 3% |

**Only 2 of 30 change outcome across a 4× budget range.** The 5 permanent failures are wrong at
every setting, and 4 of them are also failed by unbudgeted generation, three of which burn the
full 16,384-token context.

## 3. Self-consistency costs far more than it returns

`SC@N=4` reaches **83.3%** against the 80% a single trace gets, for **5.1× the compute**. The
per-level breakdown shows where the 3.3 points come from:

| level | fixed B=1024 | SC@N=4 | gain | cost |
| --- | --- | --- | --- | --- |
| L1 | 83% | 100% | **+17** | 4.8× |
| L2 | 100% | 83% | **−17** | 6.2× |
| L3 | 100% | 100% | 0 | 4.2× |
| L4 | 67% | 67% | **0** | 5.2× |
| L5 | 50% | 50% | **0** | 5.6× |

**Every point of the aggregate gain is at Level 1. At L4 and L5 — where accuracy is actually
scarce — four traces at 5× the compute change nothing.** Sampling more helps least where help is
needed most.

## 4. A thinking cap moves tokens into the answer channel

`answer_cap` fires on **0%** of unbudgeted runs and **14%** of budgeted runs, rising to **33%** at
the tightest budget. Forcing commitment early does not make the model answer briefly; it keeps
generating in the answer channel. Any claim that budgeting saves compute has to account for this,
because the saving can be partly a relocation.

## 5. Adaptive allocation did not pay off, and the reason is measurable

The adaptive arm ties the cheapest fixed budget on accuracy at **4.8× the cost**. Early stopping
works as designed — it fires on 90% of questions and draws 2.4 traces instead of 4.0, a **40%
reduction** — but adaptive's per-trace cost is 46% higher, because the probe is charged to it and
the allocator sends hard questions to larger budgets. The saving is consumed by the overhead.

Allocation alone is worse on both axes: **76.7% at 1,636 tokens**, against fixed B=1024's 80.0% at
1,510.

Two configurations of that ablation were run and both are rejected as measurements, for different
reasons that together are themselves a finding:

| probe budget | what happened |
| --- | --- |
| 4096 | never reusable — every allocation was below it, so each question generated a second trace and the arm measured a fixed ~4,096-token generate |
| 1024 | 28 of 30 probes saturated at the ceiling, so the allocator assigned the same budget to 29 of 30 questions and the allocation carried no information |

**No probe budget is simultaneously high enough to differentiate questions and low enough to be
reusable.** That is a constraint on the method, not a tuning problem.

## 6. The difficulty signal is not established on MATH500, and the cause is the item set

Permutation tests (20,000 shuffles) give **p = 0.16–0.92** for every feature on every run. The
reason is measurable:

| model | overall | L1–L3 | L4–L5 |
| --- | --- | --- | --- |
| R1-Distill-Qwen-1.5B | 82% | 92% | 69% |
| R1-Distill-Qwen-7B | 80% | **94%** | 58% |

Levels 1–3 are effectively saturated, so there are 2–3 unsolved questions per sample to carry the
entire contrast. A threshold fitted on that is fitting noise — which is exactly what the
calibration step was caught doing, and why it now refuses to endorse a direction the permutation
test has not established.

## 7. Contamination is unlikely on this evidence

A memorised benchmark should measure **at or above** the published score. Ours does not:

| model | published MATH-500 pass@1 | our best single trace | gap |
| --- | --- | --- | --- |
| R1-Distill-Qwen-7B | 92.8 | **80.0** | **−12.8** |
| R1-Distill-Qwen-1.5B | 83.9 | 85.0 | +1.1 |

The 7B falls **12.8 points below** the published number, which is the opposite of what
memorisation predicts. Part of that gap has mundane explanations — a Q3/Q4 GGUF rather than
unquantized weights, a 16,384-token context rather than 32,768, one greedy trace rather than 64
responses averaged — but the direction is unambiguous.

The stronger evidence is the **per-level gradient**: a memorised set should be uniformly correct,
whereas ours runs 94% at Levels 1–3 and 50% at Level 5. Memorisation does not produce a question
that is answered perfectly at low difficulty and failed at high difficulty; genuine reasoning does.

Source: [DeepSeek-R1-Distill-Qwen-7B model card](https://huggingface.co/deepseek-ai/DeepSeek-R1-Distill-Qwen-7B)
(published figures; our local conditions differ as noted above).

## 8. The 16k context window, not the model, is what caps AIME

AIME 2024 is where the picture differs from MATH500:

| | MATH500 | AIME 2024 |
| --- | --- | --- |
| our accuracy | 80.4% (n=358) | **46.7%** (n=30) |
| published | 92.8% | 55.5% |
| gap | −12.4 | −8.8 |
| mean tokens/query | 2,251 | **11,164** |
| **generations cut off at 16k** | **1%** | **11 / 30 (37%)** |

> **A budget-level claim on AIME was made and withdrawn.** An early fixed grid appeared to show
> accuracy collapsing from 46.7% to 6.7% when the thinking budget was capped at 1,024. That was an
> answer-channel truncation artifact, not a budget effect — the run's `--answer-cap` fired on 83%
> of generations. Both affected runs are marked `REJECTED.md` and excluded. See
> [BUDGET_CLIFF.md](../findings/budget_cliff_withdrawn.md). **Whether a thinking budget helps or hurts on AIME is
> currently unknown**; the corrected re-run is in progress. Everything below is measured on the
> unbudgeted arm and does not depend on the withdrawn result.

**Eleven of thirty AIME problems cannot finish reasoning inside the 16,384-token window.** Every
one of them scores wrong by construction — the model never reaches a final answer. Their captured
predictions are intermediate numbers or `None` (`pred=2024` for `gold=197`, `pred=0.0085` for
`gold=104`, `pred=None`), which is what a truncated chain of thought looks like.

AIME needs **11,164 tokens per query against MATH500's 2,251** — five times more. The same window
that is comfortable for MATH500 truncates more than a third of AIME.

**Selection bias has to be stated here.** Among the 19 AIME generations that did finish, accuracy
is 73.7%. That is not an estimate of what the model would score with a larger window, because the
questions that truncate are precisely the hard ones — truncation is correlated with difficulty. So
73.7% is an upper bound, not a prediction. What can be said without bias: the published 55.5% was
measured with a 32,768-token budget, and 37% of our runs were stopped before the model was done.

The conclusion is therefore specific rather than global:

- **On hard item sets the binding constraint is context capacity, not capability.** The model
  wants to reason for far longer than 16k allows.
- **On MATH500 the context limit explains almost nothing** (1% truncation), so the 12.4-point gap
  there has other causes — quantization and single-trace sampling, which the Q6_K run tests.

This is also the strongest argument for the hard item sets being the right place to work: they are
the only sets where the model's reasoning length varies enough that a budget could plausibly bind.
That is a **hypothesis the corrected re-run will test**, not a result — the first attempt to test
it produced the truncation artifact described above.

**The 32k run needs to exceed the soft cap.** Measured VRAM for `r1-distill-7b` with an f16 KV
cache (`scripts/context_budget.py`):

| context | VRAM | |
| --- | --- | --- |
| 8,192 | 9,463 MB | within the 10 GB cap |
| 16,384 | 9,947 MB | within the cap |
| 20,480 | 10,183 MB | over by 187 MB |
| 32,768 | 10,903 MB | over by 903 MB |

Two ways to close the gap are already ruled out by measurement: a **quantized KV cache** corrupts
this model (`q4_0` gives token salad and non-termination, `q8_0` will not load), and the **1.5B**
fits 32k comfortably but cannot solve AIME at all, so it cannot test truncation. The remaining
option is to run 32k at ~10.9 GB — 903 MB over the self-imposed cap but under the 12 GB the card
physically has. **This is now running** (`scripts/rerun_aime_correct_cap.ps1`), and it loads and
generates correctly at 32k; the first verified generation finished at 1,974 answer tokens without
hitting either cap.

## 9. Engineering findings that cost hours and are easy to repeat

1. **A quantized KV cache silently corrupts the R1-Distill 7B.** `q4_0` produces token salad
   (`'222222222222<think> Okay, so so...'`) and non-termination; `q8_0` fails to load on this
   build; `f16` is clean. Fixing it **also doubled the 1.5B's throughput** (121.6 → 213.0 tok/s).
2. **The thinking budget is a server-level flag.** `reasoning_budget`, `thinking_budget`,
   `reasoning_effort` and `chat_template_kwargs.enable_thinking` are all **silently ignored** by
   the chat endpoint, returning HTTP 200 and generating normally. It must be `--reasoning-budget`
   at launch.
3. **`--parallel 1` matters.** Four slots multiply the KV allocation and split the context;
   decode fell from 60 to 22 tok/s.
4. **Do not run two servers.** RAM, not VRAM, is the binding constraint: a 27B model measured
   0.8 GB free system RAM and QwQ-32B was aborted at 1.1 GB.

---

## 10. A label-free difficulty signal, found and then mostly retracted

Correctness is a binary outcome on a benchmark the model mostly gets right, which is a weak
calibration target. A better one should be **continuous** and need **no labels**:
**thinking-length variance across repeated samples of the same question.** A question whose
reasoning trajectory is unstable across samples is one at the model's capability boundary —
exactly where extra compute could matter. The self-consistency runs already hold four independent
traces per question, so testing this cost no new generation.

**First result looked strong.** Length coefficient of variation predicted unsolved questions on
the 7B at **AUC 0.913, permutation p = 0.0003**, and failed on the 1.5B (p = 0.27).

**It was partly an artifact, and the artifact is instructive.** Those runs sample at **B = 2048**,
so a trace that reaches 2048 is **censored** rather than merely long — its true length is unknown
and at least 2048. Censored lengths pile up at the cap, which **deflates** variance:

| model | traces censored at the 2048 cap |
| --- | --- |
| 7B | **25 / 120 (21%)** |
| 1.5B | 0 / 80 (0%) |

So on the 7B the statistic was partly measuring *how far from the cap a question ran*, and the
asymmetry between the two models could have been the censoring difference rather than a real
difference in predictability.

**Re-computed on uncensored traces only:**

| feature | 7B AUC | 7B p | 1.5B AUC | 1.5B p |
| --- | --- | --- | --- | --- |
| length CV, censored included (flawed) | 0.913 | 0.0003 | 0.673 | 0.276 |
| length CV, uncensored only | 0.826 | 0.040 | 0.673 | 0.276 |
| censoring rate | 0.224 | 0.009 | 0.500 | 1.000 |

Excluding censored traces drops the 7B from p = 0.0003 to **p = 0.040** and shrinks its positive
class from 7 questions to 4 — no longer a strong result. The 1.5B stays flat at p = 0.28 with no
censoring at all, so **the signal is not a general property of the model family**.

**What survives** is a weaker and more honest claim: the **censoring rate** — how often a
question's traces run to the thinking cap — is a modest difficulty proxy on the 7B
(p = 0.009, and its AUC of 0.224 is far from 0.5). It is label-free, so it is usable before any
outcomes are known. But it needs the broad pool described in
[MODEL_DATASET_RECOMMENDATION.md](MODEL_DATASET_RECOMMENDATION.md) before it can be trusted.

**The transferable lesson.** An AUC of 0.913 from a handful of positives, with no censoring
check, would have gone into the paper. The statistic only looked strong because 21% of the data
was clamped at a ceiling and the clamping was correlated with the outcome.

---

## What remains open

- **Where does accuracy actually break?** Every budget tested scored the same 80%, so the
  break-even point is unknown. A sweep down to 128 tokens is running.
- **Does a genuinely hard item set change any of this?** AIME 2024 is running. If the budget is
  irrelevant per question there too, allocation has nothing to allocate for regardless of how well
  the signal is fitted.
- **Whether thinking-length variance is a better signal than correctness.** It is continuous rather
  than binary and is already recorded in the self-consistency runs, so it can be tested without
  generating anything new.
- **The second model family** (Qwen3-4B/8B), measured and ready.

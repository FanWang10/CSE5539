# Training: What LoRA Would and Would Not Buy

*Added 2026-10-05. Decides the "can we make it work without training / is LoRA possible" question
with a cost ladder rather than an opinion.*

---

## The question

The planned AIME experiment is: **SelfBudgeter's prompt verbatim, untrained, matched average total
tokens, with the noise floor reported.** If that fails, is training the answer — and specifically,
is **LoRA** feasible and worth it?

---

## The cost ladder, cheapest first

Each rung answers a *different* question. The rule is to climb one rung at a time, because a cheap
rung can make the next one unnecessary.

| rung | what it adds | cost | what a null result means |
| --- | --- | --- | --- |
| **1. zero-shot, verbatim prompt** | nothing — the planned arm | **~free**, already queued | the model cannot state a usable budget unprompted |
| **2. few-shot, k worked examples** | the format, demonstrated in context | **free** (longer prompts only) | it can produce the format but still cannot estimate its own length |
| **3. LoRA cold-start** | the format and the budget habit, via gradients | **hours, plus a training stack** | cold-start alone is insufficient, i.e. their GRPO stage is load-bearing |
| **4. LoRA cold-start + budget-aware RL** | the full SelfBudgeter recipe at LoRA scale | **days** | we would have reproduced their result, which is their contribution not ours |

**Rung 2 was missing from the original plan and I should have proposed it first.** It costs almost
nothing and it separates two failure modes that rung 1 alone cannot: *cannot follow the format* from
*cannot estimate its own length*.

---

## Is LoRA feasible here?

**Technically yes.** LoRA on a 1.5B is well within a 12 GB card; QLoRA less so but still workable.
The genuine blockers are not VRAM:

1. **A training stack we do not have.** No `peft`/`trl`/`transformers` training path in this repo,
   which is built around llama.cpp serving and JSONL experiment records. The inference server cannot
   train, so a trained variant also needs a conversion step back to GGUF before it can be served by
   the pipeline that produces every other number in the paper.
2. **A second model in every comparison.** Every headline figure in this project comes from one
   serving path. A LoRA'd model is a *different subject*, so it does not slot into the fixed-budget
   frontier — it needs its own baselines, and the fixed arms for the 1.5B would have to be re-run to
   match its tokenizer's behaviour.
3. **Rung 4 is their paper.** Reproducing SelfBudgeter at LoRA scale would be a replication.

---

## The honest assessment of what LoRA would buy

**Their own paper already answers the obvious question.** SelfBudgeter reports cold-start alone
(GSM8K-initialised) at **63.46% on MATH and 64.74%**, well below their RL-trained 74.18%, and they
state directly that the model "often only succeeds in adopting the output format without achieving
the other goals". So "cold-start is not enough" is **published**, and re-establishing it would not be
a contribution.

**What would be new** is narrower and worth stating precisely:

> Whether a **LoRA-scale** budget predictor, evaluated on **AIME** at **matched average total cost
> with the estimation generation charged in**, lands on or above the fixed-budget Pareto frontier —
> a benchmark, a budget regime and an accounting protocol that SelfBudgeter does not report.

That is a legitimate contribution of the same kind as the rest of this project: *measuring a
published method properly*, on a set where the headroom actually exists (+8.3 points on AIME, against
+2.5 to +6.7 on MATH500, which is not separable from the 3.4–3.5% noise floor at matched
budgets). It is **not** a new method.

---

## Recommendation

> **OUTCOME, 2026-10-06: rungs 1 and 2 were run and both failed. The stopping rule inverts the
> inference, so rung 3 is NOT recommended. See
> [`SELFBUDGET_NEGATIVE.md`](../findings/selfbudget_negative.md) for the four configurations and their parse
> rates.**
>
> In short: the verbatim prompt parsed **0/13**, few-shot k=3 with measured exemplars parsed
> **0/19**, and the only variant that produced numbers at all copied a concrete example value
> (**all four = 1536**) and the example's *answer*. **The format itself is unreachable without
> training**, so a gradient step would be buying format adoption — which is exactly SelfBudgeter's
> published cold-start stage, which *they* report reaching only 63.46% on MATH against their
> RL-trained 74.18%. That makes rung 3 a replication of someone else's published stages, with the
> paper's contribution list gaining nothing.

**Climb rung 1, then rung 2 — both are free. Do not start rung 3 unless rung 2 shows the format is
reachable but the estimate is bad**, because that is the only outcome where a gradient step is the
specific missing ingredient.

Concretely:

1. **Rung 1 (already queued).** AIME, verbatim prompt, zero-shot, 120 questions. Decides the
   proposal's three outcomes.
2. **Rung 2 (local, free).** MATH500, 7B, k=3 few-shot with **measured** exemplar budgets. Decides
   whether the failure is format or estimation.
   *Implemented:* `--budget-fewshot-k 3`. Exemplars are drawn from an existing greedy run, their
   budget values are that run's **measured** reasoning lengths (never invented — an invented number
   would make a positive result unattributable because the model could be anchoring on it), they are
   spread across the length range so the examples show the budget *varying* with difficulty, and
   they are **excluded by question id from the scored set**. If no measured exemplars exist the
   loader returns none and the shortfall is recorded rather than patched with a guess.
3. **Rung 3 only on the specific outcome** from rung 2 described above. If taken, the cheapest
   informative design is a **cold-start-only LoRA ablated against their full recipe** — which tests
   whether the GRPO stage is necessary, rather than re-deriving it.

**Placement in the paper either way:** the training question becomes a documented cost ladder with
its stopping rule, which is more useful to a reader than a trained model would be, and it keeps
rung 4 — reproducing someone else's method — out of the contribution list.

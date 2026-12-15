# Self-Estimated Budgets Without Training: A Negative Result

*Added 2026-10-06. Four configurations, 94 phase-1 generations, one conclusion: the untrained
prompt does not work, and the mode of failure is informative.*

---

## The question

`docs/BUDGET_PREDICTION_POSITIONING.md` proposed testing, as the cheap option, whether
**SelfBudgeter's prompt verbatim** (arXiv:2505.11274) produces a usable thinking budget when the
model has **not been trained for it**. SelfBudgeter trains on this exact output format — cold-start
SFT then budget-aware GRPO — and their own text says that requiring a model to learn the format,
predict a budget, adhere to it and hold accuracy at once "proved excessively challenging".

**Our model is DeepSeek-R1-Distill-Qwen-7B, untrained, served through llama.cpp.** Their version of
this prompt is the *cold-start stage*, not the method.

## The result

Every configuration failed to produce a usable budget, and none reached a rate that would make the
method applicable:

| variant | what it adds | parse rate | values produced | generation cost |
| --- | --- | --- | --- | --- |
| **verbatim**, prepended | nothing — their template unchanged | **0/13 = 0%** | — | 300–1,700 tok |
| **verbatim + few-shot k=3** | the format demonstrated with 3 worked examples and *measured* budgets | **0/19 = 0%** | — | 240–4,000 tok |
| **instructed, anchored** | an explicit instruction line and a literal format example | 4/15 = 27% | **all exactly 1536** — the example's number | 280–2,800 tok |
| **instructed, de-anchored** | the same, with placeholders instead of a number | 1/16 = 6% | one at 123; two rejected as **below-64** | 340–5,377 tok |
| **verbatim as a SYSTEM message**, Qwen3-4B | a model whose chat template DOES accept a system role | 4/20 = 20% | **100, every time** | 586–9,123 tok |

**Three distinct failure modes, and the anchored one is a trap worth recording.**

### Failure mode 1: the model ignores the format (0%, 0%, 6%)

It reasons normally and answers the question. The reasoning is good — on the question whose gold
answer is √51 it derived √51 correctly. It simply never emits a tag:

```
reasoning: "Okay, so I have this problem where I'm given that sin D is 0.7..."
content:   "The length of DE is found using trigonometry... \boxed{\sqrt{51}}"
```

**The reason is placement, and it is specific to our serving path.** SelfBudgeter's Figure 3 ends with
"Question: ", so the template is prepended to the user turn. But R1-Distill-Qwen is served through a
chat template with **no system role**, so the model sees prose that ends in "Question: " and reads it
as **context for a question to answer directly**, not as an output format to adopt. Their template
assumes a system prompt; we do not have one.

**Few-shot does not fix it, and that is the informative part.** Three worked examples in the exact
required format — real questions, real solutions, and budget values **measured from this model's own
unbudgeted runs** (517 / 1,758 / 11,269) — still produced **0/20**. So the failure is not "the model
has never seen the format". It is that **this model has not been trained to treat its own token
estimate as an output it should emit**, and demonstrating the format does not create that behaviour.

### A confound in one variant, stated because it limits what that row shows

The de-anchored instructed template contains placeholders: `<budget>{a number you choose}</budget>`
and `\boxed{{your answer}}`. A model that is not attending closely can read `{a number you choose}`
as **literal text it is being asked to reproduce**, which is a different failure from ignoring the
format. The `below-64` rejections (two estimates of 5 and 8) are consistent with that.

So the de-anchored instructed row (6%) is the **weakest** evidence in the table — it sits between
two robust rows. The **verbatim (0/13)** and **few-shot (0/20)** rows are robust, because neither
contains a placeholder the model could echo, and both still produced nothing.

### Failure mode 2: the model copies a concrete number from the example (27%, all identical)

With a literal example — `<budget>1536</budget> ... Therefore the answer is \boxed{42}` — the parse
rate jumped to 27%, and **every parsed value was 1536**: min = median = max, one distinct value.

**Worse, it also copied the example's *answer*.** For the problem whose gold answer is √51 it emitted
`\boxed{42}`, so that record scored **wrong** for a reason with nothing to do with budgeting. A worked
example with real content is a few-shot demonstration, and this model treats a demonstration as a
**template to fill in**. That silently corrupts accuracy, which makes it worse than a formatting bug.

All templates are now de-anchored (placeholders, no sample answer), and the de-anchored instructed
variant returned to 6% with one estimate at 123 and two **below 64**.

## The system-role condition — the one that could have overturned this

The negative result has a stated scope: **our serving path has no system role.** SelfBudgeter's
template assumes one, so the fair test is on a model whose chat template *does* accept a system
message. **Qwen3-4B qualifies**, and the verbatim template was run as a **system message** on it:

| | R1-Distill-7B, prepended (no system role) | **Qwen3-4B, system role** |
| --- | --- | --- |
| parse rate | 0/13 = 0% | **4/20 = 20%** |
| distinct values produced | — | **1** |
| the value | — | **100, every time** |

**The placement diagnosis was right, and it is not sufficient.** A system role does make the model
follow the format more often (0% → 20%), but **every prediction was exactly 100** — min = median =
max, one distinct value. **100 tokens cannot hold a mathematical derivation**, and the model's own
phase-1 generations on those same questions ran 586–9,123 tokens.

**A third failure mode: the model emits the tag with a degenerate constant.** Not ignoring the format
(mode 1) and not copying a concrete example (mode 2) — here it complies, and the number carries no
information about difficulty.

### A limitation in my own design that this exposed, and it bounds the claim

Predicted budgets are **snapped UP** to the budget grid. That decision is right on its own terms —
rounding down would truncate the reasoning the model said it needed — but it **prevented the
measurement that would have decided the proposal.** The model asked for 100 tokens, the grid's
smallest value is 512, so **every applicable question ran at 512, not at 100. The predicted budget was
never applied.**

Phase 2 therefore ran on **4 questions at B=512**, reaching 100% accuracy at **5,740 tokens per
question** — against the fixed arm's 3,392 at 89.2% and 4,283 unbudgeted at 86.7%. The applied arm
cost more than the fixed frontier while gaining nothing measurable, but **n=4 makes that almost
vacuous**, and the comparison never tested the budget the model actually predicted.

**What would settle it, cheaply:** the same run with the budget grid extended down to include 100, or
snapping DOWN with the truncation reported. Neither was done at the time, so that claim was **"the
untrained prompt does not produce a usable budget"** — **not** "self-budgeting cannot beat a fixed
budget", which was then untested. It has now been tested; see below.

### The gap was closed, and the result refutes the approach on both axes

`models.adaptive_snap_grid` now keeps every default grid value and adds powers of two from 16 up to
one step past the smallest prediction, so a small prediction is applied at a small budget instead of
being promoted to 512. The run was repeated on the same 20 questions:

```
snap grid=[16, 32, 64, 128, 512, 1024, 2048, 3072, 4096, 8192]
phase 2: applying self-predicted budgets -> {128: 3, 512: 1}

  id=137  predicted=100  applied=128  tok=5566  wrong
  id=250  predicted=100  applied=128  tok=3738  right
  id=1    predicted=100  applied=128  tok=8516  right
  id=128  predicted=300  applied=512  tok=4853  wrong
```

**The predicted budget was applied this time** — three questions at 128 against a prediction of 100.

| | accuracy | tokens/question |
| --- | --- | --- |
| **self-budget arm (n=4)** | **50.0%** | **5,668** |
| Qwen3-4B fixed arm B=256 | 89.2% | 3,392 |
| Qwen3-4B unbudgeted | 86.7% | 4,283 |

**Worse on accuracy *and* more expensive than the most accurate fixed budget — dominated, not on the
frontier.** n=4 keeps that from being precise, but the direction is unambiguous: **a 128-token budget
still produced 5,668 tokens** (`reasoning=2,303, answer=3,335`), because the cap closes the thinking
channel and the answer channel absorbs the work. **The relocation effect reappears here as the reason
this arm cannot save anything**: the budget bounds 128 tokens of a 5,668-token generation.

**So the honest claim strengthens only to this:** the untrained prompt fails to produce a usable
budget *and*, on the rare questions where it does, names a budget far too small, and applying it loses
accuracy while costing more. **Still not a claim that a *trained* self-budgeter would fail** — their
74.18% result stands.

## What this establishes, and what it does not

**Establishes.** For this model family, untrained, the prompt-only version of budget prediction is
**not applicable** — not "slightly miscalibrated", but unable to produce a budget often enough to
apply. This is outcome **(ii)** in the positioning document, reached on a **capable 7B model with
proper power**, where the only prior prompt-only attempt (ChicagoHAI's `lm-predict-thinking-codex`)
could say nothing because its model was a 0.5B with **accuracy 0** on 20 GSM8K items.

**It also confirms the premise of SelfBudgeter's own design choice.** They cold-start on the format
because the format does not come for free. **Our result is independent evidence for that**, obtained
without training anything.

**Does not establish.** That a trained model would fail — their RL-trained result is 74.18% on MATH
with 74% length reduction, and we have not contradicted it. Nor that few-shot fails for *other*
models or chat templates; with a system role, or on a model trained to any extent on this format, the
placement problem may not arise. **Our setup has no system role, and that is the specific condition
under which the failure occurs.**

## Consequence for the cost ladder

`docs/TRAINING_LADDER.md` set a stopping rule: **escalate to rung 3 (LoRA) only if rung 2 shows the
format is reachable but the estimate is bad.** Rung 2 shows the opposite — **the format itself is
unreachable even with worked examples.**

**That inverts the inference.** The failure is not "cannot calibrate a budget it can produce"; it is
"cannot produce a budget". So the gradient step (rung 3) would be buying **format adoption**, which
is exactly what SelfBudgeter's published cold-start stage does — and they report cold-start alone
reaching only 63.46% on MATH against their RL-trained 74.18%.

**Recommendation: do not start rung 3.** The honest position is that this line ends here, with a
measured negative result on a capable model, and that the training ladder's value is the documented
stopping rule rather than any rung above it. It also keeps the paper's contribution list free of a
replication of someone else's method.

## Reproduce

```bash
python -u scripts/run_experiment.py --mode selfbudget --model r1-distill-7b --dataset math500 \
  --limit 20 --seed 7781 --temperature 0.6 --answer-cap 40000 --max-tokens 16384 \
  --estimate-budget 8192 --budget-prompt-variant verbatim --budget-prompt-placement prepend

python -u scripts/run_experiment.py --mode selfbudget ... --budget-prompt-variant instructed
python -u scripts/run_experiment.py --mode selfbudget ... --budget-prompt-variant verbatim \
  --budget-fewshot-k 3

python -u scripts/selfbudget_parsecheck.py     # parse rate and the values produced
python -u scripts/selfbudget_report.py         # calibration and the applied arm, if phase 2 ran
```

`--budget-prompt-placement system` exists and is worth one run on a model that **has** a system role,
because that is the condition under which this negative result might not hold. On R1-Distill-Qwen it
is not a fair test of their prompt.

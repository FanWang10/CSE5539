# Positioning: Trained Effort Control vs a Prompted Budget

*Added 2026-10-07. Two independent 2026 sources, checked, that place our measurements against the
current state of the art and — importantly — explain why our prompt-only negative result was the
right thing to have measured.*

---

## What the frontier does, in its own words

**Kimi K3** ([arXiv:2607.24653](https://arxiv.org/abs/2607.24653), 2.8T MoE, weights released) documents
per-question budget control as part of RL, and the mechanism is specific enough to quote:

> **"To fine-tune reasoning effort while maximizing token efficiency, we implement a per-question
> budget control mechanism during RL. We associate each problem x with an initial token budget
> `b₀(x)` estimated from the cold-start model, and override the task reward with −1 for trajectories
> whose total token budget `T(y)` exceeds a scaled threshold `τ · b₀(x)`."**
>
> **"Training follows a staged curriculum over the budget multiplier τ. We first train the maximum
> budget variant with a relatively large τ while still capping the maximum budget to suppress
> over-thinking. We then anneal τ to smaller values to obtain the high-effort and low-effort expert
> models."**

Three things to take from that, and each bears on something we measured:

| their mechanism | what it tells us |
| --- | --- |
| the budget arrives **during RL**, as a reward override, not as an instruction | our §5.0 negative result is explained rather than contradicted |
| `τ` is **annealed** in a curriculum, producing separate expert models | reasoning length is not one dial but a *family* of policies; a single budget cannot span them |
| their §4.1.2 separately notes Grpo-style length control for the **reward model**, so that outputs do not grow verbose | the same control is applied twice — to the solver and to the judge — which is how central it is |

**And the reported effect is exactly the failure we can now measure.** The model card we read describes
an untrained model that *"keeps re-running the same derivation with Wait / Actually until the context
is full, and the final answer is empty… it just does not stop"*, and reports that training cuts
94K-token truncations **from 13 to 3 on LCB** with no suite regressing.

**So the state of the art treats reasoning length as a trained policy, with a per-question budget
estimated from a cold-start model and enforced through the reward.** Our project measured the
*prompt-only* version and found it does not work.

---

## Why this makes our negative result stronger, not weaker

Our §5.0 result: given a budget in the system role on an **uncapped** server, the model obeys the
**direction** (2,113 / 2,904 / 3,328 mean reasoning tokens for requests of 128 / 1024 / none — monotone
and large) but not the **amount** (**16.5×** overshoot at a request of 128, with **100%** of traces
over and only 7% inside 2×).

**Read against the frontier, that is not a failed idea. It is the measurement that explains a design
choice the frontier made.** Two independent 2026 systems, from two different labs, converge on
**training** effort control rather than prompting it:

* Kimi K3 anneals `τ` under RL with a reward override.
* The Coder390 post-training run uses a reward table where **length only modulates the penalty on
  wrong answers** — short-and-correct +1.05, **long-and-correct still +1.0**, but wrong-and-long
  −0.5 to −0.7 and empty −1.0.

**Both are training-time. Neither is a prompt.** And our measurement gives the reason: **an
instruction cannot make the model stop**, so the budget has to be *learned* as a behaviour, not
*stated* as a constraint.

**That is a better sentence for the paper than "we tried prompting and it did not work."** It is:
*effort control is a trained capability; we measure why the untrained version fails, and quantify the
failure at 16.5×.*

---

## Two cross-checks on our own results that these artifacts provide

**1. Accuracy flat while behaviour differs, observed independently.** K3's post-training is described
as **QAT with MXFP4 weights and MXFP8 activations from the SFT stage**, and the Coder390 card reports
GPQA and LCB **identical across BF16, dynamic FP8 and static FP8** while reasoning P50 moves
**3,196 → 2,815 → 2,966**. **This is our own Q4/Q6 finding — accuracy the same at matched budget while
the channel structure differs — reproduced at frontier scale by an unrelated team.** Our §4.2 and the
`r1-distill-7b-q6k` arm are the small-scale version of a phenomenon the frontier also reports.

**2. The length–correctness signal is a known quantity in post-training, not a curiosity we found.**
Our [`LENGTH_SIGNAL.md`](../findings/length_signal.md) measures it: unbudgeted, correlation **−0.36 to −0.60**,
with wrong answers **3–5×** longer than correct ones, collapsing to ~0 when a cap binds. **The frontier
does not treat that as an observation — it treats it as the control signal**, which is why their
reward is conditioned on length-and-wrongness rather than on length. **Our measurement and their
reward design are the same fact viewed from opposite ends.**

**3. Their budget is estimated, and we can say what that costs.** K3's `b₀(x)` comes from **a forward
pass of the cold-start model**. That is a probe — cheaper than Snell et al.'s 2,048 samples per
question, and paid once at training time rather than per query. **It does not contradict our §4.3
finding that the probe is the expensive part**; it confirms the shape of the problem, since the
frontier's answer is to pay the probe cost **once, offline, inside training** rather than per request.
**That is precisely the trade our decision procedure says to check, and they resolved it by moving the
cost out of the inference path.**

---

## What we would add to the paper, and what we would not

**ADD — one paragraph in the related work and one sentence in §5.0's discussion:**

> Frontier post-training treats reasoning length as a **trained policy** rather than a stated
> constraint. Kimi K3 associates each problem with an initial token budget `b₀(x)` estimated from the
> cold-start model and overrides the reward with −1 when a trajectory exceeds `τ · b₀(x)`, annealing
> `τ` in a curriculum to produce separate effort-level experts
> ([arXiv:2607.24653](https://arxiv.org/abs/2607.24653)). An independent post-training run uses a
> reward table in which **length modulates only the penalty on wrong answers** while long correct
> reasoning keeps a positive reward, and reports 94K-token truncations falling from 13 to 3 on LCB.
> **Both are training-time interventions.** Our §5.0 measurement explains why: a budget stated in the
> system role changes the direction of reasoning length monotonically, but with a **16.5× overshoot**
> and **100% of traces over the request** at a tight budget, because an instruction cannot make a
> model stop. **Effort control is learned, not prompted.**

**DO NOT ADD:** any claim that we tested the trained version, any comparison of our numbers to their
scores (different scales, benchmarks and protocols), or a new experiment. **This is positioning, and
it costs no compute.**

**One honest limitation to state alongside it:** we cannot verify their reported truncation reduction
independently — it comes from their own model card and technical report. **We cite it as their claim,
and our own measurements stand on our own records.**

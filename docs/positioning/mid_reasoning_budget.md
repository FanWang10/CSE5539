# The Mid-Reasoning Budget Idea: Positioning

*Added 2026-10-06, in response to a third proposal: have the model set its own budget **during**
reasoning — or read a budget the model declares mid-trace and truncate there — rather than before it
starts.*

---

## Why this is a different idea from the two already tested

Our earlier tests asked the model to estimate its budget **before solving** (`--mode selfbudget`,
phase 1). That failed: 0/13 verbatim, 0/20 with few-shot, and on the system-role variant every value
was the same degenerate 100. **This proposal is mid-reasoning**, and it has a real theoretical
advantage: **an estimate made after partial reasoning is conditioned on evidence the pre-estimate
cannot see.** So it is not the same experiment and does not inherit its result.

**But it does inherit one thing, and it matters.** The pre-estimate failed at the *format* level on a
model with no system role, and at the *value* level on one with a system role. A mid-reasoning
estimate is a strictly harder ask: same refusal/format risk, plus it must be accurate about a
remaining quantity rather than a total one.

---

## What is already published

Four lines of work sit adjacent, and none is quite the proposal.

### 1. The system tells the model its remaining budget — BudgetThinker

**Wen, Wu, Sun, Zhang, Chen, Wang, Liu, Liu, Zhang, Li — "BudgetThinker: Empowering Budget-aware LLM
Reasoning with Control Tokens", [arXiv:2508.17196](https://arxiv.org/abs/2508.17196) (Aug 2025).**
*Verified: abstract read in full.*

> "We propose a methodology that **periodically inserts special control tokens during inference to
> continuously inform the model of its remaining token budget.**"

This is the **inverse** of the proposal: the *system* tells the *model* what remains, rather than the
model declaring it. It needs a two-stage training pipeline (SFT to familiarise the model with the
constraint, then curriculum RL with a length-aware reward), so it is **not** prompt-only, and it is a
different model than any of ours.

**The gap it leaves open is exactly the proposal:** a *self-declared* budget. BudgetThinker has the
model *receive* the signal; the proposal has the model *produce* it.

### 2. The model's confidence decides when to stop — Dynamic Early Exit

**Yang, Si, Duan, Zhu, Zhu, Li, Chen, Lin, Wang — "Dynamic Early Exit in Reasoning Models",
[arXiv:2504.15895](https://arxiv.org/abs/2504.15895) (Apr 2025, rev. Sep 2025).**
*Verified: abstract read in full.*

> "Instead of relying on fixed heuristics, the proposed method **monitors model behavior at potential
> reasoning transition points and dynamically terminates the next reasoning chain's generation when
> the model exhibits high confidence in a trial answer.** Our method **requires no additional
> training** and can be seamlessly integrated into existing o1-like reasoning LLMs."

Across **10 benchmarks and 11 reasoning LLMs** it cuts CoT length by **19.1–80.1%** while *improving*
accuracy by **0.3–5.0%**.

**This is the strongest prior art against the proposal, and it is the system-side version of the same
idea.** It answers "when should we cut?" by *inspecting* the model rather than by *asking* it. So the
proposal's marginal novelty is: **the model declares the budget instead of the system detecting the
end.**

**And that margin is where our own evidence points the wrong way.** We measured that asking this model
to declare a budget produces 0% usable output without a system role and degenerate constants with one.
Dynamic Early Exit gets 19–80% reductions *training-free* precisely by not asking.

### 3. The model's answer stability decides when to stop — Settle

**Brown, Fu, Russell — "Settle: Learning When to Stop Reasoning",
[arXiv:2609.38997](https://arxiv.org/abs/2609.38997) (Sep 2026).**
*Verified: abstract read in full.*

Learns **when to stop from answer stability in completed traces**, training the *existing*
end-of-reasoning token rather than adding a new one. On **MATH-500 with Qwen3-4B — our model** — it
cuts tokens **40% for a 0.5-point accuracy drop**, and beats SFT on the same traces shortened at their
first stable answer by **6.16 points** at nearly identical token counts.

**Two consequences for us.** It is a **direct comparison we must cite** and it is **not prompt-only**
(training required). And it targets **the same benchmark and model** we use, so any stopping-rule claim
of ours has to be positioned against its 40%/-0.5pt frontier.

### 4. Budget awareness without a self-estimate

**"Not All Turns Are Equally Hard: Adaptive Thinking Budgets for Efficient Multi-Turn Reasoning",
[arXiv:2604.05164](https://arxiv.org/abs/2604.05164).** Multi-turn rather than single-question, so a
different axis, but it is a reminder that "adaptive budget" is a crowded phrase.

---

## What is genuinely left, and how strong it is

**Left open:** a model that **emits its own budget mid-trace** and is **truncated at that point**,
prompt-only. BudgetThinker inverts the direction; Dynamic Early Exit and Settle use *system-side*
signals (confidence, answer stability) instead of a *declared* number.

**How strong that is: weak-to-moderate, and shrinking.** The reasons, in order of weight:

1. **Our own measurement argues against the entry point.** A model that cannot state a total budget
   before reasoning produced **0/13** and **0/20** on two prompt variants. Asking for a *remaining*
   budget mid-trace is harder, not easier.
2. **The system-side version already works well and is training-free.** Dynamic Early Exit gets
   19–80% reductions across 11 models without asking the model anything. A reviewer will ask why
   declaration beats detection, and the honest answer on our evidence is that it does not.
3. **The comparison target exists on our exact benchmark and model.** Settle's 40%/−0.5pt on
   MATH-500/Qwen3-4B is the number a claim would have to beat.
4. **It needs machinery we do not have.** Truncating mid-generation requires token-level control —
   a custom decode loop or an implementation with a stopping criterion hook. **`llama.cpp` does not
   expose one**: our pipeline streams a completion and reads it when the server finishes, so it cannot
   act on a marker *inside* a generation. The closest feasible form is a **pre-filled budget tag**
   (the model generates against a number we inject, as SelfBudgeter's phase B does) or **trial-answer
   detection on the stream**, which is Dynamic Early Exit.

**One thing that would be genuinely new:** the proposal's `[budget N]` insertion is trivially
implementable with our existing machinery — **insert the system-side marker, then measure whether the
model honours it**. That is BudgetThinker's mechanism **without its training**, which nobody has
reported as far as this search found. It is cheap (a prompt variant, no new decode loop) and it gives
one of three outcomes:

* the untrained marker is **ignored** → a negative result extending ours, consistent with everything
  we have measured about this family;
* it is **honoured but miscalibrated** → the interesting case, and the first evidence that the
  *receipt* of a budget works without the *production* of one;
* it **works** → BudgetThinker's training is unnecessary, which would be a useful negative result
  about their method.

**That test is worth running.** It costs one local arm, it needs no new infrastructure, and unlike the
full proposal it does not depend on a behaviour we have already measured to be absent.

---

## Recommendation

**Do not build the mid-reasoning self-declared truncation.** It is dominated by Dynamic Early Exit on
feasibility and by our own measurement on the entry point, and it would need a decode loop that
`llama.cpp` does not expose at a point where the project already has three contributions and two
unfinished runs.

**Do run the cheap adjacent test**: inject a system-side `[budget N]` marker into the thinking trace
and measure whether the model honours it. All three outcomes are informative, and it directly tests
the mechanism BudgetThinker trains for, without the training.

## Citation corrections this search produced

- **BudgetThinker is arXiv:2508.17196**, not any of the IDs the phrase "control tokens" suggests.
- **"How Far Ahead Do LLMs Plan?"** ([ICML 2026 poster 61496](https://icml.cc/virtual/2026/poster/61496))
  is about the *latent planning horizon* in CoT, i.e. how far ahead a trace commits — **not** about
  budget declaration. Do not cite it for this.

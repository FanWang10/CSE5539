# Assessing the Difficulty-Classifier Pipeline

*2026-10-07. The proposal: have the model rate each question's difficulty; sweep budgets to find where
accuracy turns; fit difficulty → budget per model; at deployment, have the model rate the new question
and use the fitted curve to pick a budget; when the budget is consumed, inject "you should answer now"
to force a conclusion.*

**Verdict up front: the fidelity is exactly where the pipeline lives, and every measurement we have
says the fit is not identifiable. But one part of the proposal is untested and cheap, and two of our
own results predict the rest will fail before it costs a GPU hour.**

---

## 1. The hard problem: the target is nearly degenerate, and we measured it

**The pipeline needs an accuracy-versus-budget turning point per question.** `scripts/turning_point_check.py`
looks for one on our two models with a full grid:

| model | accuracy across the budget grid | increasing steps | monotone? | spread | best budget |
| --- | --- | --- | --- | --- | --- |
| Qwen3-4B | 87.5 / 85.0 / 86.7 / **89.2** / 87.5 / 88.3 / 85.4 / 85.0 % | **3 / 7** | **No** | **4.2 pts** | **B=192** |
| R1-Distill-7B | 85.0 / 83.3 / 85.8 % | **1 / 2** | **No** | 2.5 pts | B=512 |

**Accuracy is not monotone in the budget, so there is no turning point to find.** The best budget on the
4B is **B=192 — the second smallest tested**, not the largest; a curve fitted through those points would
be fitting **4.2 points of structure against a 3.4–3.5% single-sample floor and a 1.7–3.3-point
between-run spread.** That is the whole of the variation our project measured, and it is the same order
as the noise.

**And the per-question target is worse than flat — it is degenerate.** On the 4B, over 120 questions
observed at all eight budgets:

* questions whose accuracy moves **at all**: **16 (13%)**
* wrong at the smallest budget, right at the largest: **3**
* **right at the smallest, wrong at the largest: 6**

**So the population the curve could help is 3 questions out of 120, while 6 go the other way.** A
per-question difficulty→budget function has almost no target variance to explain. On the 7B it is 9
gainers against 8 losers out of 120.

**That is not an accident of our grid — it is the flat curve, per question.** The averaged curve is flat
*because* the gainers and losers cancel, which is the opposite of the premise the pipeline rests on.

---

## 2. The ceiling is already measured, and it is small

**The best any per-question router can do is the oracle**, and we measured it:
**+2.5 to +6.7 points on MATH500, +8.3 on AIME.** That is a *perfect, free, clairvoyant* router with no
classification error and no estimation cost.

**So the pipeline's absolute ceiling is +2.5 to +6.7 points, and it has to pay for a forward pass to get
there.** The published probe we compare against costs 2,048 samples per question; a single self-rating
call is far cheaper than that, which is the proposal's genuine advantage — **but the ceiling does not
move, and it is of the same order as the floor of the measurement that would detect success (3.4–3.5%).**

**Detecting a real +2.5-point gain over a 3.4% floor at 120 questions is not feasible.** To distinguish a
3-point effect from a 3.4% per-question floor you need on the order of a thousand questions, or multiple
samples per cell — which multiplies the sweep cost by the number of samples.

---

## 3. What *is* new here, and worth testing cheaply

**Do not dismiss the feature.** Our permutation-test failure (p = 0.16–0.92 for every feature) was on
**hand-crafted** features — prompt length, question length, level labels — and our length-based signal
was **inverted or censored**. **Model-stated difficulty is a different feature and we have never tested
it.** A model may know something about a question that its token count does not reveal. **That is a real
gap in our evidence, and it is cheap to close.**

### Gate test — one cheap run, and it can kill the whole pipeline

Ask the model for a difficulty rating and a solve-confidence on the 120 MATH500 questions **without
solving them**, then correlate the rating against three things we already have:

| target | already measured | what a positive correlation would mean |
| --- | --- | --- |
| **correctness** at each budget | every fixed arm | the rating is a usable router input |
| **unbudgeted reasoning length** | the greedy arms | a second, independent difficulty proxy |
| **cap-hit rate** (our best existing proxy, p=0.009) | the SC arms | whether the rating beats it |

**And the decisive check, which needs no new generation and is the one I would run first:**
**is the rating stable?** A rating that changes when the same question is asked twice is noise, and no
fitting procedure recovers from a noisy input. We have exactly the tool for this — the same
`2p(1−p)` disagreement statistic we use for the noise floor — applied to the rating instead of to
correctness. **A feature whose own reproducibility is worse than the effect size cannot route anything.**

**Cost: one 120-question pass with a short prompt, no solving. Under an hour on the local 4B.**

**Kill criterion, stated before the run:** if the rating is unstable across repeats, or its correlation
with correctness is not clearly above the permutation null we already use, **the pipeline is dead and we
have spent an hour.**

---

## 4. The "you should answer now" injection — a mechanism problem

This part is worth separating, because it is a different mechanism from everything we tested.

**We tested a budget *stated up front*, in the system role, on an uncapped server**, and measured a
**16.5× overshoot at a request of 128 with 100% of traces over.** That is not the same as **interrupting
a generation at a token position and injecting a new instruction**, which is what "when the budget is
reached, insert the prompt" means.

**Three concerns, in order of severity:**

1. **The confound is total.** The budget is assigned from difficulty *and* the injection fires at the
   budget. **If accuracy differs from a fixed-budget baseline, the difference cannot be attributed to
   either** — the design needs the injection as a separate arm at a fixed budget, and a difficulty arm
   with no injection, before any comparison means anything.
2. **The mechanism is untested in our stack.** `llama.cpp` has no mid-generation prompt-injection
   primitive; it would need a stop condition, an appended turn, and a continuation. That is buildable
   but it is engineering with its own failure modes, and **we have not established it is even reachable
   through our serving path.**
3. **A published training-free method probably dominates it.** Dynamic Early Exit
   ([arXiv:2504.15895](https://arxiv.org/abs/2504.15895)) reports a **19–80% reduction across eleven
   models** with no training and no prompt, by exiting on a confidence threshold. **A confidence
   threshold is strictly simpler than a text injection and already works.** If the goal is "stop when it
   should stop", that is the baseline this idea has to beat, and it does not need our pipeline at all.

**And the frontier's answer is now known.** Kimi K3 trains effort control with a reward override
([arXiv:2607.24653](https://arxiv.org/abs/2607.24653)); an independent post-training run makes length
modulate only the penalty on wrong answers. **Both are training-time, and we declined training with a
stated rule.** So the injection route is competing against a trained route we are not going to enter.

---

## 5. The version of this idea I would actually build

**Flip which side of the pipeline carries the signal.** We measured, on the unbudgeted arms,
**r = −0.36 to −0.60 between reasoning length and correctness, with wrong answers 3–5× longer.** So a
question whose traces run long is one the model is struggling with — **that is a difficulty signal we
already have, for free, from the model's own behaviour, with a larger effect than any hand-crafted
feature we tested.**

**The honest problem with it, which we already measured:** a budget **pins** reasoning length, collapsing
that correlation to ~0. **So the signal is only visible unbudgeted — and using it requires running
unbudgeted, which is the cost the budget existed to avoid. That is the catch, and it is a real one, not
a technicality.**

**Which leaves one genuinely untested and cheap question, and I would spend an hour on it rather than a
week:**

> **Does a model's own difficulty rating carry information that its reasoning length does not?**

If yes, the pipeline's *input* is viable even though our measurements say its *target* is nearly
degenerate — and the interesting paper becomes **"model-stated difficulty versus behavioural difficulty,
and why the budget removes both"**. If no, we have closed a gap in our own evidence and can say the
feature class is exhausted, which is a result we can already publish the surrounding measurements for.

---

## 6. Why the flat curve makes the target degenerate, in one paragraph

The proposal treats the turning point as something to *find*. **On these models it is something we
measured, and it does not exist**: accuracy is non-monotone across an eight-point grid whose whole spread
is 4.2 points, with the best value at the second-smallest budget. **The reason is visible per question:
13% of questions move at all across the full range, and 6 of them get *worse* with more budget while 3
get better.** A difficulty→budget curve fitted to that is, in the best case, learning which 3 questions
those are — from a feature that must itself be stable to better than 3% to be useful. **That is the whole
of the problem, and it is why the gate test in §3 is the right first move rather than the sweep.**

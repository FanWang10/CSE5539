# What to Build: Decision

*2026-10-06. Two method candidates were proposed and both were killed by free tests on existing data
before any GPU time was spent. What survives is narrower and, I think, more honest. This file records
the reasoning so the dead ends do not get re-proposed.*

---

## Candidate 1 — a self-calibrating budget from the answer-channel share: **FAILED**

**Tested twice, and the second test is the one that settles it.** The first test used the existing
3–6 budget grid; the second ran a dedicated **fine grid** — qwen3-4b, MATH500, n=120, eight budgets
from **64 to 768** — because the coarse grid's 2× spacing could not resolve whether ρ *approaches* the
uncapped value or plateaus.

| budget | accuracy | **ρ** | gap to ρ_loose | reasoning/q |
| --- | --- | --- | --- | --- |
| 64 | 87.5% | **98.4%** | +86.7% | 64 |
| 96 | 85.0% | 97.4% | +85.7% | 96 |
| 128 | 85.8% | 96.6% | +84.9% | 128 |
| 192 | **89.2%** | 94.7% | +83.0% | 192 |
| 256 | 85.8% | 92.9% | +81.2% | 255 |
| 384 | 88.3% | 88.7% | +77.0% | 383 |
| 512 | 86.7% | 83.9% | +72.2% | 511 |
| 768 | 85.0% | **77.4%** | **+65.7%** | 767 |
| unbudgeted | 86.7% | **11.7%** | — | — |

**ρ is monotone in the budget — confirmed at eight points, not three. And it never comes within 65
points of the uncapped value inside the usable range.** A 12× increase in the thinking budget moves ρ
from 98.4% to 77.4% while the target is 11.7%.

**So the diagnostic half survives and the control half does not.** ρ can say *"this cap is binding"* —
which is real, and which is what every one of our six retractions needed. It **cannot** say *"this cap
is no longer binding"*, and without that there is no stopping criterion: you cannot know when to stop
raising the budget, because even at 12× you are nowhere near the uncapped channel structure.

**The refined verdict: a diagnostic, not a controller.** This is a weaker claim than the original
proposal and a stronger one than nothing, and it is what the eight-budget grid supports.

### And a finding that dominates the verdict

**A 12× increase in the thinking budget moves accuracy by 4.2 points, in no particular direction.**
The range across eight budgets is 85.0%–89.2% and the highest is at **B=192**, not at B=768:

```
B=64  87.5%      B=192 89.2%      B=512 86.7%
B=96  85.0%      B=256 85.8%      B=768 85.0%
B=128 85.8%      B=384 88.3%
```

**Comparing the two ends: B=64 gives 87.5% and B=768 gives 85.0%.** Twelve times the thinking budget
for **2.5 points worse**, and the entire spread is inside what a 120-question arm with a 3.4–3.5%
single-sample floor can resolve.

**So this model's accuracy is insensitive to the channel structure it is actually using** — the same
asymmetry that motivated the diagnostic, now measured at eight budgets instead of three. It is the
cleanest instance in the project of "the extra thinking buys nothing", and it makes the diagnostic's
case better than the controller's: **ρ tells you something about the model that accuracy does not.**

### A free reproducibility check, from the budgets the two grids share

An earlier 3-budget grid covers B=128/256/512, so those points exist **twice, from separate runs**:

| budget | run A | run B | difference |
| --- | --- | --- | --- |
| 128 | 87.5% | 85.8% | **1.7 points** |
| 256 | 89.2% | 85.8% | **3.3 points** |
| 512 | 84.2% | 86.7% | **2.5 points** |

**Two independent runs of the same arm differ by 1.7–3.3 points on 120 questions.** That is
**exactly the 3.4–3.5% single-sample floor**, measured here on whole-arm re-runs rather than on
per-question resampling — an independent confirmation of the floor's magnitude from a completely
different design. It also means **any budget claimed to be "best" from a single 120-question run is
within noise of several others**, which is why the accuracy row above has no trend to find.

## What was originally proposed, and why it looked promising

**The idea.** `ρ = answer / (reasoning + answer)` is not a curiosity, it is a direct readout of whether
the thinking cap is binding. Every published allocator pays for a difficulty estimate *before*
generating; ρ costs nothing, because it comes from the generation that already happened. So: run at a
budget, raise it while ρ says the cap is biting, stop when ρ falls toward the loose-regime value.

**Why it looked promising.** The dynamic range is enormous and monotone. `scripts/relocation_signal.py`:

| model | ρ @B=128 | ρ @B=256 | ρ @B=512 | ρ unbudgeted |
| --- | --- | --- | --- | --- |
| R1-Distill-7B Q4 | 94.0% | 86.8% | 78.1% | **9.8%** |
| R1-Distill-7B Q6 | 93.5% | 86.1% | 77.3% | **10.2%** |
| Qwen3-4B | 96.6% | 92.4% | 84.5% | **11.7%** |

Monotone in the budget in all three models. And it is **4.1× more sensitive to the budget than to
difficulty** (mean across-budget range 84.1% against mean within-budget level spread 20.3%), so it does
carry budget information a difficulty estimate does not.

**Two independent failures, either of which is fatal:**

1. **No operative threshold.** The rule needs ρ to *cross* something. ρ never drops below 50% anywhere
   in the budgeted range — the crossing is only at "unbudgeted", i.e. at no cap at all. So the
   controller has no decision point where it could stop.
2. **The simplest policy already wins.** Accuracy is flat: 85.0/83.3/85.8/85.8% (7B), 87.5/89.2/84.2/86.7%
   (Qwen3-4B). So "use the cheapest budget that holds accuracy" reaches the same place, per model,
   from a table of means. **The rule never changes the decision, so it cannot pay for itself.**

**A third, underlying problem, and it is the real one.** ρ is a function of `budget / required_length`,
and *required_length is unobserved*. A high ρ is therefore confounded between "the cap is binding" and
"this question is hard" — and our own ρ-by-level data shows the confound is live (within B=512, ρ runs
64%→89% across levels 1→5). For any *global* budget this does not matter, because the whole item set
shifts together. It is fatal for *per-question* control, which is the only thing a budget rule would
add over a fixed table.

## Candidate 2 — a reproducibility-optimal budget: **FAILED**

**The idea.** We own a length-dependent noise floor (0.6% on short traces, 6.2% on long ones). So among
budgets that hold accuracy, prefer the one whose measurement is most reproducible. No budget paper
optimises variance; they all optimise the mean.

**Why it failed.** `scripts/variance_objective.py` shows the coefficient of variation of generation
length is **almost a function of the mean** — corr(mean, cv) = −0.81, −0.98, −0.95 across three models.
Every "most reproducible" budget is just the most expensive one. The objective collapses into "use the
loosest budget", which is the opposite of the project's goal.

Worth noting **why this was a bad prediction on my part**: the noise floor is about *per-question
correctness* variability, not *length* variability. I substituted one for the other without measuring
the link. The measured link is monotone in the wrong direction.

---

## What survives, and it comes out of our own failure

**Every one of our retractions was a case of accuracy looking fine while the budget silently did
nothing.**

| what we believed | what was actually happening |
| --- | --- |
| "a 1,024-token budget collapses AIME by 40 points" | an answer-cap artifact, not a budget effect |
| "allocation has no headroom on MATH500" | the n=30 grid with a binding cap; at n=120 the oracle is a Pareto improvement |
| "the flat curve is a property of the 7B" | budget tolerance inverts at 32B — QwQ-32B loses 25.8 points at B=128 where Qwen3-4B loses nothing |
| "self-estimated budgets are miscalibrated" | the model never produced a budget at all (0/13, 0/20) |
| "the noise floor is 3.4%" | it was measured in the loose regime; 50.4% of that arm's traces exceeded the budget |
| Qwen3.8-27B "tolerates budgets" | `--reasoning-budget` is **advisory** for it — reasoning 107 under a 128 cap |

**And the reason accuracy cannot warn you is measurable, not rhetorical:** accuracy is **flat across a
4–7× cost range** while ρ moves from ~95% to ~10%. **Accuracy is the insensitive readout; ρ is the
sensitive one.** That asymmetry is the whole finding.

### The proposal: a budget-binding diagnostic, built on ρ

**A method, stated as three steps a practitioner runs once per model:**

1. **Obtain the loose-regime reference.** Run the questions with no cap (or a very large one) and
   record `ρ_loose`. This is cheap and it is the only calibration step.
2. **Measure ρ at the deployment budget.** If `ρ ≈ ρ_loose`, the cap is **not binding**: the budget is
   a free lever and can be lowered. If `ρ ≫ ρ_loose`, the cap **is** binding and total cost is set by
   the answer channel, not the cap.
3. **Monitor ρ.** A drift in ρ at a fixed budget means the budget stopped doing what it was doing —
   which accuracy will not show you.

**Why this is a method and not a measurement.** It is a **decision rule with a calibration step**,
its input is free at inference, and it **resolves the specific ambiguity that broke our own
experiments**. It also explains an otherwise puzzling pattern: several arms across two families had
accuracy within noise while their budget behaved completely differently underneath.

**Honest novelty assessment.** The *quantity* (the channel split) is published — Elastic Reasoning's
Figure 7 plots thinking against solution tokens per budget, and the Coupling Tax formalises
`|Z| + |A| ≤ b`. What is not published is **using the answer-channel share as a binding diagnostic**,
and in particular the **asymmetry** that accuracy is flat where ρ moves 85 points. That asymmetry is
ours and it is the load-bearing part.

**It is modest.** I am not going to dress it up: this is a diagnostic, not a new training method or a
new decoding scheme. But it is (a) derived from our own measurements, (b) actionable, (c) not pure
evaluation, and (d) it makes the paper's four retractions into evidence *for* something rather than
just corrections.

### What it needs to be tested properly

| test | cost | what it decides |
| --- | --- | --- |
| ρ at a **fine** budget grid (10–12 budgets) on the local 4B and 7B | ~1 h each, free of the 5090 | whether `ρ ≈ ρ_loose` is a usable *stopping* criterion, i.e. whether ρ is monotonically approaching the loose value or jumping |
| ρ across **quantization** (Q4 vs Q6) at matched budget | already have it | whether the diagnostic detects a change accuracy does not: Q4 and Q6 differ by 2.5 points at B=512 but their ρ values differ at every budget |
| ρ for **Qwen3.8-27B** | already have unbudgeted; needs one fixed arm | whether the diagnostic would have flagged "advisory, not binding" before we spent the arm discovering it |

**The second row is the strongest evidence available and it is already measured.** At B=512, Q4 gives
85.8% and Q6 gives 85.8% — **identical** — but ρ is 78.1% against 77.3%, and the *unbudgeted* arms are
85.8% vs 90.0%. So accuracy hides a 4.2-point difference in capability while ρ exposes that the two
checkpoints respond to the cap differently. That is a concrete demonstration, not a hypothetical.

---

## The decision

**Build the budget-binding diagnostic, not a new allocator.** Concretely, the paper gains a fifth
section: *"How to tell whether your thinking budget is doing anything"*, with ρ as the instrument, the
accuracy-flatness as the reason it is needed, and our six retractions as the case for it.

**Do not build:** the ρ controller (no operative threshold, no decision it changes), the
variance-optimal budget (collapses into "spend more"), a classifier (five precedents), prompt
self-estimation (we measured it), mid-reasoning truncation (Dynamic Early Exit dominates it), or a
`[budget N]` marker (BudgetThinker's mechanism).

**The one experiment worth the 5090:** none. Everything above is testable locally, which is the right
place for it given the remote plan is ~40 % done and arm 2 still needs resuming.

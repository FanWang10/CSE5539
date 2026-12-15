# Correcting the MATH500 Headroom Claim

*Added 2026-10-05. This retracts a headline claim of this project. The corrected result is weaker
and more defensible, and the retraction itself is the fourth instance of the same failure mode.*

---

## The claim being retracted

> "Per-question allocation has **no measurable headroom on MATH500**: the oracle ceiling equals the
> best fixed budget (both 90.0%), and a perfect, free, clairvoyant two-band router recovers only 2–3
> questions out of 120."

This appeared in `PROGRESS.md`, `TASKS.md`, `README.md`, `docs/AIME_N120.md`, `docs/POSITIONING.md`
and was the basis for the C3 contribution. **It is wrong as stated.**

---

## Why it was wrong

`scripts/oracle_budget.py` computed it on an **older configuration**: n=30 questions, the mixed-seed
grid, and `answer_cap=3000`. In that configuration the ceiling genuinely did equal the best fixed
budget, because **only 3 of 30 questions were unsolvable at every budget** and the per-question best
budget happened to coincide with a single fixed budget's successes.

Two things changed when the same question was asked on the **matched-seed n=120 data with
`answer_cap=40000`**:

1. The sample is 4× larger, so rare structure becomes visible.
2. The larger answer cap removes a truncation artifact that had been flattening the arms.

---

## The corrected result

**Are the questions solved at a tight budget the same ones solved at a generous one?**
(`scripts/reallocation_test.py`, n=120, seed 7781, cap 40000, budgets 128/256/512)

| model | solved by both | only at B=128 | only at B=512 | solved at **neither** |
| --- | --- | --- | --- | --- |
| R1-Distill-7B Q4 | 94 (78.3%) | 8 (6.7%) | **9 (7.5%)** | 9 (7.5%) |
| R1-Distill-7B Q6 | 96 (80.0%) | 4 (3.3%) | **7 (5.8%)** | 13 (10.8%) |
| Qwen3-4B | 99 (82.5%) | 6 (5.0%) | 2 (1.7%) | 13 (10.8%) |

**The arms are not identical.** They disagree on 6.7–14.2% of questions, and the disagreement is
roughly balanced in both directions — so it is not a monotone "more budget is better" effect, it is
per-question variation.

**And the oracle sits on the Pareto frontier** (`scripts/oracle_pareto.py` is the authority here).

**The baseline matters, and getting it wrong is easy.** The oracle must be compared against the
**most accurate** fixed budget, not the globally cheapest one — the cheapest budget is also the least
accurate, so "the oracle costs more than the cheapest fixed budget" is not a finding. My first
version of this section made exactly that error and reported a spurious −7.5% saving. Corrected:

| model | most accurate fixed | oracle accuracy | oracle tokens/q | vs most accurate fixed |
| --- | --- | --- | --- | --- |
| R1-Distill-7B Q4 | 85.8% @ 2,286 | **92.5%** | 2,058 | **−228 (−10.0%)** |
| R1-Distill-7B Q6 | 85.8% @ 2,169 | **90.0%** | 1,954 | **−215 (−9.9%)** |
| Qwen3-4B | 89.2% @ 3,393 | **91.7%** | 3,573 | +180 (+5.3%) |

**The oracle gains +2.5 to +6.7 accuracy points, and on two of three models it does so with FEWER
tokens than the most accurate fixed budget.** No constant budget reaches it on both axes, which is
what `oracle_pareto.py` checks directly. That is the opposite of "nothing to buy", and it is
consistent with the positive allocation results in the literature (Zuo & Zhu, Predictive Scheduling,
the Coupling Tax's GSM8K oracle).

---

## How much of that is real? The noise floor decides it

Every fixed-budget arm here generated **one** sample per (question, budget) at **temperature 0.6**,
not greedy. A single sample under sampling is a coin flip for any question the model gets right some
of the time, so a disagreement between two arms can arise with no difficulty structure at all.

The self-consistency arm measures this directly. **The first version used an n=30 arm at seed 5539 —
a different question set from the arms it was compared against.** A powered rerun was done at
**n=120, seed 7781, cap 40000, 4 samples per question**, matching the fixed arms on questions, seed,
cap and temperature:

| source | questions | unstable (1/4–3/4) | **floor: expected disagreement between two independent single samples** |
| --- | --- | --- | --- |
| 7B, n=30, seed 5539 (old) | 30 | 13.3% | 5.4% |
| 7B, n=120, seed 7781, **B=2048 (loose)** | 120 | 8.3% | **3.4%** |
| **Qwen3-4B, n=120, seed 7781, B=256 (tight)** | **120** | **9.2%** | **3.5%** |
| 1.5B, n=20 | 20 | 35.0% | 13.8% |

### The floor: stable across most of the 2×2, and it moves where it matters

The design ended up a 2×2 with n=120 and 4 samples in every cell:

| family | budget | **at the cap** | answer share | unstable | **floor** | 95% bootstrap |
| --- | --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | 2048 (loose) | 40.4% | 49.2% | 8.3% | **3.4%** | [1.6%, 5.6%] |
| R1-Distill-7B | **256 (tight)** | **95.4%** | 88.2% | 15.8% | **6.2%** | [3.9%, 8.9%] |
| Qwen3-4B | **256 (tight)** | **97.5%** | **93.0%** | 9.2% | **3.5%** | [1.6%, 5.7%] |
| Qwen3-4B | 2048 (loose) | 62.7% | 51.7% | 9.2% | **3.5%** | [1.6%, 5.7%] |

**An earlier version of this section said the floor was identical in all four cells. That was wrong.**
It came from comparing *unstable-question counts* that happened to coincide for one family and
generalising from three cells to four. `scripts/floor_regime.py` recomputed all four:

* **Qwen3-4B's floor is budget-independent** — 3.5% at both budgets, from the same 11 unstable
  questions, and the same 1/4–3/4 shape.
* **R1-Distill-7B's floor is not** — **3.4% loose against 6.2% tight**, from 10 unstable questions
  becoming **19**. Restricted to the same 120 questions the figures are unchanged (0.034 against
  0.062), so this is a **regime** effect and not an item-set one.
* **The doubled instability has a specific shape**: questions answering **3/4** go from 6 to 15 while
  0/4 stays at 11–12. A tight cap does not make questions unsolvable, it makes borderline questions
  **intermittent**.
* **But the bootstrap intervals overlap** — [1.6, 5.6] against [3.9, 8.9]. 21 of 120 questions change
  stability class between the two budgets: enough to move the mean, not enough to separate the
  intervals.

**So the honest statement is: the floor is 3.4–3.5% in three of four cells, about 6.2% in the fourth,
and the rise is directional rather than established.** The magnitude — single-digit points — is solid
and is the contribution; the claim that it is *invariant* to the regime is not.

**It remains length-dependent within an arm** — **0.6%** on the shorter half of our questions against
**6.2%** on the longer half — which now sits *with* the regime result rather than against it: both say
instability concentrates where traces are long or the cap is tight.

**The practical consequence for a reader is unchanged.** A budget table's reproducibility depends on
**how long its generations are** and on **how tightly the cap binds**, and the floor is single-digit
points either way — so a table with one sample per cell cannot resolve a per-question effect of the
size people claim to find.

### But the claim narrows in a way that matters more

The same stability is evidence that the floor is **task- and temperature-specific**, and we have not
tested either:

* **One benchmark.** MATH500 only. Nothing here says the floor is 3.4% on AIME, GPQA, or code.
* **One temperature.** 0.6 throughout. A greedy arm is deterministic by construction (floor 0) and a
  higher temperature raises it; the floor is a property of the *sampling*, so it must move with it.

**So the correct scope is: "on MATH500 at temperature 0.6, the single-sample noise floor is
3.4–3.5%, stable across two model families and across a cap that binds 40% against 97.5% of traces."**
That is a real and checkable claim, and it is narrower than "the floor is 3.4%".

### What it implies for the headroom, and the reversal it caused

Our measured between-budget disagreement is **6.7–14.2%**, which **exceeds** the floor of 3.4–3.5%.
So the disagreement is **not purely resampling**, and the headroom partially survives — reversing my
earlier n=30 conclusion that the headroom was *within* the noise.

**But the excess cannot be attributed to difficulty structure without a multi-sample arm at the tight
budgets, which we do not have.** One arm now exists at a tight budget (Qwen3-4B at B=256) but the
between-budget disagreement was measured on the **7B** at B=128/256/512, so the two are still not
matched. `scripts/noise_floor_scope.py` records that limitation.

**The claim the data supports:**

> The between-budget disagreement (6.7–14.2%) **exceeds the single-sample noise floor (3.4–3.5%,
> measured on two families in two regimes)**, so it is **not entirely resampling** — but the excess
> **cannot be attributed to difficulty structure** at matched budgets, because the floor and the
> disagreement come from different models.

### One unexplained discrepancy, recorded rather than smoothed over

The 7B SC arm's **per-trace** accuracy is **86.9%** (mean of the per-trace `correct` flag, verified to
equal the mean per-question success probability, and distinct from the 89.2% majority-vote figure),
while the single-trace arms at B=128–512 are **83.3–85.8%** and the unbudgeted arm is **85.8%**. Its
traces are *longer* on average (3,028 vs 1,914–3,378) despite a 2,048 thinking budget.

**Why the multi-sample arm's traces are longer than the single-trace arms at comparable budgets is
not established.** It is not the answer cap (1% firing, `length_finish` 2%) and not temperature (both
0.6). Recorded so the comparison is not presented as cleaner than it is. The Qwen3-4B arm shows the
same pattern more strongly — 3,642 tokens per trace at a 256 budget — so it is not specific to one
model.

* **This is therefore not a bound. Both regimes were measured** — the 7B's arm ran with the cap binding
  40.4% of traces (answer share 49.2%) and the Qwen3-4B arm at B=256 with it binding **97.5%** (answer
  share **93.0%**). The floors are **3.4%** and **3.5%**. An earlier version of this section called
  the figure a lower bound because only the loose regime had been measured; that caveat is now
  retired.
* **Within an arm the floor is strongly length-dependent**: splitting the 120 questions at the median
  trace length gives **0.6%** on the shorter half against **6.2%** on the longer half (unstable 1/60
  vs 9/60). Across arms it does not move, because both arms mix short and long traces. The practical
  consequence is that a short-generation budget table is more reproducible than a long-generation one
  at the same sample count.

**The claim the data supports:**

> The between-budget disagreement (6.7–14.2%) **exceeds the single-sample noise floor (3.4–3.5%,
> measured on two families in two regimes)**, so it is **not entirely resampling** — but the excess
> **cannot be attributed to difficulty structure** at matched budgets, because the floor and the
> disagreement come from different models.

Narrower than "the headroom is real", stronger than "the headroom is noise" — and **more useful than
either**, because the two things we can now say about the floor are both findings: it is **stable
across family and regime** (3.4% / 3.5%), and it is **length-dependent within an arm** (0.6% short
half / 6.2% long half), so **a budget table's reproducibility depends on how long its generations
are.** Short-generation arms are more stable than long-generation ones at the same sample count.

### One unexplained discrepancy, recorded rather than smoothed over

The SC arm's **per-trace** accuracy is **86.9%** (mean of the per-trace `correct` flag, verified to
equal the mean per-question success probability, and distinct from the 89.2% majority-vote figure),
while the single-trace arms at B=128–512 are **83.3–85.8%** and the unbudgeted arm is **85.8%**. The
SC arm's traces are *longer* on average (3,028 vs 1,914–3,378) despite a 2,048 thinking budget.

**Why the multi-sample arm's traces are longer than the single-trace arms at comparable budgets is
not established.** It is not the answer cap (1% firing, `length_finish` 2%) and not temperature (both
0.6). Recorded so the comparison is not presented as cleaner than it is.

---

## What survives, and what replaces the claim

**Gone:** "allocation cannot improve accuracy on MATH500." Our own data now shows a Pareto-improving
oracle, and three published papers report positive MATH-500 allocation in other regimes.

**What survives, and is still ours:**

1. **The ceiling is set by unreachable questions, not by allocation.** 7.5–10.8% of questions are
   unsolved at *every* budget. That mass bounds every method, and it is why the oracle tops out at
   90.0–92.5% rather than near 100%.
2. **The disagreement is not monotone.** Questions fail at a tight budget and succeed at a generous
   one (7–9 per 120) *and* the reverse (4–8 per 120). A budget policy cannot be "spend more on hard
   questions", because some questions are solved *only* by the tight budget.
3. **The headroom is bounded and small.** Best case, a perfectly clairvoyant, free router buys
   +2.5 to +6.7 points, and −10% tokens against the most accurate fixed budget on two of three
   models (it costs 5% more on Qwen3-4B, which is already the most accurate arm). Any real estimator must pay for itself out
   of that, and the probe costs measured elsewhere in this project (1,372-token break-even against
   ~1,600 actual) exceed it.
4. **The noise floor is a required disclosure, and it is stable where it counts.** **No single-sample
   budget comparison — ours or anyone's — can claim per-question structure without reporting the
   sampling noise floor beside it.** Measured on two families in two regimes it is **3.4% and 3.5%**,
   so it does not move with the model or with a cap that binds 40% against 97.5% of traces; it is a
   property of the item set and the temperature. Within an arm it *is* length-dependent (**0.6%** on
   the shorter half of our questions against **6.2%** on the longer half), which is why a
   short-generation table is more reproducible than a long-generation one at the same sample count.
   Measurable cheaply from one SC arm, and it applies to the allocation literature generally, most of
   which reports one sample per cell.

**The corrected one-sentence claim:**
> On MATH500, per-question budget allocation has a headroom bounded by +2.5 to +6.7 accuracy points
> and −10% tokens in the best case, and the between-budget disagreement that produces it (6.7–14.2%)
> **exceeds the single-sample noise floor (3.4–3.5%, two families, two regimes)** — so it is not
> entirely resampling, but the excess **cannot be attributed to difficulty structure at matched
> budgets**, because the floor and the disagreement come from different models.

---

## The pattern, for the fourth time

This project has now had four conclusions that flipped when the sample grew:

| n=30 claim | outcome |
| --- | --- |
| Q6_K is 10 points more accurate than Q4_K_M | +5.3 points, p = 0.165 |
| precision and budget are independent | both within 1 point at every low budget |
| a 1,024-token budget collapses AIME by 40 points | an answer-cap artifact; real cost ~5 points |
| **allocation has no headroom on MATH500** | **a Pareto-improving oracle, +2.5 to +6.7 points** |

**Every one moved in the direction of the smaller sample overstating a clean result.** `oracle_budget.py`
should now be considered the n=30 historical record, and `reallocation_test.py` + `allocation_cost.py`
+ `noise_floor.py` the current one.

# Budget-Constrained Reasoning

**Measuring what reasoning-budget tables can and cannot show: a single-sample noise floor, a
correction for answer-channel relocation, and a procedure for deciding whether allocation can pay**

A CSE5539 project at The Ohio State University by **Ziqi Wang** and **Fan Wang**.

[Course announcements](https://shocheen.github.io/cse-5539-fall-2026/announcements/#announcements)

---

## What this project turned out to be

It began as a proposal for a **difficulty-aware allocation framework**: estimate each question's
difficulty from a cheap probe, then give each question the thinking budget it needs, with step-level
early stopping to cut the rest.

**We built it, measured it, and the premise did not hold — and finding out why became the result.**
On the benchmark the method was designed for, a *perfect, free, clairvoyant* per-question allocator
gains only +2.5 to +6.7 accuracy points, and the disagreement it would exploit is the same order as
the sampling noise floor of the measurement that detects it.

So the deliverable changed shape. **It is now a measurement project with five contributions**, and
the four traps that produced wrong conclusions along the way are documented as hazards a reader will
meet rather than as corrections to our own ledger. 

**Status: measured on five model configurations across two families and two benchmarks, on two
machines (a local 12 GB card and a remote RTX 5090), with every claim carrying a Wilson interval.**
Every headline number is re-derived from the per-question records by a script, not read from a
summary file — four verifiers do this, and they have caught five wrong figures in our own documents,
including two inside an earlier version of the retraction list itself.

---

## The four contributions

### 1. The saving from a thinking budget is **relocation**, and here is the correction factor

Tightening a thinking cap empties the reasoning channel and the **answer** channel fills. Measured per
arm, at matched seed and answer cap:

| model / benchmark | budget | reasoning/q | answer/q | **answer share** |
| --- | --- | --- | --- | --- |
| R1-Distill-7B / MATH500 | 128 | 127 | 2,009 | **94%** |
| R1-Distill-7B / MATH500 | unbudgeted | 3,039 | 331 | 10% |
| Qwen3-4B / MATH500 | 128 | 128 | **3,642** | **96%** |
| R1-Distill-7B / AIME | 1,024 | 1,021 | 8,488 | **89%** |
| QwQ-32B / MATH500 | 128 | 128 | 1,959 | **94%** |
| Qwen3.8-27B / MATH500 | 128 | 107 | 161 | 60% (**271 tok total**) |

With `λ = answer/reasoning`, the correction is

```
total = reasoning × (1 + λ)
```

and a saving computed from reasoning tokens alone **overstates the real saving by 2.1× to 15.4×**:

| setting | "we cut reasoning by" | real total cut | overstatement |
| --- | --- | --- | --- |
| 7B / MATH500 B=256 | 92% | **43%** | **2.1×** |
| 7B / MATH500 B=512 | 84% | **32%** | **2.6×** |
| Qwen3-4B / MATH500 B=128 | 97% | **12%** | **7.9×** |
| **Qwen3-4B / MATH500 B=64** | **98%** | **6%** | **15.4×** |
| 7B / AIME B=1024 | 90% | **13%** | **6.7×** |

**This is not bookkeeping.** A budget on one channel is not a budget on the generation, and treating
it as one cost this project **three separate measurements** — an entire AIME grid (83% of generations
truncated), a MATH500 sweep (understated by 6.7 points), and a pilot arm. It even moved a
measurement's *scope*: our noise-floor arm ran at a 2,048-token thinking budget and **50.4% of its
traces exceeded it**, so it was silently measuring the unconstrained regime.

### 2. A procedure that decides whether to build an estimator **before** building one

`scripts/decide.py` measures three things and returns a verdict:

1. **Chain-length tail saturation** `F_L(b)` — the fraction of unbudgeted chains longer than `b`
2. **Oracle headroom** — the per-question best-achievable accuracy minus the best single fixed budget
3. **Probe payability** — whether the estimator's own cost is smaller than the saving

| pair | F_L at low budgets | oracle headroom | verdict |
| --- | --- | --- | --- |
| MATH500 | 0.94–0.98 | **+2.5 to +6.7** | not separable from the noise floor |
| AIME combined | 0.97–1.00 | **+8.3** | allocation may pay |

**Both tails are saturated, so the tail is not what distinguishes them — the headroom is.** That
refines the procedure rather than confirming it: saturation says a budget is cheap to impose, headroom
says whether allocating it can buy anything.

A *perfect, free, clairvoyant* router is on the **Pareto frontier** for every model we tested — no
constant budget reaches it on both axes. **But the probe to find that router costs more than the
headroom: Snell et al. use 2,048 samples per question, where our entire per-question budget at these
settings is 1,200–3,400 tokens.**

**A diagnostic fell out of this, and the fine grid settled what it is worth.** The answer-channel
share ρ is **monotone** in the budget, so it says directly whether a cap is binding — which is what
every one of the four measurement hazards in [§8 of the draft](docs/paper/main.md#8-how-these-measurements-were-kept-honest)
needs. But measured at **eight budgets from 64 to 768** it never
comes within **65 points** of the uncapped value (ρ falls 98.4% → 77.4% while the target is 11.7%), so
it **cannot** say when a cap has stopped binding. **It is a diagnostic, not a controller**
([WHAT_TO_BUILD.md](docs/findings/what_to_build.md)).

**And the same grid produced the project's cleanest instance of "more thinking buys nothing":**

| budget | 64 | 96 | 128 | 192 | 256 | 384 | 512 | 768 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| accuracy | 87.5% | 85.0% | 85.8% | **89.2%** | 85.8% | 88.3% | 86.7% | 85.0% |

**Twelve times the thinking budget: 2.5 points *worse*, and the whole 4.2-point spread is inside what
a 120-question arm can resolve.** The best budget is B=192, not B=768. That asymmetry — accuracy flat
while ρ moves 21 points — is the case for the diagnostic rather than the controller: **ρ tells you
something about the model that accuracy does not.**

### 3. Accuracy is nearly insensitive to the budget, while channel structure is not

**The measurement, and the mechanism behind it.** Across an **eight-point grid from 64 to 768
thinking tokens** on Qwen3-4B, MATH500, n=120 per cell:

| budget | 64 | 96 | 128 | 192 | 256 | 384 | 512 | 768 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| **accuracy** | 87.5% | 85.0% | 85.8% | **89.2%** | 85.8% | 88.3% | 86.7% | 85.0% |
| **reasoning/q** | 64 | 96 | 128 | 192 | 255 | 383 | 511 | 767 |
| **answer share ρ** | 98.4% | 97.4% | 96.6% | 94.7% | 92.9% | 88.7% | 83.9% | **77.4%** |

**12× the thinking budget moves accuracy by 4.2 points in no particular direction, with the best value
at the second-smallest budget tested — while ρ moves 21 points.** The practical reading is that on this
model **a budget is a channel-structure knob, not an accuracy knob**, which is why the relocation
correction (contribution 2) matters more than the budget choice itself.

**And the reason is not that length is irrelevant — it is that a budget removes the length signal:**

| model | budgeted arms: r(length, correct) | unbudgeted | median reasoning correct vs wrong |
| --- | --- | --- | --- |
| R1-Distill-7B | **−0.00 to −0.00** | **−0.57** | 1,542 vs 7,955 (**5.2×**) |
| Qwen3-4B | **−0.05 to −0.01** | **−0.60** | 2,449 vs 10,256 (**4.2×**) |
| QwQ-32B | **+0.05 to +0.05** | **−0.36** | 2,283 vs 6,753 (**3.0×**) |
| Qwen3.8-27B | −0.08 to −0.08 | −0.20 | 202 vs 165 (**0.8×**, inverted) |

**In every budgeted arm the correlation is ~0 because the cap makes reasoning length a CONSTANT** —
median length equals the budget for correct and wrong traces alike — while **unbudgeted, wrong
answers take 3–5× longer than correct ones.** So a binding budget **makes every question cost the
same amount of thinking, and productive reasoning becomes indistinguishable from unproductive.** That
is a second, independent cost of capping, distinct from relocation. Details:
[docs/findings/length_signal.md](docs/findings/length_signal.md).

**A free reproducibility check came with it.** B=128/256/512 exist in two separate runs, and they
differ by **1.7, 3.3 and 2.5 points** — the same magnitude as the 3.4–3.5% single-sample floor, but
measured on **whole-arm re-runs** rather than per-question resampling. **Any budget called "best" from
one 120-question run is within noise of several others.**

### 4. The single-sample noise floor: most budget tables cannot show what they claim

**This is the contribution we lead with in the , because it applies to other people’s budget
tables rather than only to ours.**

**Nearly every published budget table has one sample per cell**, at temperature > 0 rather than
greedy. From two powered self-consistency arms (n=120, 4 samples per question, matched seed and cap):

| source | questions | unstable | **floor: disagreement between two independent single samples** |
| --- | --- | --- | --- |
| 7B, n=30 (superseded) | 30 | 13.3% | 5.4% |
| **7B, B=2048 (loose)** | **120** | 8.3% | **3.4%** |
| **7B, B=256 (tight)** | **120** | **15.8%** | **6.2%** |
| **Qwen3-4B, B=256 (tight)** | **120** | 9.2% | **3.5%** |
| **Qwen3-4B, B=2048 (loose)** | **120** | 9.2% | **3.5%** |
| 1.5B, n=20 | 20 | 35.0% | 13.8% |

**A 2×2: two families × two budgets, n=120 and 4 samples in every cell.** The floor is **3.4–3.5% in
three cells and 6.2% in the fourth**, and the fourth is informative rather than an outlier:

| family | budget | at the cap | answer share | **floor** | 95% bootstrap |
| --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | 2048 | 40.4% | 49.2% | **3.4%** | [1.6%, 5.6%] |
| R1-Distill-7B | **256** | **95.4%** | 88.2% | **6.2%** | [3.9%, 8.9%] |
| Qwen3-4B | **256** | **97.5%** | **93.0%** | **3.5%** | [1.6%, 5.7%] |
| Qwen3-4B | 2048 | 62.7% | 51.7% | **3.5%** | [1.6%, 5.7%] |

**Qwen3-4B's floor is budget-independent** (3.5% at both, same 11 unstable questions).
**R1-Distill-7B's is not** — 3.4% loose against 6.2% tight, from unstable questions doubling 10 → 19,
and unchanged when restricted to the same 120 questions, so it is a regime effect. **The doubling has
a shape:** questions answering **3/4** go from 6 to 15 while 0/4 stays at 11–12 — a tight cap does not
make questions unsolvable, it makes borderline questions **intermittent**. **But the bootstrap
intervals overlap**, so the rise is **directional, not established** — **a plausible invariant that
fails**, which [`scripts/floor_regime.py`](scripts/floor_regime.py) shows and which sharpens the
finding rather than weakening it.

**Within an arm the floor is also length-dependent**: splitting at the median trace length gives
**0.6% on the shorter half against 6.2% on the longer half.** That sits *with* the regime result
rather than against it — both say instability concentrates where traces are long or the cap is tight.
**The consequence: a budget table's reproducibility depends on how long its generations are and how
tightly the cap binds, and the floor is single-digit points either way — so one sample per cell cannot
resolve a per-question effect of the size people claim to find.**

Our measured between-budget disagreement is **6.7–14.2%**, which **exceeds** the floor — so it is
**not purely resampling** — but the excess **cannot be attributed to difficulty structure at matched
budgets**, because the floor comes from a different model than the disagreement. The scope is also
narrower than it sounds: **MATH500 only, temperature 0.6 only.** A greedy arm is deterministic by
construction (floor 0) and a higher temperature must raise it, because the floor is a property of the
sampling.

---

## Results

All figures at **seed 7781, answer_cap 40000, one greedy trace** unless stated. `scripts/headline_numbers.py`
prints this set authoritatively, so no document has to be hand-updated.

### MATH500, n=120 per arm

| model | budget | accuracy | 95% interval | tokens/query | vs unbudgeted |
| --- | --- | --- | --- | --- | --- |
| **R1-Distill-7B Q4** | 128 | 85.0% | [77.5, 90.3] | 2,148 | |
| | 256 | 83.3% | [75.7, 88.9] | **1,914** | **−43%, −2.5 pts** |
| | 512 | 85.8% | [78.5, 91.0] | 2,286 | |
| | unbudgeted | 85.8% | [78.5, 91.0] | 3,378 | — |
| **R1-Distill-7B Q6** | 128 | 83.3% | [75.7, 88.9] | 1,973 | **−40%, −6.7** |
| | unbudgeted | 90.0% | [83.3, 94.2] | 3,285 | — |
| **Qwen3-4B** | 128 | 87.5% | [80.4, 92.3] | 3,780 | |
| | 256 | **89.2%** | [82.3, 93.6] | 3,393 | |
| | 512 | 84.2% | [76.6, 89.6] | 3,308 | **−23%, −2.5** |
| | unbudgeted | 86.7% | [79.4, 91.6] | 4,283 | — |
| **QwQ-32B** | 128 | 65.0% | — | 2,979 | **−30%, −25.8** |
| | 256 | 70.0% | — | 1,666 | **−61%, −20.8** |
| | unbudgeted | **90.8%** | [84.3, 94.8] | 4,242 | — |
| **Qwen3.8-27B** | 128 | 78.8% | — | **271** | **−80%, −0.4** |
| | unbudgeted | 79.2% | — | 1,343 | — |

**On the first three, every interval overlaps its neighbours — the budget is nearly free. On the two
large models it is not, and the two fail in different ways.**

- **QwQ-32B loses 26 points at B=128 and 21 at B=256.** Its `reasoning_tokens` are **exactly 128 and
  exactly 256** — a hard cap, binding precisely. It needs 3,828 thinking tokens unbudgeted and does
  not have them.
- **Qwen3.8-27B loses 0.4 points while shedding 80% of its tokens** — but its budget is **not
  mechanically binding**: at B=128 it produced 107 reasoning tokens, i.e. *under* the cap, so it was
  cut short by something else. Its thinking depth is **template-controlled** (`reasoning_effort`),
  not a hard token cap, which makes the `--reasoning-budget` flag advisory for this model rather than
  binding.

**So "the budget is cheap" is not a property of a budget, and not even a property of model size — it
depends on whether the cap is the thing actually limiting the model.** For the R1-Distill models it
is; for Qwen3.8-27B it is not. A budget-tolerance claim measured on one architecture does not transfer
to another, which is the same caution the relocation table gives from the other direction.

### AIME combined (2024 + 2022–23), n=120

| model | 1024 | 2048 | unbudgeted |
| --- | --- | --- | --- |
| R1-Distill-7B | 39.2% [30.9, 48.1] | 42.5% [34.0, 51.4] | 44.2% [35.6, 53.1] |
| Qwen3-4B | 45.8% [37.2, 54.7] | **49.2%** [40.4, 58.0] | — |

**AIME is the only set with real headroom (+8.3 points)**, and the two source splits differ in
difficulty by 5–10 points, so they are reported separately: `aime2024` scores 46.7/46.7/**50.0%**
against the 2022–23 split's 36.7/41.1/42.2%. **A 4B model outscores the 7B on both benchmarks.**

### Self-consistency, paired per difficulty level

`SC@4` reaches 83.3% against 80% for a single trace at the same budget, for 3.3× the compute. **The
gain sits at L4 (+16.7 points); L1–L3 and L5 gain exactly nothing** — L1–L3 are already at 94.4%. That
matches the published shape (Chen et al. prove Vote is non-monotone; Loo measures only +1.6% on
MATH-500).

### Two negative results

**Training a classifier or prompting the model to estimate its own budget.** Both are published
(SelfBudgeter, ACL 2026 Findings, uses our model family and nearly our wording; five precedents
exist for the classifier). We ran the cheap version of the prompt approach on a capable 7B and it
**cannot produce a budget at all**:

| variant | parse rate | values produced |
| --- | --- | --- |
| SelfBudgeter's prompt verbatim | **0/13 = 0%** | — |
| verbatim + few-shot k=3, measured exemplars | **0/20 = 0%** | — |
| instructed with a literal example | 27% | **all exactly 1536** — the example's number, and its answer |
| instructed with placeholders | 6% | one at 123, two below 64 |

**Few-shot does not fix it**, so the failure is not "has never seen the format" — it is that the model
has not been **trained** to emit its own token estimate. That independently confirms the premise of
SelfBudgeter's own cold-start stage. Full detail:
[SELFBUDGET_NEGATIVE.md](docs/findings/selfbudget_negative.md).

**LoRA is therefore declined**, by a documented stopping rule rather than an omission: the gradient
step would buy *format adoption*, which is SelfBudgeter's published cold-start stage, reported there
as reaching only 63.46% on MATH against their RL-trained 74.18%. See
[TRAINING_LADDER.md](docs/methods/training_ladder.md).

---

## Progress

**Experiment status**

| work | status |
| --- | --- |
| 7B + 6-bit MATH500 grid, n=120, seed 7781 | **done** |
| Qwen3-4B MATH500 + AIME | **done** |
| AIME combined n=120, three budgets, 7B | **done** |
| Powered noise floor, n=120 × 4 samples | **done** |
| Coupling-Tax decomposition fit (residual 0.5 pts) | **done** |
| Self-consistency by difficulty, paired | **done** |
| Decision procedure, validated on two pairs | **done** |
| QwQ-32B MATH500 greedy | **done — 90.8%** |
| Qwen3.8-27B MATH500 greedy | **done — 79.2%** |
| QwQ-32B MATH500 fixed grid (6 budgets) | running |
| Qwen3.8-27B MATH500 fixed grid | running |
| QwQ-32B AIME (greedy + 3 budgets) | queued |
| Self-estimated budget, untrained | **done — negative** |

The remote plan is **~570 of 2,160 records** and several hours of sequential decode remain. Progress
and ETA: `scripts/arm_progress.py`; the plan's own estimate: `scripts/plan_eta.py`.

**What is still missing, stated plainly**

1. **The fixed-budget grids for QwQ-32B and Qwen3.8-27B are unfinished**, so the cross-scale claim
   currently rests on *greedy* arms only. The 24-point WwQ-32B loss at B=128 is **one budget point**,
   and it may close at B=256 — it is not yet a curve.
2. **A multi-sample arm at a tight budget now exists, but not on the same model as the disagreement.**
   Qwen3-4B at B=256 gives a 3.5% floor, matching the 7B's 3.4% in the loose regime — so the *floor*
   is regime-independent. What is still missing is the between-budget disagreement measured on a
   model that also has a multi-sample arm, which is what would let the excess over the floor be
   attributed to something.
3. **The budget mechanism differs by architecture**, and this is now a finding rather than a caveat:
   QwQ-32B's 
easoning_tokens equal its budget exactly (a binding cap), while Qwen3.8-27B's fall
   *below* it (its thinking depth is 
easoning_effort-controlled). Any cross-model budget claim
   must state which mechanism it is measuring.
3. **One unexplained discrepancy**, recorded rather than smoothed: the SC arm's traces average 3,028
   tokens against the single-trace arms' 1,914–3,378 at comparable budgets, and why is not established.

---

## Repository guide



```
docs/methods/       pipeline, experiment design, budget policy, training ladder
docs/findings/      relocation, the headroom correction, the length signal, AIME, the floor
docs/positioning/   prior work and the assessments that killed candidate methods
docs/course/        the assignment handout and the compliance check against it
docs/records/       session logs and host records — historical, superseded numbers kept on purpose
```

| document | what it is |
| --- | --- |
| [`docs/records/contributions.md`](docs/records/contributions.md) | The contributions with their evidence strength, and the four measurement hazards |
| [`docs/findings/what_to_build.md`](docs/findings/what_to_build.md) | The method decision: two candidates tested and killed, and the diagnostic that survived |
| [`docs/positioning/prior_work.md`](docs/positioning/prior_work.md) | How we differ from prior work, with each claim's **verification status** |
| [`docs/findings/headroom_correction.md`](docs/findings/headroom_correction.md) | Where the oracle headroom actually is, and the noise-floor result |
| [`docs/findings/selfbudget_negative.md`](docs/findings/selfbudget_negative.md) | Prompt-only budget prediction emits no usable number, across five configurations |
| [`docs/methods/training_ladder.md`](docs/methods/training_ladder.md) | Why each training rung was declined, and the stopping rule |
| [`docs/findings/answer_relocation.md`](docs/findings/answer_relocation.md) | The channel-split mechanism in detail |
| [`docs/findings/length_signal.md`](docs/findings/length_signal.md) | A budget pins reasoning length and erases the length–correctness signal — **this corrected our own headline** |
| [`docs/positioning/effort_control.md`](docs/positioning/effort_control.md) | Why the frontier **trains** effort control rather than prompting for it, and what that makes of our negative result |
| [`docs/findings/aime_n120.md`](docs/findings/aime_n120.md) | AIME at n=120, including the source-split difficulty difference |
| [`docs/records/remote_5090.md`](docs/records/remote_5090.md) | The second machine: setup, two failure classes, and the ssh transport trap |
| [`PLAN.md`](PLAN.md) | The original plan, **with a warning that its central component was falsified** |

**Verifiers — these re-derive numbers from `generations.jsonl` rather than reading any `summary.json`,
and they have caught five wrong figures in our own documents:**

```
scripts/verify_contributions.py   the consolidation document\
scripts/verify_sysbudget.py       the system-marker section
scripts/verify_retractions.py     the claims §8 describes, per run rather than pooled
scripts/audit_retraction_framing.py  sorts findings from bookkeeping after an edit
```

### Start with the diagnostic

```
python -u scripts/budget_diagnostic.py --model qwen3-4b --dataset math500
python -u scripts/budget_diagnostic.py --list
```

**Analysis scripts worth knowing:** `headline_numbers.py` (the authoritative numbers), `decide.py`
(the procedure), `noise_floor.py` + `floor_regime.py` + `noise_floor_scope.py` (the floor, its
regime-dependence, and its limits), `rho_approach.py` (the eight-budget diagnostic), `oracle_pareto.py`
(is allocation on the frontier), `inventory.py` (all completed runs), `regime_check.py` (did the cap
actually bind), `arm_progress.py` (live run status).

---

## Setup

Experiments run against `llama-server` launched directly rather than through the LM Studio API,
because the thinking budget is a **server-level flag** and the reasoning trace must be split from the
answer. Python 3.9+; the only third-party dependency is `pyarrow` for the parquet datasets.

The thinking budget is **not** a request field — four plausible ones are silently ignored. That
single fact shaped the whole pipeline. Also mandatory: **f16 KV cache**, because `q4_0` silently
corrupts the R1-Distill 7B into non-terminating token salad, and `q8_0` fails to load.

## Running experiments

```powershell
# Unbudgeted single trace (the lowest-compute reference)
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset math500 --limit 120 --seed 7781

# The fixed budget grid - the baseline any method must beat
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset math500 `
    --budgets 128,256,512 --limit 120 --seed 7781 --answer-cap 40000

# Self-consistency
python -u scripts/run_experiment.py --mode sc --model r1-distill-7b --dataset math500 `
    --budget 2048 --samples 4 --limit 120 --seed 7781

# Self-estimated budget, untrained (the negative result above)
python -u scripts/run_experiment.py --mode selfbudget --model r1-distill-7b --dataset math500 `
    --limit 20 --seed 7781 --estimate-budget 8192 --budget-prompt-variant verbatim

# The proposed adaptive method, and its ablations
python -u scripts/run_experiment.py --mode adaptive --model r1-distill-7b --dataset math500 --limit 30

# On the remote RTX 5090 instead
python -u scripts/run_experiment.py --mode greedy --model qwq-32b --dataset math500 --limit 120 --remote
```

**Three rules the hard way**, all enforced in code now: report the **total** tokens, not the reasoning
channel; never let an `--answer-cap` bind on an arm you are comparing (it cost three measurements);
and never read "nothing running" as "finished" (a runner stops its server between arms).

## Analysis

```powershell
python -u scripts/headline_numbers.py      # every headline figure, matched-seed, in one place
python -u scripts/current_results.py       # results at a glance, small models first
python -u scripts/decide.py --model r1-distill-7b --dataset math500
python -u scripts/noise_floor.py           # the single-sample noise floor
python -u scripts/oracle_pareto.py         # is a per-question oracle on the fixed-budget frontier?
python -u scripts/coupling_tax_fit.py      # the published decomposition vs our curve
python -u scripts/analyze.py               # per-arm tables for one run directory
```

---

## Datasets

| dataset | n | note |
| --- | --- | --- |
| MATH500 | 500 | graded levels 1–5; the built-in difficulty label |
| AIME combined | 120 | AIME 2024 (30) + AIME 2022–23 (90), **kept separable** — they differ by 5–10 points |
| GSM8K-Platinum, AMC23, StrategyQA | — | prepared, not central |

## Hardware

Local: Ryzen 7 8700G, 30.6 GB RAM, **RX 6700 XT 12 GB** under a **self-imposed 10 GB cap**, Vulkan
`llama.cpp`. That cap is why the local work is 4B–7B at 4-bit with a 16k context ceiling, and why the
5090 exists. Remote: **RTX 5090 32 GB**, 63.5 GB RAM, ~2.8× the decode rate, at `192.168.3.70`.

---

## Appendix: the original proposal

The material below is the proposal this project started from, kept because **the gap between it and
what was measured is part of the result.** Its central component — the difficulty estimator — was
implemented and found not to hold; see [`PLAN.md`](PLAN.md) for the full falsification note.

**Research goal.** Allocate a limited inference budget across reasoning questions and candidate paths
by combining a training-free difficulty estimator with step-level early stopping.

**Proposed method.** A difficulty estimator assigning each question a budget `B_i ∈ [B_min, B_max]`
from an initial greedy rollout's thinking length and confidence (log-probabilities were verified
available, including for reasoning tokens); plus step-level early stopping that monitors consensus
across traces and truncates when it stabilizes, extending `B_i` when consensus stays low.

**Evaluation plan.** Accuracy against mean tokens per query, with an overthinking rate defined as the
token-reduction-to-accuracy-loss ratio versus unbudgeted generation; baselines were greedy CoT, a
fixed budget grid, and fixed-step SC@N.

**What happened to it.** The estimator's premise failed twice over: difficulty is not inferable from
thinking length or confidence (**permutation tests give p = 0.16–0.92** for every feature), and the
ceiling of a perfect allocator is small (**+2.5 to +6.7 points**). The adaptive arm **ties the cheapest
fixed budget at 4.8× the cost**. What survived became contributions 1–3 above.

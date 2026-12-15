# Contributions, Evidence, and What Each Is Worth

*Final consolidation, 2026-10-06. Every number here is from a completed run with a `summary.json`;
`scripts/headline_numbers.py` and `scripts/inventory.py` print the authoritative sets. This section
replaces the three-contribution framing in `PROGRESS.md` §14, which was written before four of the
measurement hazards below were identified.*

---

## The claim, in one paragraph

On reasoning benchmarks a model mostly solves, the thinking budget is a lever that **moves work
between output channels rather than removing it** — so a saving computed from reasoning tokens alone
overstates the real saving by **2.1–15.4×**, and we give the correction. The estimator the
test-time-compute literature relies on to decide *where* to spend is **not worth its cost here**: the
ceiling of a perfect, free, clairvoyant per-question router is **+2.5 to +6.7 points** on MATH500,
inside the **3.4–3.5%** single-sample noise floor of the measurement that would detect it, while the
standard difficulty probe costs 2,048 samples per question. We report the floor, show it is a property
of the item set rather than of the model or the cap, and give a procedure that decides *before* an
estimator is built whether allocation can pay at all. **Two of the three contributions are
measurements, not methods, and we say so.**

---

## Contribution 1 — the saving is relocation, and `λ` makes it corrigible

**Status: strong. Novel as a named correction, though the underlying measurement is published.**

At a fixed thinking budget the *reasoning* channel empties and the **answer** channel fills. Measured
per arm at matched seed 7781 and `answer_cap` 40000:

| model | budget | reasoning/q | answer/q | **answer share** | total/q |
| --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | 128 | 127 | 2,009 | **94%** | 2,148 |
| R1-Distill-7B | 256 | 251 | 1,657 | **87%** | 1,914 |
| R1-Distill-7B | 512 | 498 | 1,779 | 78% | 2,286 |
| R1-Distill-7B | unbudgeted | 3,039 | 331 | 10% | 3,378 |
| Qwen3-4B | 128 | 128 | **3,642** | **96%** | 3,780 |
| Qwen3-4B | 256 | 256 | 3,125 | 92% | 3,393 |
| QwQ-32B | 128 | 128 | 1,959 | **95.7%** | 2,979 |
| Qwen3.8-27B | 128 | 110 | 211 | **66%** | 325 |
| R1-Distill-7B / AIME | 1,024 | 1,021 | 8,488 | **89%** | 9,528 |

With `λ = answer_tokens / reasoning_tokens` (measured range **3.5–28.5**), the correction is

```
total = reasoning × (1 + λ)
```

and the overstatement is large and in one direction:

| setting | reasoning-based claim | real total cut | **overstatement** |
| --- | --- | --- | --- |
| 7B / MATH500 B=256 | 92% | **43%** | **2.1×** |
| 7B / MATH500 B=512 | 84% | **32%** | **2.6×** |
| Qwen3-4B / MATH500 B=128 | 97% | **12%** | **7.9×** |
| **Qwen3-4B / MATH500 B=64** | **98%** | **6%** | **15.4×** |
| 7B / AIME B=1024 | 90% | **13%** | **6.7×** |

**Why it matters beyond bookkeeping: it cost us three of our own measurements.** A budget on one
channel is not a budget on the generation, and treating it as one truncated an entire AIME grid (83%
of generations), understated a MATH500 sweep by 6.7 points, and invalidated a pilot arm. It later
changed a measurement's *scope*: our first noise-floor arm ran at a 2,048 thinking budget with
**50.4% of traces exceeding it**, so it was measuring the unconstrained regime while claiming to
measure the constrained one.

**Honest novelty position.** The raw two-channel measurement is published — Elastic Reasoning
([arXiv:2505.05315](https://arxiv.org/abs/2505.05315)) reports "over 90% of the total tokens" are
thinking and plots the split per budget, and the Coupling Tax
([arXiv:2605.07686](https://arxiv.org/abs/2605.07686)) formalises `|Z| + |A| ≤ b`. **What we have not
found published is λ as a named correction factor applied to someone else's cost claim**, nor the
measured spread of the overstatement (2.1–15.4×). **And there is a substantive difference in kind:**
Elastic Reasoning uses *separate* budgets, so their answer channel is guaranteed and their own text
says solution tokens stay "relatively stable" — **their channel does not inflate. Ours inflates 5–28×
precisely because the budget is shared.** Relocation is a property of the *coupled* regime, and
separate budgeting is a mitigation that removes it.

---

## Contribution 2 — the single-sample noise floor, and where it is stable

**Status: strong, and the most novel thing here. This is the contribution to lead with.**

**Nearly every published budget table has one sample per cell**, at temperature > 0 rather than greedy.
We measured what that costs with a 2×2: two model families × two budget regimes, **n=120 and 4 samples
in every cell**.

| family | budget | **at the cap** | answer share | unstable | **floor** | 95% bootstrap |
| --- | --- | --- | --- | --- | --- | --- |
| R1-Distill-7B | 2048 (loose) | 40.4% | 49.2% | 8.3% | **3.4%** | [1.6%, 5.6%] |
| R1-Distill-7B | 256 (tight) | **95.4%** | 88.2% | 15.8% | **6.2%** | [3.9%, 8.9%] |
| Qwen3-4B | 256 (tight) | **97.5%** | **93.0%** | 9.2% | **3.5%** | [1.6%, 5.7%] |
| Qwen3-4B | 2048 (loose) | 62.7% | 51.7% | 9.2% | **3.5%** | [1.6%, 5.7%] |

**The floor is NOT identical across all four cells** — a plausible invariant that fails, and the check
that shows it is `scripts/floor_regime.py`.**

* **Qwen3-4B's floor is budget-independent** — 3.5% at both, with the same 11 unstable questions.
* **R1-Distill-7B's floor is not** — 3.4% loose against **6.2% tight**, from 10 unstable questions
  becoming **19**. Restricted to the same 120 questions, the figures are unchanged, so this is a
  regime effect and not an item-set one.
* **The doubled instability has a specific shape**: questions answering **3/4** rise from 6 to 15 while
  0/4 stays at 11–12. So a tight cap does not make questions *unsolvable*, it makes borderline
  questions **intermittent**.
* **But the two bootstrap intervals overlap** ([1.6, 5.6] against [3.9, 8.9]), so the difference is
  **directional and consistent, not established**. 21 of 120 questions change stability class between
  the two budgets — enough to move the mean, not enough to separate the intervals.

**The honest scope: the floor is about 3.4–3.5% in three of four cells, rises to about 6.2% for one
family at a tight cap, and that rise is directional rather than proven.** What is solid is the
**magnitude** — three to six points, not thirty — and its **cheapness to measure**.

**It is length-dependent *within* an arm** — **0.6%** on the shorter half of our questions against
**6.2%** on the longer half — which sits with the regime finding above rather than contradicting it:
both say instability concentrates where traces get long or constrained.

**A free independent confirmation of the magnitude.** An earlier 3-budget grid covers B=128/256/512,
so those points exist **twice, from separate runs**:

| budget | run A | run B | difference |
| --- | --- | --- | --- |
| 128 | 87.5% | 85.8% | **1.7 points** |
| 256 | 89.2% | 85.8% | **3.3 points** |
| 512 | 84.2% | 86.7% | **2.5 points** |

**Two whole-arm re-runs differ by 1.7–3.3 points on 120 questions** — the same magnitude, measured by
a completely different design. It also means **any budget called "best" from a single 120-question run
is within noise of several others.**

**The claim, scoped honestly.** Our between-budget disagreement is 6.7–14.2%, which **exceeds** the
floor, so it is **not purely resampling** — reversing my earlier n=30 conclusion that it was within
the noise. But the excess **cannot be attributed to difficulty structure at matched budgets**, because
the floor and the disagreement come from different models. **Scope: MATH500, temperature 0.6.** A
greedy arm is deterministic by construction (floor 0) and a higher temperature must raise it, because
the floor is a property of the sampling.

**Why this is the contribution to lead with:** it makes other people's budget tables uninterpretable
rather than merely adding a caveat to ours, and it is cheap to check — one self-consistency arm.

---

## Contribution 3 — a procedure, and the diagnostic it turned out to be worth

**Status: weak. Its components are published, and its one novel instrument is a diagnostic rather
than a controller. Reported as such.**

`scripts/decide.py` measures three things and returns a verdict: chain-length tail saturation
`F_L(b)`, oracle headroom, and probe payability.

| pair | F_L at low budgets | oracle headroom | verdict |
| --- | --- | --- | --- |
| MATH500 | 0.94–0.98 | **+2.5 to +6.7** | not separable from the noise floor |
| AIME combined | 0.97–1.00 | **+8.3** | allocation may pay |

**Both tails are saturated, so the tail is not what distinguishes them — the headroom is.** That
refines the procedure rather than confirming it.

**The novel instrument is ρ, the answer-channel share, and the fine grid settled its worth.** Measured
at **eight budgets from 64 to 768**:

| budget | 64 | 96 | 128 | 192 | 256 | 384 | 512 | 768 | unbudgeted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ρ | 98.4% | 97.4% | 96.6% | 94.7% | 92.9% | 88.7% | 83.9% | **77.4%** | **11.7%** |

**ρ is monotone, so it says directly whether a cap is binding** — which is what every one of the
four measurement hazards below needs. **But a 12× budget increase moves it only to 77.4% while the uncapped value is
11.7%**, so it **cannot** say when a cap has *stopped* binding, and without that there is no stopping
criterion. **A diagnostic, not a controller.**

**And the same grid gives the project's cleanest instance of "more thinking buys nothing":**

| budget | 64 | 96 | 128 | 192 | 256 | 384 | 512 | 768 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| accuracy | 87.5% | 85.0% | 85.8% | **89.2%** | 85.8% | 88.3% | 86.7% | 85.0% |

**Twelve times the thinking budget: 2.5 points worse, with the best value at B=192 rather than B=768,
and the whole 4.2-point spread inside what a 120-question arm can resolve.** That asymmetry — accuracy
flat while ρ moves 21 points — argues for the diagnostic over the controller: **ρ tells you something
about the model that accuracy does not.**

**Honest novelty position.** The components are all published: `F_L(b)` by that name with numbers in
the Coupling Tax, the oracle-versus-fixed comparison in Snell et al.
([arXiv:2408.03314](https://arxiv.org/abs/2408.03314)), and the observation that an allocation signal
is itself a model call with a cost in Mahendrakar's Zenodo note. **The Coupling Tax also publishes an
oracle min-sufficient-budget router *and* a learned allocator reaching 77% of the oracle bound, on
GSM8K.** Our increment is the a-priori packaging, the finding that headroom rather than tail
saturation is the deciding quantity, and ρ as a binding diagnostic. **That is a small increment and
the paper should not oversell it.**

---

## What each contribution is worth, ranked

| rank | contribution | kind | strength | why |
| --- | --- | --- | --- | --- |
| 1 | **single-sample noise floor** | measurement + method | **strong** | no published equivalent found; cheap to check; makes others' tables uninterpretable; independently confirmed two ways |
| 2 | **relocation correction (`λ`)** | measurement + tool | **strong** | the overstatement is **2.1–15.4×**, it **grows as the budget tightens** (98% reasoning claim against a 6% real total cut at B=64), and it cost us three measurements; the *measurement* is published but the *correction factor* is not |
| 3 | **decision procedure** | procedure | **weak** | components published; the one novel instrument is a diagnostic, not a controller |
| 4 | **untrained self-budget negative result** | finding | moderate | four configurations, 0/13 and 0/20 parse rates, independently confirms SelfBudgeter's cold-start premise |
| 5 | **cross-scale budget-tolerance inversion** | finding | moderate | QwQ-32B loses **25.8** points at B=128 where Qwen3-4B loses **nothing**; QwQ's grid is incomplete, so this is a magnitude and not yet a shape |

**The flat curve itself is not a contribution and the paper says so in the abstract.** The Coupling
Tax reports non-thinking matching or beating thinking on MATH-500 at every budget to 2048 tokens on
Qwen3 at three scales plus an R1-Distill replication, and Ma et al.
([arXiv:2504.09858](https://arxiv.org/abs/2504.09858)) report it on our exact family. **We replicate
it and cite them.** Their `F_L` decomposition fits our curve at a mean residual of **0.5 points** and
*explains* the flatness: `F_L` stays in 0.92–0.99, so the mixture weight barely moves and accuracy is
pinned near α_c.

---

## The four measurement hazards, and how each was caught

**This section used to be titled "The retractions as methodology" and listed seven withdrawn claims.
Six of the seven are FINDINGS about the subject — they are now results, not corrections — and one was
bookkeeping about a stale cached file; `scripts/audit_retraction_framing.py` sorts them and is worth
re-running after any edit to this document. What survives for a READER is the hazard list below.**

**Four hazards, each of which produced a wrong conclusion here, and each measurable:**

| hazard, and where it is measured | how it presented | detection |
| --- | --- | --- |
| the **answer cap** truncating the condition under test (§4.2) | a 1,024-token budget looked like it collapsed AIME by 40 points; the cap had fired on **12–18%** of those generations | `truncated_by_answer_cap` per record, and the cap-fire rate in `scripts/verify_retractions.py` |
| an **underpowered grid** with a binding cap (§4.3) | per-question allocation looked like it had **+0.0** headroom; at n=120 with a free cap the oracle is a Pareto improvement worth **+2.5 to +6.7** | `scripts/oracle_pareto.py`, `scripts/regime_check.py` |
| **pooling two runs** of the same arm (§4.1) | a "loss" of 2.5 points that was the gap between two separate B=128 executions (87.5% against 85.8%), not a loss against unbudgeted — the model loses **nothing** there | `scripts/verify_retractions.py` asserts per-run, never pooled |
| **counting an aggregate proxy** for a per-question quantity (§4.1) | unstable-question *counts* coincided across two regimes while their per-question distributions differed (6 questions at 3/4 against 15). The count is not the floor; `mean 2p(1−p)` is | `scripts/floor_regime.py` |

**Two of the four were caught only by re-deriving a document from the records while writing it**, which
is why the repository ships four verifiers that recompute from `generations.jsonl` rather than reading
any `summary.json`. **The reader-facing consequence is the same as contribution 1's:** report the noise
floor beside any effect, and derive each arm's aggregate from its own records.

---

## What is not claimed

- **Not** that allocation can never help. On AIME the oracle headroom is **+8.3 points**; we show it
  exists and that the cheap estimators cannot reach it.
- **Not** that the flat curve is our discovery. Published twice; we replicate and explain it.
- **Not** that self-budgeting cannot work. SelfBudgeter's RL-trained 74.18% on MATH stands; we showed
  only that the **prompt alone**, untrained, produces no usable budget.
- **Not** that the noise floor generalises past MATH500 at temperature 0.6. Only that is measured.
- **Not** a method that beats a baseline. **Two of three contributions are measurements.** If the
  course requires a method contribution, the diagnostic is the closest thing and it is a diagnostic.

## The gaps, stated plainly

1. **QwQ-32B's fixed grid is incomplete** (170/720 — B=128 complete, B=256 half), so the cross-scale
   inversion rests on **two budget points**, not a curve. The 5090 is offline
   (`docs/REMOTE_5090.md` §7); the arm is `--resume` safe.
2. **No multi-sample arm at the tight budgets on the model whose disagreement we measured.** The floor
   is regime-independent (2×2), but the 6.7–14.2% disagreement was measured on the 7B at B=128/256/512
   while the tight-budget floors come from a different arm.
3. **One unexplained discrepancy**, recorded rather than smoothed: multi-sample arms produce longer
   traces than single-sample arms at comparable budgets (3,028 against 1,914–3,378 on the 7B), and why
   is not established. It is not the answer cap and not the temperature.
4. **One benchmark, one temperature** for every claim.

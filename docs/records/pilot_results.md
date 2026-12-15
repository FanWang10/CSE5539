# Pilot Results

*First real runs through the pipeline. Two subjects: DeepSeek-R1-Distill-Qwen-1.5B (20
questions) and the primary 7B (30 questions), stratified across MATH levels 1–5, temperature
0.6.*

> **Status: pilot, not results.** n=20 and n=30, with 4–6 questions per level. The ordering
> below is suggestive and worth chasing, not something to publish as-is.

---

## 0. A KV-cache bug invalidated the first attempt — read this first

The first 7B run hung for **four hours with zero output**. Isolating it produced the most
important engineering finding of the session:

> **A quantized KV cache corrupts this model family.** With `--cache-type-k/v q4_0` the
> R1-Distill-7B emits token salad and never terminates:
> `'222222222222<think>\nOkay, so so, I need to convert...'`
> With `f16` it is clean and terminates normally.

Isolated by a settings matrix at temperature 0 (`scripts/debug_quality.py`):

| KV type | flash-attn | reasoning format | result |
| --- | --- | --- | --- |
| `q4_0` | on | deepseek | **garbage**, never stops |
| `q4_0` | on | none | **garbage**, never stops |
| `f16` | on | deepseek | clean, terminates |
| `f16` | on | none | clean, terminates |
| `q8_0` | off | deepseek | server failed to load |

So the fault is the KV cache type — not flash attention, not the reasoning-format flag.

**Why this mattered:** quantizing the KV cache is what let 16k fit inside the 10 GB cap. The
temptation to keep the longer context silently destroyed output quality. Every config now uses
`f16`, which forced contexts down; and fixing it also **roughly doubled the 1.5B's speed**
(121.6 → 213.0 tok/s), because the dequantization was on the critical path.

Corrected measured configs:

| model | ctx | KV | VRAM | decode |
| --- | --- | --- | --- | --- |
| `r1-distill-7b` (primary) | 16384 | f16 | 9,947 MB | 67.4 tok/s |
| `r1-distill-1.5b` | 32768 | f16 | 6,189 MB | 213.0 tok/s |
| `qwen3-4b` | 16384 | f16 | 9,046 MB | 101.7 tok/s |
| `qwen3-8b` | 8192 | f16 | 10,150 MB | 63.2 tok/s |

**This is a reportable finding in its own right**: KV-cache quantization is a common way to
serve long-context reasoning models on small GPUs, and on this setup it produced fluent-looking
but degenerate output rather than an obvious crash.

---

## 1. Headline table

### 7B (primary), 30 questions

| arm | traces | accuracy | tok/query |
| --- | --- | --- | --- |
| greedy, unbudgeted | 1 | 80.0% | 3,559 |
| fixed B=1024 | 1 | 82.1%¹ | 1,478¹ |

¹ still running when this was written; treat as partial.

### 1.5B, 20 questions

| arm | traces | accuracy | tok/query | tok/trace |
| --- | --- | --- | --- | --- |
| greedy, unbudgeted | 1 | **85%** | 3,193 | 3,193 |
| fixed B=1024 | 1 | 80% | **1,206** | 1,206 |
| fixed B=4096 | 1 | **85%** | 2,327 | 2,327 |
| SC@N, N=4, B=2048 | 4 | 80% | 7,190 | 1,798 |
| adaptive, N=4, probe B=2048 | ~1.7 | 75% | 4,681 | 2,316 |

Compare **like with like** — single-trace against single-trace, multi-trace against multi-trace.
The 1.5B adaptive row uses a re-scored run; `docs/RESULTS_7B.md` §1 records how these figures moved
as two metric errors were corrected.

---

## 2. Finding 1 — accuracy is not monotonic in thinking budget

**7B**, per level (6 questions per level):

| level | greedy (unbudgeted) |
| --- | --- |
| L1 | 100% @ 1,930 |
| L2 | 83% @ 936 |
| L3 | 100% @ 2,385 |
| L4 | 67% @ 2,184 |
| L5 | **50% @ 10,361** |

**1.5B**, per level (4 per level):

| level | greedy | fixed B=1024 | fixed B=4096 |
| --- | --- | --- | --- |
| L1 | 75% @ 2,058 | 75% @ 1,235 | 75% @ 2,480 |
| L2 | 100% @ 1,700 | 100% @ 1,161 | 100% @ 2,083 |
| L3 | 100% @ 3,855 | 100% @ 1,242 | 100% @ 1,895 |
| L4 | 75% @ 3,131 | 75% @ 1,295 | 75% @ 2,103 |
| L5 | 75% @ 5,221 | **50%** @ 1,095 | 75% @ 3,072 |

Two things to take from this:

1. **L1–L4 accuracy is nearly identical across arms while cost varies by up to 3×.** The budget
   barely matters on easy questions.
2. **All the effect is on L5** — and on the 7B, L5 greedily burns **10,361 tokens for 50%**.
   Three of the six L5 questions ran to the 16,384-token context limit without answering.

That is the case for per-question allocation, now visible in two subjects: spend little on
L1–L4, spend on L5.

---

## 3. Finding 2 — the difficulty signal is not established

`scripts/validate_signal.py` asks whether probe features rank *solvable* questions above
*unsolvable* ones (AUC; 0.5 = noise). On the 1.5B adaptive run:

| feature | AUC | permutation p | reading |
| --- | --- | --- | --- |
| probe thinking length | 0.306 | **0.44** | not distinguishable from chance |
| probe mean log-prob (negated) | 0.417 | **0.76** | not distinguishable from chance |

An earlier revision of this file read the low AUC as the signal being **inverted**. That was
wrong. `scripts/test_signal_significance.py` permutation-tests it with 20,000 shuffles and
**nothing is significant on any run or feature** (p = 0.16–0.92). The AUC looked extreme only
because the model solves ~90% of the questions, leaving **two** unsolved items to carry the whole
contrast.

Mean probe length was 1,537 tokens for questions finally solved and 1,780 for unsolved — a
243-token gap between groups of 18 and 2, which is noise.

**This is the most important open problem in the project, and it is structural.** The `--ablate
alloc-only` arm still matters (if allocation-only ≈ fixed budget, the macro layer is not earning
its keep), but the deeper issue is that this benchmark cannot calibrate a difficulty estimator at
all: there is almost no outcome variance to learn from. Phase 3 addresses it by moving to AMC23
and AIME 2024, where the model fails often enough for the question to be answerable.

`calibrate.py` now refuses to recommend a feature direction unless the permutation test
establishes it, so this particular mistake cannot silently recur.

The 1.5B probe also **saturates** — many probes clamped at the 2,048 ceiling — so thinking
length is a weak feature at small model sizes. The 7B suite probes at 4,096.

---

## 4. Finding 3 — self-consistency does not pay for itself

SC@N=4 scored **80%** at 7,190 tokens per query, against a best single trace of 85% at 2,327.
So four traces and 3.1× the compute bought **5 points fewer** on this model and benchmark.

The likely cause: a 1.5B model's errors are **systematic rather than independent**, and majority
voting only corrects independent errors. One question had a consensus majority that agreed on a
wrong answer while plain greedy got it right.

This is a useful negative result and it is consistent with the proposal's own framing: consensus
gains require answer *diversity*. It also argues the 7B and the second model family are
necessary — the 1.5B may simply be too weak for voting to do anything.

> **Corrected.** This section previously reported 65% and attributed it to the systematic-error
> argument above. The 65% was a metric bug — SC@N was scored from the *last trace's* correctness
> rather than the majority vote. The argument survives at the lower magnitude (80%, still below
> every single-trace arm) but the original number was wrong. See `docs/RESULTS_7B.md` §1.

---

## 5. Mechanisms confirmed working

- **Forced commitment** functions: budgeting took the answering rate from 90% (10% length
  finishes) to 100%.
- **Early stopping fired on 90%** of 1.5B questions at 2.5 traces instead of 4 — a 37% trace
  reduction. Cost did not fall proportionally because the probe is charged to the total, which
  is the honest accounting.
- **Log-probabilities and step entropies are captured per reasoning token.** Entropy falls
  within a trace (e.g. 0.44 → 0.61 → 0.38 → 0.27) — the stabilization signal early stopping
  depends on.
- **The answer-channel blowup is real**: `answer_cap` fired on 5% of fixed-budget runs and 15%
  of adaptive runs versus 0% unbudgeted. Worst case: 1,023 thinking tokens then 2,500 characters
  of answer padding, cut off, never converging.

---

## 6. Next steps

1. **Finish the 7B suite** (`scripts/suite_7b.ps1`): three fixed budgets, SC@N, adaptive full,
   and the two ablations.
2. **Settle the allocator question** with the `alloc-only` ablation. Everything downstream
   depends on this.
3. **Re-fit the estimator** on the calibration split instead of assuming the sign — evidence
   says the current sign is wrong.
4. **Strengthen grading.** Exact match plus rational equivalence undercounts equivalent answers
   on exactly the hard questions where the differences are.
5. **Run Qwen3-4B** as the second family once the 7B picture is clear.

---

## 7. Reproducing

```powershell
pwsh -NoProfile -File scripts/pilot_1p5b.ps1          # small-model pilot
pwsh -NoProfile -File scripts/suite_7b.ps1            # primary-model suite
python -u scripts/validate_signal.py                  # does the signal predict solvability?
python -u scripts/analyze.py                          # tables (add --include-smoke for small runs)
python -u scripts/plot_pareto.py                      # SVG Pareto figure
```

Runs live under `results/`; smoke runs are archived to `results/_archive/` by
`scripts/clean_results.py` so they cannot contaminate the headline numbers.


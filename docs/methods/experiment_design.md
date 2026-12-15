# Experiment Design

What we run, on what, and why each choice was made. Every number marked *measured* was observed
on this machine; see `docs/PIPELINE.md` for how to reproduce any of it.

---

## 1. The question

Under a fixed average test-time compute budget, does allocating thinking budget **per question** —
and stopping generation when the reasoning has stabilised — beat applying a **single fixed budget**
to every question, at equal or better accuracy?

Secondary: does trace consensus (self-consistency) pay for itself on these models?

---

## 2. Subjects

Four models, all GGUF, all served locally. Measured fit under a self-imposed **10 GB VRAM cap**
(the card has 12 GB; leaving headroom avoids the swap thrash that killed an earlier attempt).

| key | family | params | ctx | KV | VRAM | decode |
| --- | --- | --- | --- | --- | --- | --- |
| `r1-distill-7b` | DeepSeek-R1-Distill-Qwen | 7B | 16384 | f16 | 9,947 MB | 67.4 tok/s |
| `r1-distill-1.5b` | DeepSeek-R1-Distill-Qwen | 1.5B | 32768 | f16 | 6,189 MB | 213.0 tok/s |
| `qwen3-4b` | Qwen3 | 4B | 16384 | f16 | 9,046 MB | 101.7 tok/s |
| `qwen3-8b` | Qwen3 | 8B | 8192 | f16 | 10,150 MB | 63.2 tok/s |

**Why these.** The proposal names DeepSeek-R1-Distill-Qwen (7B, 1.5B) as the primary subject — the
most widely reported baseline in the overthinking literature — and Qwen3 (4B, 8B) as a second
family with an explicit thinking switch. Both are a year old, so there is prior work to position
against, and both are long-winded enough to be worth optimizing.

**Why not bigger.** QwQ-32B (18.5 GB) was tested and rejected: at 24–30 of 64 layers on GPU it
consumed **12.2 GB VRAM and left 1.1 GB of system RAM**, and the run was aborted to avoid freezing
the machine. Qwen3-8B at Q4 exceeds the cap at any useful context. Both rejections are measured,
not assumed.

### The KV cache must not be quantized

The single most consequential engineering finding. `--cache-type-k/v q4_0` — the obvious way to
fit a longer context — makes the R1-Distill-7B emit token salad (`'222222222222<think> Okay, so
so...'`) and never terminate. `f16` is clean; `q8_0` fails to load. Isolated by a settings matrix
at temperature 0.

Fixing it also **roughly doubled the 1.5B's speed** (121.6 → 213.0 tok/s), because the
dequantization was on the critical path. Every config uses `f16`.

---

## 3. Data

| dataset | n | role |
| --- | --- | --- |
| MATH500 | 500 | primary; the only set with a built-in difficulty label 1–5 |
| GSM8K-Platinum | 1,209 | easy tier, cleaner labels than raw GSM8K |
| AMC23 | 40 | hard: competition problems |
| AIME 2024 | 30 | harder; integer answers |
| AIME validation (2022–2024) | 90 | hard tail fallback |
| StrategyQA | 687 | boolean QA, tests generalization beyond math |

**Sampling.** MATH500 runs are stratified across levels so every level is represented
(30 questions = 6 per level). A uniform draw from MATH is skewed hard and would mis-fit any
threshold.

**Why the hard sets matter more than expected.** MATH500 turns out to be too easy to calibrate a
difficulty estimator on: the 7B solves ~80–90% of it, leaving 1–3 unsolved items per sample. The
signal test is therefore re-run on AMC23 and AIME, where failures are plentiful.

**Grading.** Exact match on the normalized final answer, plus rational equivalence
(`\frac{2}{4}` = `\frac{1}{2}`), numeric tolerance, LaTeX text-wrapper stripping, and a leading
`x \in` being treated as the same set. Deliberately **not** a symbolic equivalence engine.

Tested to stay strict where it matters: `90` vs `90^\circ` (units), `5` vs `204_5` (base
notation), and `7` vs `7\pi` (missing factor) all remain **incorrect**. Loosening those would be
wrong, not lenient. `scripts/audit_grading.py` bounds what could still be missed.

---

## 4. Arms

| arm | how | cost model |
| --- | --- | --- |
| **greedy** | 1 trace, no thinking budget | unbudgeted reference |
| **fixed-B** | 1 trace forced to commit after B thinking tokens; B swept over a grid in one invocation | 1 trace |
| **SC@N** | N traces at one budget, majority vote | N traces |
| **adaptive (batched)** | probe → allocate `B_i` → N traces with early stopping | probe + ≤N traces |
| **adaptive (online)** | as above, plus the uncertainty gate escalating `B_i` when consensus stays low | probe + ≤N traces + server churn |
| **ablations** | `--ablate alloc-only` (1 trace, allocation only) and `--stop-signal consensus+entropy` | as above |

**Two runners, deliberately.** `run_experiment.py` groups questions by allocated budget so each
budget costs one server launch — necessary because the thinking budget is a **server-level flag**
on this build. The price is that it cannot revisit a question. `run_adaptive_online.py` processes
one question at a time with an LRU server pool, which is slower per question but is the only way
to implement the uncertainty gate.

### Budget grid

`{512, 1024, 2048, 3072, 4096, 8192}`.

The proposal's grid stopped at 4096, and the draft flagged itself that this might truncate the
fixed baseline at a fraction of the model's natural length. It does: the 7B consumes 10,361 tokens
on average at Level 5 and 16,384+ on the worst items. A grid ending at 4096 would make the fixed
arm look artificially cheap and our gains artificially large.

---

## 5. Metrics

| metric | definition |
| --- | --- |
| **accuracy** | exact match of the normalized final answer |
| **tok/query** | mean generated tokens per question, **including the probe** |
| **tok/trace** | the same divided by traces drawn — the only fair way to compare arms that sample different N |
| **traces** | mean traces per question; required context for any token comparison |
| **overthinking rate** | token reduction relative to accuracy change, against the unbudgeted run |
| **early-stop rate** | share of questions where sampling stopped before N traces |
| **escalation rate** | share of questions where the online gate raised `B_i` |
| **answer-cap rate** | share where the answer channel had to be cut off — a proxy for the answer-channel blowup |

**Token cost is reported two ways on purpose.** A single-trace arm and a four-trace arm are not
comparable on totals; comparing them would make whichever family you favour look good by
construction.

---

## 6. Analysis-time corrections applied so far

Three errors were found and fixed, all of which had produced wrong numbers:

| error | effect | fix |
| --- | --- | --- |
| SC@N scored from the **last trace's** correctness instead of the majority vote | 1.5B 65% → 80%; 7B 86.2% → 83.3% | recompute the vote from traces; `verify_sc_metric.py` cross-checks |
| normalizer left `\text{east}` as `{east}` and `x \in [-2,7]` as a different set | 7B SC 80.0% → 83.3% | strip text wrappers; drop a leading `x \in` |
| difficulty signal direction fitted to noise | would have spent the largest budget on the *easiest* questions | permutation test; `calibrate.py` now refuses to endorse an unestablished direction |

The third is the most instructive: the AUC looked dramatic (0.238) purely because there were only
2–3 unsolved items, and a grid search over feature direction will fit noise of that size happily.
**No feature direction is currently claimed.**

---

## 7. Statistical honesty

- **Permutation tests** (20,000 shuffles) for any claim about a predictive signal, because AUCs
  from a handful of positives are arbitrary.
- **Medians alongside means** for per-level token counts: hard-question token counts are
  right-skewed, and one question running to the context limit moves a 6-question mean by thousands
  of tokens while the median barely moves.
- **Single run per configuration, temperature 0.6.** No error bars. Anything reported at n=20–30
  is a pilot signal, not a result.
- **No energy measurement.** No AMD power counter is exposed on this machine, so there is no
  Joules/Query and the paper must say so rather than estimating one.

---

## 8. What would falsify the method

Stated up front so the experiments can actually fail:

1. **`alloc-only` ≈ `fixed-B`** → per-question allocation contributes nothing; the macro layer is
   decorative and the contribution must move to the micro layer.
2. **`adaptive` ≈ `SC@N` at the same budget and trace count** → any gain was trace ensembling, not
   allocation or early stopping. This is why the matched B=1024 control exists.
3. **Early stopping fires on questions that would have been answered correctly** → it is buying
   tokens by lowering accuracy, and the overthinking rate is negative.
4. **No feature separates solvable from unsolvable items on a hard set either** → the
   training-free difficulty estimator is not achievable in this setting, and the honest report is
   a fixed-budget recommendation plus the negative result.

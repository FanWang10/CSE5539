# Progress Record

*CSE 5539 final project — budget-constrained reasoning. Written at the end of the first
working session, before the proposal was finalized. Only contains measurements actually run
on the team's machine.*

---

## 1. What was asked, and what was decided

The goal is to cut test-time compute for reasoning models by controlling **thinking-chain
length**, without losing accuracy. Two decisions were taken at the start of the session and
shape everything below:

| Decision | Choice | Consequence |
| --- | --- | --- |
| Compute | **Local only** — no OSC cluster | Every experiment must fit one machine; runtime budgets are in GPU-hours, not cluster-hours |
| VRAM ceiling | **10 GB** (self-imposed, below the card's 12 GB) | This, not the 12 GB figure, drives the whole model search |

---

## 2. Hardware, as measured

| Component | Value |
| --- | --- |
| CPU | AMD Ryzen 7 8700G, 8C/16T @ 4.2 GHz |
| RAM | 30.6 GB; ~11 GB free with the model loaded and the desktop open |
| GPU | AMD Radeon RX 6700 XT — **12 GB VRAM** (WMI reports 4 GB; that is a 32-bit overflow bug) |
| Backend | llama.cpp **Vulkan** build `llama.cpp-win-x86_64-vulkan-avx2@2.46.0` |

Vulkan is the correct backend for this card: there is no usable ROCm path for RDNA2
(`gfx1031`) on Windows, and the CUDA engines LM Studio ships are irrelevant here.

Measurement utilities written for this: `scripts/fit_matrix.py`, `scripts/fit_matrix2.py`.

---

## 3. Model search: QwQ-32B was rejected on evidence

The original plan was to use **QwQ-32B** — the canonical long-thinking model, already on disk.
It was tested rather than assumed, and it failed.

**Result (QwQ-32B Q4_K_M, 30/64 layers on GPU, 16k ctx, q4_0 KV cache):**

| Metric | Observed |
| --- | --- |
| GPU dedicated memory | **12,200 MB** — over the practical ceiling of a 12 GB card |
| Free physical RAM | **1.1–1.7 GB** |
| `llama-server` private commit | **22 GB** |

It loaded and served, but the machine was on the verge of hard swapping. The run was aborted
deliberately to avoid freezing the desktop. Reaching QwQ would require a Q2_K quant — where the
quality loss would confound the accuracy measurements the project depends on — or a much
smaller context, which truncates the very thoughts under study. Either breaks the design.

**Qwen3-8B was also rejected**: it exceeds the 10 GB cap at every useful context
(10,609 MB at 8k/f16; 10,707 MB at 16k/q8_0).

> **Note — the 27B target is now partially validated, but it is tight.** The team's plan is to
> run a smaller model for preliminary tests and a 27B model for the final experiment. Based on
> the QwQ-32B result this was flagged as a real risk (27B at Q4_K_M is 15.7 GB of weights, so it
> needs CPU offload).
>
> **A 27B run was observed live at the end of this session** (Qwen3.8-27B Q4_K_M, launched
> independently by a teammate, `scripts/fit_27b.py`):
>
> | Metric | Observed |
> | --- | --- |
> | Serving | **yes** — `/health` returns ok on port 1242 |
> | GPU dedicated memory | 8,830 MB (inside the 10 GB cap) |
> | `llama-server` working set | 12.95 GB |
> | **Free physical RAM** | **0.8 GB** |
>
> So a 27B model at Q4 **does serve** with partial offload and stays under the VRAM cap — but it
> leaves **under 1 GB of system RAM**, the same danger zone that forced the QwQ-32B abort. Before
> the 27B plan is committed to the proposal, the open questions are: (a) decode speed, which
> determines whether the 5-day compute estimate becomes 20 days, and (b) whether the session
> survives repeat runs rather than a single lucky load. `scripts/fit_27b.py` was written to answer
> both; the full matrix (16/24/32 GPU layers) had not completed when this was written.

---

## 4. Chosen primary model and the configuration that fits

**DeepSeek-R1-0528-Qwen3-8B, Q3_K_L** (4.13 GB, already on disk, Jan-2025 R1 lineage).

It fits a 16k context entirely on the GPU inside the 10 GB cap, decodes at 50–60 tok/s, emits a
clean separate `reasoning_content` field, and demonstrably overthinks on math.

**Locked-in launch** (`scripts/serve_primary.ps1`) — measured **9,147–9,569 MB VRAM**, 11.1 GB
system RAM still free:

```powershell
llama-server.exe `
  --model <DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf> `
  --ctx-size 16384 --n-gpu-layers 99 --threads 8 `
  --cache-type-k q4_0 --cache-type-v q4_0 `
  --flash-attn on --jinja --reasoning-format deepseek --parallel 1
```

Two flags carry the whole configuration:

- **`--cache-type-k/v q4_0`** is the only reason 16k fits. At `f16` the 16k KV cache costs
  2.25 GB → **11,355 MB** (over cap). At `q4_0` it costs ~0.56 GB → **9,569 MB**.
- **`--parallel 1`**. llama.cpp defaults to 4 slots, which splits the context *and* multiplies
  the KV allocation by 4. With 4 slots we measured decode collapse to **22 tok/s**; with 1 slot,
  **60 tok/s**.

### Measured fit matrix

| Config | ctx | KV | Peak VRAM | Free RAM | ≤10 GB |
| --- | --- | --- | --- | --- | --- |
| 8B Q3_K_L | 4k | f16 | 9,438 MB | 12.2 GB | yes |
| 8B Q3_K_L | 8k | q8_0 | 9,487 MB | 11.4 GB | yes |
| 8B Q3_K_L | 8k | f16 | 10,103 MB | 6.3 GB | marginal |
| 8B Q3_K_L | 12k | q8_0 | 9,775 MB | 11.2 GB | yes |
| **8B Q3_K_L** | **16k** | **q4_0** | **9,569 MB** | **11.1 GB** | **chosen** |
| 8B Q3_K_L | 16k | q8_0 | 10,222 MB | 6.6 GB | marginal |
| 8B Q3_K_L | 32k | q4_0 | 10,324 MB | 6.5 GB | no |
| Qwen3-8B Q4_K_M | 8k | f16 | 10,609 MB | 9.9 GB | no |
| Qwen3-8B Q4_K_M | 16k | q8_0 | 10,707 MB | 9.8 GB | no |
| QwQ-32B Q4_K_M, 24/64 layers | 8k | q4_0 | 12,271 MB | **1.1 GB** | no |

---

## 5. The overthinking evidence

This is the core motivation, and it was measured directly.

**Hard algebra problem (unbudgeted):** 8,132 tokens of thinking, `finish_reason: "length"`,
**zero answer content**, 164 s.

**MATH500 Level 1 — the *easiest* tier — unbudgeted:** under four different system prompts, the
model consumed its entire budget and produced no answer.

| System prompt | Tokens | Reasoning | Answer content |
| --- | --- | --- | --- |
| *(raw, none)* | 4,096 (cap) | 11,030 ch | 0 ch |
| "reason step by step, answer in `\boxed{}`" | 4,096 (cap) | 11,418 ch | 0 ch |
| Qwen R1 scaffold | 4,096 (cap) | 13,521 ch | 0 ch |

**Control (that the model is not simply broken):** on "What is 2+2?" it terminates correctly in
**190 tokens** and answers `4`. So this is genuine overthinking on math, not a quantization
artifact. That distinction matters — the whole project rests on it.

Utility written: `scripts/diagnose_termination.py`, `scripts/prompt_ablation.py`.

---

## 6. Budget forcing works — and an important trap

`llama-server` implements budget forcing **natively**; no custom sampling code is needed:

```
--reasoning-budget N           token budget for thinking: -1 unrestricted, 0 immediate end
                               (env: LLAMA_ARG_THINK_BUDGET)
--reasoning-budget-message M   message injected before the end-of-thinking tag
--reasoning-format deepseek    puts thoughts in message.reasoning_content
```

**Confirmed working.** With `--reasoning-budget 256` on a MATH500 Level-1 problem the model was
forced to commit and produced the **correct** `\boxed{\sqrt{51}}` — a question it had failed to
answer at all when left unbudgeted.

### Trap: it is a server-level flag, not a request field

This cost real time. Four plausible request fields were tested against
`/v1/chat/completions`:

| Request field | Honoured? |
| --- | --- |
| `reasoning_effort` | **no** |
| `chat_template_kwargs.enable_thinking` | **no** |
| `reasoning_budget` | **no** |
| `thinking_budget` | **no** |

All four returned HTTP 200 and generated normally — llama.cpp **silently ignores unknown
fields**, which makes this easy to misdiagnose as "the budget has no effect". Consequence: the
sweep must launch **one server process per budget**. `scripts/budget_sweep.py` does this.

---

## 7. Budget sweep results (23 generations — preliminary)

Design: MATH500, 2 questions per level at levels 1/3/5 (6 questions), 4 budgets,
temperature 0.6, 16k context, `--reasoning-budget` at server launch.

| B | n | mean tokens | accuracy | hit token limit |
| --- | --- | --- | --- | --- |
| 256 | 6 | 4,724 | 83% | 1/6 |
| 512 | 6 | 5,446 | 67% | 2/6 |
| 1024 | 6 | 3,652 | 67% | 1/6 |
| **2048** | **5** | **2,450** | **100%** | **0/5** |

### The main finding: low budgets do not shorten the answer, they relocate the waste

At low thinking budgets the model does not produce a short, committed answer. It **panics into
the answer channel**, emitting enormous redundant prose. Every single token-limit failure has
the same signature — tiny reasoning, gigantic content:

| B | level | tokens | reasoning chars | **content chars** | correct |
| --- | --- | --- | --- | --- | --- |
| 256 | 5 | 14,336 | 701 | **31,898** | no |
| 512 | 1 | 14,336 | 1,574 | **41,567** | no |
| 512 | 5 | 14,336 | 1,360 | **32,235** | no |
| 1024 | 5 | 14,336 | 2,700 | **30,294** | no |

Compare with the budget that works — B=2048 spends **5,377 chars thinking** and only **1,038
chars answering**, and gets everything right.

**Mechanism:** forcing `<think>` closed earlier does not make the model conclude; it makes it
abandon reasoning and pad the answer. So `--reasoning-budget` governs *when commitment is
forced*, not how much total work is done. A naive "just cap thinking" policy can therefore
**increase** total tokens.

**One problem dominated the failures.** `test/precalculus/768.json` (Level 5) hit the token
limit at B=256, 512, *and* 1024, and was the only Level-5 item that failed. It is the clear
worst case for early commitment, and a good qualitative example for the paper.

**Also observed:** Level 3 was stable and correct at every budget (mean 410–1,853 tokens, 100%
accuracy). The budget's effect concentrates on the hard tail, which is exactly where adaptive
allocation should pay off.

> **Caveat, stated plainly:** n=2 per cell, single run each, temperature 0.6. These numbers are
> a **smoke test with a clear signal**, not results. The B=512/B=1024 accuracy dip may well be
> sampling noise. Do not put the accuracy figures in the paper — the *mechanism* finding
> (low budget → answer-channel blowup) is the durable part and is visible in every one of the
> four failures.

Utility written: `scripts/budget_sweep.py`. Summarize the raw JSONL with a short ad-hoc script,
or read the tables in §7 below.

---

## 8. Paper survey (`reference_papers/List.md`)

The survey covers three axes. Reading it against our setup:

| Axis | Representative work | Relevance to us |
| --- | --- | --- |
| **Sample/path-level SC pruning** | Self-Consistency (2203.11171); Adaptive-Consistency (2305.11860, up to 7.9× fewer samples for <0.1% accuracy loss); **DSC** (2408.13457) | Our SC@N baseline and the closest thing to our macro-allocation idea. DSC already does prior+posterior difficulty-adaptive sampling, so **our macro layer is not novel on its own** |
| **Budget / routing-level** | **SelfBudgeter** (2505.11274); Think When Needed (2601.18146); Intention CoT Routing (2512.14048) | Directly attacks overthinking by predicting the needed thinking budget. **This is the main novelty risk** — "adaptive token allocation for efficient reasoning" is close to our title |
| **Layer-level early exit** | River-LLM (2604.18396); Efficient Early-Exit (2407.20272); Diminishing Returns of Early-Exit (2603.23701) | The survey (correctly) flags these as a hardware trap: KV-cache misalignment and batch fragmentation mean fewer FLOPs can *worsen* latency. Not our axis — but worth one sentence to justify not going there |
| Agent/domain | Runaway is Ashamed (2505.17616) | Loosely related only |

**Two implications for positioning:**

1. **"Adaptive budget + early stopping" alone will not be a novel claim.** SelfBudgeter and DSC
   already occupy that space. We should position on the specific combination — **step-level
   consensus as the stopping signal, layered on top of a forced-commitment budget** — and be
   explicit about how we differ. §7 gives us a genuine, measured angle: the failure mode where
   early forced commitment *relocates* rather than removes waste appears not to be covered by
   the surveyed work, and it is a direct criticism of naive budget capping.
2. **The survey recommends reporting wall-clock latency, TTFT/TPOT, and Joules/Query.** We can
   do the first three. **Energy is a problem:** we tested for an AMD power counter
   (`root\WMI` `AMD_PM_CurrentPower`) and it is **not available** on this machine. Honest
   options are a wall-plug meter, or reporting tokens and latency and stating the energy
   limitation explicitly. Do not claim Joules without measuring it.

---

## 9. Datasets

| Dataset | n | Status |
| --- | --- | --- |
| MATH500 | 500 | **downloaded and verified**; levels {1:43, 2:90, 3:105, 4:128, 5:134}; gold solutions lengthen monotonically 243→364→459→506→816 chars by level |
| GSM8K test | 1,319 | **downloaded and verified** |
| GSM8K calibration | 500 | **downloaded**, seed 5539 from the training split |
| GSM8K-Platinum | 1,209 | parquet only; `pyarrow` installed, **not yet ingested** |
| AMC23 / AIME 2024 | 40 / 30 | parquet; **not yet ingested** |

`scripts/prepare_data.py` pins source revisions and records SHA-256 hashes in
`data/manifest.json`. Note `data/manifest.json` shows as modified in git — it was re-run and
the dataset files are excluded from git.

MATH500 is the primary benchmark because it is the only one here with a **built-in difficulty
label**, so it can directly test whether the allocator gives more budget to Level 5 than Level 1.

---

## 10. Compute budget — and why the scope must shrink

At ~55 tok/s, with the plan as originally written:

| Stage | Est. wall-clock |
| --- | --- |
| Greedy CoT, MATH500-300 + GSM8K-300 | ~7 h |
| SC@N, K=8, same sets | ~54 h |
| Fixed budget sweep | ~5 h |
| Adaptive method | ~13 h |
| Hard tail K=8 (70 q) | ~25 h |
| Ablations | ~18 h |
| **Total** | **~5 days continuous** |

**This does not fit the deadline.** Recommended cuts, in priority order:

1. **K=8 only on the hard tail and MATH L4–L5; K=4 on L1–L3.**
2. **Stratify MATH500 to 60 × 5 levels = 300**, keeping per-level n usable.
3. **Keep the hard tail** — it produces the most dramatic curves.
4. **Cap baselines with budget forcing**, or a non-terminating SC@N baseline burns 14k on every
   path. §7 also shows the cap must be chosen carefully, not minimized.

---

## 11. Open items, in the order they should be done

1. **Run `scripts/fit_27b.py`** — determine whether a 27B model is servable at all before the
   proposal commits to it. This is the biggest unvalidated assumption in the plan.
2. **Re-run the budget sweep at scale** — the current n=2 is a smoke test. Use the stratified
   300-question set with a fix for the answer-channel blowup (for example an `--n-predict` cap
   on the answer, or a stop sequence), since four generations currently waste 14k tokens each.
3. **Decide the small-model preliminary test.** See the note below.
4. **Ingest GSM8K-Platinum and AMC23/AIME** into `prepare_data.py` with pinned hashes.
5. **Fix `configs/local-defaults.json`** — it still points at `qwen2.5-math-7b-instruct` and
   injects a CoT system prompt. R1-distills should receive the **raw problem** with no CoT
   system prompt.
6. **Contamination check** — these models have likely seen GSM8K and MATH. AIME 2025 postdates
   most releases and is the cleaner test.
7. **Improve grading** — it currently does normalized exact match plus exact rational
   equivalence. Equivalent-but-differently-written answers are undercounted, which biases
   accuracy downward on exactly the hard problems we care about.

### On the proposed small-model preliminary test (e.g. Qwen3-4B)

Worth doing, with one caveat. A small model is a cheap way to validate the pipeline end-to-end
and to check whether the "low budget → answer blowup" effect generalizes. But a 4B non-reasoning
model may not **overthink** in the first place — it may simply be wrong — and then there is no
compute to save and the test tells us nothing about the method's premise.

So the test should be framed as: *does this model exhibit thinking-length variance and
overthinking at all?* If yes, it earns a place in the paper. If it answers everything in 200
tokens, it is a control condition, not a second subject.

Qwen3 is a reasonable pick because one model covers thinking-on/off modes, giving clean lower
and upper bounds. For an in-family comparison that is cheap on this hardware, the
1.5B/7B/8B R1-distills are also candidates. **Note that Qwen3-8B at Q4_K_M already exceeds the
10 GB cap** (§4), so any Qwen3 model above ~4B will need a smaller quant or a shorter context —
worth measuring before assuming.

---

## 12. Honest limitations

- **All accuracy figures so far are preliminary** — n=2 per cell, single run, temperature 0.6.
- **The 27B plan is only partly validated.** It serves (8,830 MB VRAM) but leaves 0.8 GB of free
  system RAM, and its decode speed is unmeasured. If it is slow, the §10 compute budget grows by
  a large multiple.
- **Energy cannot be measured in software** on this GPU; no AMD power counter is exposed.
- **Efficiency results here do not transfer quantitatively to datacenter serving.** A Q3-class
  quant with a q4_0 KV cache on a 12 GB consumer AMD GPU is a very different regime. The
  *relative* comparison between allocation policies is the transferable claim, not the absolute
  token counts or latencies.
- **The QwQ-32B rejection was made under the 10 GB self-imposed cap.** At the full 12 GB with a
  smaller context it might load, but it would still leave almost no system RAM and would
  truncate long thoughts.

---

---

## 14. The three contributions, and where each one lives

> **SUPERSEDED by §16.** This is the record of what we believed at the start of the
> session, kept because the changes are the finding: three of these claims were later
> corrected or withdrawn, and one of them (the zero-headroom result) was refuted by our
> own data at a larger sample. Read §16 for the current position.

*Written after the large-n sweep. Sections 1–13 above are the first session's record and are kept
as-is; this section states what the finished work actually contributes and points at the evidence.
Everything here is measured on this machine.*

The project began as "cut the thinking budget without losing accuracy" and the measurements took it
somewhere more specific. Three things are worth reporting, and they are listed in the order they
should appear in a paper.

### Contribution 1 — A fixed thinking budget is a near-free lever, and the estimator the literature uses is not worth its cost

**The finding.** On MATH500 the thinking channel can be cut by **92%** at B=256 while total
generation falls **46%** and accuracy does not measurably move. Well-powered arms (n ≥ 100):

| arm | n | accuracy | 95% interval | tokens/query |
| --- | --- | --- | --- | --- |
| **B=256** | 150 | **83.0%** | [76.6, 88.4] | **1,821** |
| B=128 | 135 | 83.7% | [77.3, 89.0] | 2,176 |
| B=512 | 135 | 85.2% | [78.8, 90.1] | 2,359 |
| unbudgeted | 120 | 85.8% | [78.5, 91.0] | 3,378 |

Every interval overlaps every other. **The cheapest budget is statistically
indistinguishable from unbudgeted generation while costing 46% less.**

**Why it matters against the literature.** The standard compute-optimal approach conditions on a
per-question difficulty estimate. Snell et al. [arXiv:2408.03314](https://arxiv.org/abs/2408.03314)
estimate that difficulty from **2,048 samples per question**, and state in the paper that this
"assumes oracle access to a ground-truth correctness checking function" and that "our experiments do
not account for this cost largely for simplicity." Our policy is a **constant** with zero estimation
cost, and on this benchmark it loses nothing. The comparison is not that our method is cleverer — it
is that on a benchmark the model mostly solves, the estimation is unnecessary.

**Evidence:** `results/analysis/FULL_TABLE.md`, `scripts/final_summary.py`,
`scripts/budget_floor.py`, `docs/findings/budget_floor.md`.

### Contribution 2 — The saving is relocation, not removal, and that is quantifiable

**The finding.** A thinking budget does not delete work; it moves it into the answer channel. This
is measurable as a single number per arm:

| budget | reasoning/q | answer/q | total/q | **answer share** | reasoning cut | **total cut** |
| --- | --- | --- | --- | --- | --- | --- |
| 256 | 251 | 1,564 | 1,821 | **86%** | 92% | **46%** |
| 128 | 127 | 2,039 | 2,176 | **94%** | 96% | 64% |
| 512 | 496 | 1,854 | 2,359 | 79% | 84% | 70% |
| unbudgeted | 3,039 | 331 | 3,378 | **10%** | 0% | 100% |

**46% is the honest saving; 92% is the number a thinking-token metric would report.** The gap
between those two columns is the size of the relocation, and it is why any claim computed from
reasoning tokens alone will overstate the benefit by roughly a factor of two.

**Why it is a contribution rather than a caveat.** The Coupling Tax
([Nie et al., arXiv:2605.07686](https://arxiv.org/abs/2605.07686)) names the phenomenon — a shared
output budget letting traces crowd out answers — and derives `Acc_think(b) = α_c F_L(b) + α_t
(1 − F_L(b))` for the accuracy crossover. It measures the **consequence** of the coupling. We
measure the **leak itself**, token-by-token, and show that the leak's size depends on the item set:
it is 86–94% of output on short MATH500 problems and much smaller on AIME, where traces are long
enough to fill a 16k window on their own.

**It also produces a measurement rule.** Because the leak is real, an evaluation that caps only the
thinking channel is not controlling cost — it is controlling where tokens are counted. This project
lost **three separate measurements** to answer-channel truncation before the rule was enforced in
code (`run_index.py` excludes runs whose answer cap bound; `budget_floor_report.py` prints the cap
and its firing rate beside every row).

**Evidence:** `docs/findings/answer_relocation.md`, `scripts/saving_decomposition.py`,
`scripts/coupling_binding.py`.

### Contribution 3 — Methodological honesty, and one finding about sample size worth reporting on its own

**The finding about sample size.** The same model, the same dataset and the same budget read
**80.0% at n=30 and 84.0% at n=120**. Three conclusions drawn from n=30 were withdrawn or reduced
when the sample grew:

| claim from n=30 | status at n=120 |
| --- | --- |
| "Q6_K is 10 points more accurate than Q4_K_M" | **+5.3 points, p = 0.165** — not significant |
| "precision and budget are not independent" (Q6_K reached 90% at B=128, Q4_K_M needed B=768) | **both within 1 point at every low budget** — the gradient was noise |
| "a 1,024-token budget collapses AIME by 40 points" | **the answer cap caused it**; corrected to ~7 points and then to indistinguishable |

This is worth stating as a result rather than a confession. `scripts/power_check.py` puts a
10-point difference at n=30 at **p = 0.278** — three questions. The same arithmetic applies to the
canonical paper: s1's own MATH500 gain (92.6 → 93.0 on 500 questions) is **two questions, p =
0.807**, and its AIME24 gain is two questions at p = 0.605. **Budget forcing is demonstrated by
control and slope, not by a significant accuracy gain** — the same claim shape available to us.

**The methodological toolkit**, all of it reusable and all of it catching real errors here:

| guard | what it catches | evidence |
| --- | --- | --- |
| permutation test (20,000 shuffles) on every AUC claim | AUC from 1–3 positives is arbitrary; no feature passed on MATH500 (p = 0.16–0.92) | `scripts/test_signal_significance.py` |
| power analysis with Wilson intervals | CLT intervals understate uncertainty at small n; every n=30 comparison was unresolvable | `scripts/power_check.py` |
| `REJECTED.md` / `SUPERSEDED.md` + `run_index.py` | a run can produce a *plausible* wrong number and then be cited | `scripts/run_index.py` |
| answer-cap rate reported per arm | arms with different truncation are not comparable | `scripts/budget_floor_report.py` |
| port-busy check before server launch | an orphaned server satisfied `/health` while the new one failed to bind, so the client silently used the wrong reasoning budget | `scripts/reasoning_client.py` |
| three-condition idle test for watchers | a runner stops its server between arms, so "nothing running" is not "finished" | `scripts/watch_remaining.ps1` |

**Evidence:** `docs/methods/budget_policy.md` (power section), `scripts/power_check.py`,
`results/_archive/`.

---

## 15. Where this leaves the paper, and what is still missing

**The defensible claim** is narrower than "adaptive allocation beats fixed", and it is honest:

1. On a benchmark the model mostly solves, the thinking budget is a cheap lever — **23–46% less total
   generation at no accuracy difference we can detect** — and the estimator the literature relies on
   is unnecessary, while the standard method does not count its own probe cost. **But budget
   tolerance is model-dependent and it inverts**: QwQ-32B loses **25.8 points** at B=128 (65.0%
   against 90.8% unbudgeted) where Qwen3-4B loses **nothing** (86.7% unbudgeted against 87.5% at
   B=128), so "the budget is free" is a property of the model, not of the budget. **Corrected
   2026-10-07**: this line previously read 24.1 and 2.5. The 24.1 was wrong arithmetic and the 2.5
   was the gap between two B=128 runs rather than a loss against unbudgeted — an error of exactly
   the shape this project keeps producing, caught by `scripts/verify_retractions.py`.
2. The saving is relocation, and it is **quantifiable**: `total = reasoning × (1 + λ)` with λ measured
   per arm (3.5–28.5). A reasoning-token accounting overstates the real saving by **2.1–15.4×** — 92%
   claimed against 43% real on the 7B at MATH500 B=256, 97% against 12% on Qwen3-4B at B=128. Any
   evaluation of reasoning budgets must report the total, and any budget on one channel is not a
   budget on the generation.
3. **CORRECTED — see `docs/findings/headroom_correction.md`.** The earlier claim that per-question allocation
   has "no measurable headroom on MATH500" (oracle ceiling equal to the best fixed budget, both
   90.0%) came from the **n=30 mixed-seed grid with cap=3000**, where only 3 of 30 questions were
   unsolvable at every budget. On the matched-seed **n=120, cap=40000** data the same question gives a
   **Pareto-improving oracle**: +2.5 to +6.7 accuracy points, and on two of three models **fewer
   tokens** than the most accurate fixed budget — on the frontier for every model tested. What
   survives is still ours: (a) 7.5–10.8% of questions are unsolved at *every* budget, which bounds
   every method; (b) the disagreement is **not monotone** — 7–9 questions per 120 solve *only* at the
   tight budget, so "hard → spend more" is not a learnable rule; (c) **the between-budget
   disagreement (6.7–14.2%) is the same magnitude as the single-sample noise floor (5.4–13.8%)**, so
   no single-sample study — including ours — can attribute it to difficulty structure rather than
   resampling. `scripts/oracle_budget.py` is the n=30 historical record; `reallocation_test.py`,
   `oracle_pareto.py` and `noise_floor.py` are current.
4. **The flat curve is published, twice**, and the docs say so: the Coupling Tax
   ([arXiv:2605.07686](https://arxiv.org/abs/2605.07686)) reports non-thinking matching or beating
   thinking on MATH-500 at every budget to 2048 tokens on Qwen3 at three scales plus an R1-Distill
   replication, and Ma et al. ([arXiv:2504.09858](https://arxiv.org/abs/2504.09858)) report it at
   matched token budgets on our exact family. **The contribution is the accounting (2) and the
   boundary (3), not the observation.** Their `F_L` decomposition fits our curve at a mean residual
   of **0.5 points** and *explains* the flatness rather than tolerating it.

**Open, in priority order** (superseded entries struck):

| Item | Why | Cost | Status |
| --- | --- | --- | --- |
| ~~AIME at n = 120~~ | AIME is the only set with a positive oracle ceiling, so the only place the allocation question is meaningful | ~3–4 h | **DONE** — B=1024 39.2%, B=2048 42.5%, unbudgeted 44.2%; `docs/findings/aime_n120.md` |
| ~~Qwen3-4B on MATH500 + AIME~~ | Tests whether the flat curve is a property of the R1-Distill family or general | ~2–3 h | **DONE** — it replicates; `scripts/family_comparison.py` |
| **Cross-scale: does the curve survive past 7B?** | The remaining generalisation gap. Arm 1 already shows the 32B is *less* budget-tolerant | running | 5090 plan, `scripts/arm_progress.py` |
| **Powered noise floor at n=120** | The strongest remaining contribution is currently a 30-question estimate | ~3 h local | running |
| **Rungs 1–2 of the training ladder** | Whether a self-estimated budget works untrained, and whether the failure is format or estimation | ~free | rung 1 ready, rung 2 implemented |
| **Audit DART-style claims with λ** | DART pairs an accuracy gain with a *thinking-token* reduction — the exact pattern λ measures as overstating 2–8× | no GPU | ready |

**Explicitly not planned, with the reasons:** a small-model classifier (five precedents, and the
Coupling Tax allocator already reports the figure ours would be compared against — 77% of the oracle
bound; our features permutation-test at p = 0.16–0.92 because L1–L3 are saturated), and LoRA
fine-tuning (not blocked technically, but this repo has no training path, a trained model is a
different subject needing its own baselines, and **their own paper answers the obvious question** —
cold-start alone gives 63.46% on MATH against their RL-trained 74.18%). Both are now documented in
`docs/positioning/budget_prediction.md` and `docs/methods/training_ladder.md` rather than left as omissions.

---

## 16. Current session: four retractions, the literature, and two machines running

*2026-10-03 → 10-05. This section supersedes §14's contribution list; §14 is kept as the record of
what we believed before the sample grew.*

### 17.1 Four conclusions were withdrawn when the sample grew

| n=30 claim | outcome at n=120 |
| --- | --- |
| Q6_K is 10 points more accurate than Q4_K_M | +5.3 points, p = 0.165 |
| precision and budget are independent | both within 1 point at every low budget |
| a 1,024-token budget collapses AIME by 40 points | an answer-cap artifact; the real cost is ~5 points, not established |
| **allocation has no headroom on MATH500** | **a Pareto-improving oracle, +2.5 to +6.7 points, on the frontier for every model** |

**Every one moved in the direction of the smaller sample overstating a clean result**, and **every
one was caught by a cross-check — a second script, a second machine, a second metric — never by
re-reading.** That is now ground rule 3 in `TASKS.md`.

Two further errors were found in the *corrections themselves*: my first version of the headroom
correction compared the oracle against the globally cheapest fixed budget instead of the most
accurate one, which manufactured a saving that did not exist (`scripts/oracle_pareto.py` settles it);
and my first version of the self-consistency analysis counted **raw** prediction strings, which
splits the vote on formatting (`\dfrac{1}{2}` vs `\frac{1}{2}`) and reported 83.3% as 66.7%.

### 17.2 The literature position, with the novelty verdicts

Two of four contributions are anticipated and the docs say so plainly. Full detail in
`docs/positioning/prior_work.md`, which marks each entry's **verification status** — read directly, or reported
by the survey subagent.

| our claim | verdict |
| --- | --- |
| flat accuracy-vs-budget curve | **published twice** (Coupling Tax arXiv:2605.07686; Ma et al. arXiv:2504.09858). Replication only |
| the relocation correction λ | **novel as stated** — no λ-equivalent or `(1+λ)` correction found. But the **raw two-channel measurement is published** in Elastic Reasoning's Figure 7 (arXiv:2505.05315), and split metering is standard API practice |
| the decision procedure | **partially anticipated** — the Coupling Tax publishes `F_L(b)` by that name *with numbers*, an oracle min-sufficient-budget router, **and** a learned allocator scored against the oracle bound (77% of it, GSM8K). What is ours is the a-priori packaging and the refinement that **headroom, not tail saturation, decides** |
| zero-headroom negative result | **withdrawn by our own data** |
| cross-family replication at matched seed | methodology-level; closest is model-dependent truncation robustness |

**The distinction worth drawing against the Coupling Tax**, found by reading their full text: their
headline contrast is **non-thinking versus thinking**; ours is a **forced cap** via
`--reasoning-budget`. On AIME at B=1024, 89% of output is in the answer channel and reasoning stops
*exactly* at the cap — not the model choosing not to think, but the cap closing the thinking block
and the model continuing the derivation in the visible channel. A forced cap and a non-thinking mode
share a symptom and are not the same intervention.

**Against Elastic Reasoning**, the closest antecedent of the λ measurement: they use **separate
budgets**, so their answer channel is guaranteed and their own text says solution tokens stay
"relatively stable". **Their answer channel does not inflate. Ours inflates 5–28× precisely because
the budget is shared** — so relocation is a property of the *coupled* regime, and separate budgeting
is a mitigation that removes it.

**Four commonly-miscited arXiv IDs corrected**: Inference Scaling Laws **2408.00724**, Are More LLM
Calls **2403.02419**, Large Language Monkeys **2407.21787**, and "General-Purpose Models Show Limited
Gains from Increased Budget" is **not a paper** but a section heading in 2510.06471.

### 17.3 The proposals, and why the answers were mostly "already published"

Two directions were proposed: train a length classifier, or prompt the model to estimate its own
budget. Both are published.

* **Option 2 is SelfBudgeter** (arXiv:2505.11274, Findings of ACL 2026) almost verbatim, on our
  model family, and **it requires training**: cold-start SFT then GRPO. Their own text says requiring
  the model to learn the format, predict a budget, adhere to it and hold accuracy "proved excessively
  challenging"; the prompt-first format is their *cold-start stage*. A prompt-only attempt exists
  (ChicagoHAI `lm-predict-thinking-codex`) and reports MAE ≈ 198, correlation ≈ 0.14, 83% of cases
  over budget — but on **Qwen2.5-0.5B with 20 GSM8K items and accuracy 0**, so it is underpowered to
  say anything about accuracy.
* **Option 1 has five precedents.** The Coupling Tax's learned allocator already reports the number
  ours would be measured against.

**Implemented anyway, because the evaluation is open:** `--mode selfbudget` runs SelfBudgeter's
template **verbatim** (transcribed from their Figure 3, including the request for "the total number
of tokens"), **prepended to the user turn** rather than sent as a system message — R1-Distill-Qwen
has no system role, so a system message is dropped or folded in unpredictably, and that was a real
defect in my first implementation. Two phases, because the thinking budget is a server-level flag:
estimate, then group by predicted budget and apply. Design decisions recorded in code: predictions
snap **up** to the grid (down would truncate the reasoning the model said it needed), the estimation
generation is **charged** to the question, and **the parse rate is a first-class result** rather than
a diagnostic. `scripts/test_selfbudget_pipeline.py` — 22 checks, GPU-free, transport stubbed.

**The training cost ladder** (`docs/methods/training_ladder.md`): zero-shot → few-shot → LoRA cold-start →
LoRA+RL, with the stopping rule between rungs. Rung 2 (few-shot) was missing from the original plan
and should have come first: it is free and it separates *cannot produce the format* from *cannot
estimate its own length*. Implemented as `--budget-fewshot-k`, with exemplar budgets taken from
**measured** unconstrained lengths (never invented — an invented number would make a positive result
unattributable) and excluded by question id from the scored set.

### 17.4 Engineering, on two machines

* **QwQ-32B MATH500 greedy: 90.8% at 4,242 tok/q, no errors.** It spends **2.2× more on the questions
  it fails** (8,507 tokens against 3,812) — overthinking measured on a 32B, buying nothing.
* **A per-question single sample at temperature 0.6 makes a 20,000-token generation
  indistinguishable from a hang on disk.** `max_tokens=32768` allows a 10-minute generation and the
  record file's mtime does not move. Check `/slots`, not mtimes. This was misdiagnosed as a stall
  before the server log was read.
* **`ssh.exe` cannot reach the 5090.** It cannot resolve the DSH alias `win-5090` and has no
  credential for the raw address. The DSH `ssh_exec` tool works; a pwsh script cannot call it. A
  monitor that shells out to ssh reads "unreachable" as "idle" — the same conflation that twice made
  a watcher declare a running sweep finished. Replaced with an HTTP `/slots` probe that exits
  `2 = UNREACHABLE`, never idle.
* **The reused run directory was checked for contamination** before trusting it: 2 records, 2 unique
  ids, no duplicates, despite the directory name dating from two days earlier.
* The remote plan's **6 arms are 2,160 records**, not 6: each `fixed` arm is 6 budgets × 120
  questions. Measured 57–59 tok/s with a heavy tail, so 12–20 h — not the 1.4 h that the first two
  records suggested.

### 17.5 What this changes about the paper

The contribution list moved: the **relocation correction** and the **single-sample noise floor** are
now the load-bearing pieces, and the flat curve is explicitly a replication. `docs/paper/plan.md`
carries the four-contribution framing and `docs/findings/headroom_correction.md` the retraction. `README.md`,
`TASKS.md` and this section are now consistent with `scripts/headline_numbers.py`, which prints the
authoritative matched-seed set so no document has to be hand-updated again.

---

## 17. File inventory (first session)

Everything produced in the first session, with what it is for. Kept for reference; the current
toolkit is larger, and `docs/` plus `scripts/` hold the up-to-date material.

### Documents

Everything produced this session, with what it is for.

### Documents

| File | Contents |
| --- | --- |
| `PROGRESS.md` | This file — the narrative record |
| `taco.local/HARDWARE_MODEL_ASSESSMENT.md` | Hardware spec, measured fit matrix, model comparison, dataset choice, compute budget |
| `taco.local/EXPERIMENT_SETUP.md` | The exact experiment setup: serving config, budget forcing, baselines, metrics, and the preliminary sweep in §9b |

> Both of the above were moved into `taco.local/` by a teammate working in this repo during the
> same session. `EXPERIMENT_SETUP.md` was authored as `EXPERIMENT_SETUP.md` in the root.

### Scripts

| Script | Purpose | Status |
| --- | --- | --- |
| `scripts/serve_primary.ps1` | Reference launch for the chosen model under the 10 GB cap | **working, use this** |
| `scripts/fit_matrix.py` | Measures VRAM/RAM for 8B configs (first pass, includes f16 baselines) | working |
| `scripts/fit_matrix2.py` | Second fit pass: finds the largest context under 10 GB | working |
| `scripts/fit_27b.py` | Measures whether a 27B model is servable at 16/24/32 GPU layers | **run by a teammate late in the session**; confirmed serving at 8,830 MB VRAM / 0.8 GB free RAM. Full matrix had not completed |
| `scripts/budget_sweep.py` | Budget-forcing sweep; one server launch per budget | working |
| `scripts/prompt_ablation.py` | Compares system prompts; produced the unbudgeted overthinking evidence | working |
| `scripts/diagnose_termination.py` | Separates "never terminates" from "broken quantization" | working |
| `scripts/pilot_difficulty.py` | Difficulty-stratified pilot, streams per-question JSONL | working; **no successful run yet** (see note below) |
| `scripts/probe_model.py` | Quick throughput / thinking-length probe for any model | working |
| `scripts/benchmark.py` | Pre-existing runner (tokens, TTFT, latency, grading) | pre-existing |
| `scripts/prepare_data.py` | Pre-existing pinned dataset downloader + SHA-256 manifest | pre-existing |

> **`scripts/pilot_difficulty.py` has not yet produced results.** Three attempts were aborted —
> twice because the server config violated the 10 GB cap, once because the budget sweep was
> prioritised instead. `results/pilot_difficulty.jsonl` therefore does not exist. The script is
> believed correct but is **unvalidated end-to-end**; treat it as such.

### Results

| File | Contents |
| --- | --- |
| `results/budget_sweep.jsonl` | 23 generations — the preliminary sweep in §7. **Partial**: only B=256/512/1024 complete (5 of 6 questions) plus B=2048 (5 of 6); the run was stopped when results were consolidated |
| `results/fit_matrix.json` | First VRAM fit pass (6 configs) |
| `results/fit_matrix2.json` | Second VRAM fit pass (7 configs) — the 10 GB-compliant table |
| `results/prompt_ablation.json` | The four system prompts against the Level-1 problem that never terminated |

**Dataset state:** `data/math500_test.jsonl` (500), `data/gsm8k_test.jsonl` (1,319),
`data/gsm8k_train.jsonl` (7,473), `data/gsm8k_calibration.jsonl` (500), plus
`data/manifest.json` with pinned revisions and hashes.

### Removed

One-off scratch scripts deleted at the end of the session to keep the tree clean:
`_check_datasets.py`, `_fit_check.py`, `_list_repos.py`, `_probe_budget_fields.py`,
`_run_qwq_server.ps1`, `_stats.py`, `_summarize_sweep.py`, `budget_forcing_check.py`, and the
extracted handout text `.handout.txt`. To regenerate the sweep tables, read
`results/budget_sweep.jsonl` directly — it is plain JSONL.

# Experiment Setup

*Working reference for the CSE 5539 project. Hardware measurements are real; items marked
**[verify]** still need confirming before they go into the paper.*

---

## 1. Scientific question

Reasoning models spend a large and highly variable number of tokens thinking before they commit
to an answer. On our machine an easy MATH500 Level-1 problem consumed **12,288 tokens without
producing an answer at all**, while "what is 2+2" terminates correctly in **190 tokens**.

**Hypothesis:** under a fixed average test-time compute budget, allocating thinking budget
*per question* (more to hard questions, less to easy ones) and stopping generation when
intermediate reasoning has stabilized achieves equal or better accuracy than a single fixed
budget applied to every question — at substantially lower average token cost.

**Primary metric:** accuracy at matched average generated tokens. Reported as a Pareto curve of
accuracy vs. mean tokens/query, plus token savings at iso-accuracy.

---

## 2. Hardware and the 10 GB cap

| Component | Value |
| --- | --- |
| CPU | AMD Ryzen 7 8700G, 8C/16T @ 4.2 GHz |
| RAM | 30.6 GB total; ~11 GB free once the model is loaded with the desktop open |
| GPU | AMD Radeon RX 6700 XT, **12 GB VRAM** — *self-imposed working cap: 10 GB* |
| Backend | llama.cpp **Vulkan** build (`llama.cpp-win-x86_64-vulkan-avx2@2.46.0`) |

> The WMI `AdapterRAM` field reports this card as 4 GB. That is a well-known 32-bit overflow
> bug; measured dedicated usage reaches 11.6 GB. Don't trust WMI for the VRAM figure.

No ROCm path is usable for RDNA2 (`gfx1031`) on Windows, so Vulkan is the correct backend.

---

## 3. Model

**Primary: `DeepSeek-R1-0528-Qwen3-8B`, Q3_K_L** (4.13 GB, already on disk).

Chosen because it:
- fits a 16k context entirely on the GPU inside the 10 GB cap;
- decodes at **50–60 tok/s**;
- emits a clean, separate `reasoning_content` field, so thinking length is measurable directly
  rather than inferred;
- is a Jan-2025-era model (R1 lineage) with an established literature to compare against;
- **demonstrably overthinks on math**, which is the behaviour under study.

**Secondary (generalization): `DeepSeek-R1-Distill-Qwen-7B` Q4_K_M** (~4.7 GB, to download) —
the most-cited baseline in the overthinking / early-exit literature, so results are directly
comparable to prior work.

**Rejected, with reasons measured rather than assumed:** see §5.

---

## 4. Exact serving configuration

`scripts/serve_primary.ps1`:

```powershell
llama-server.exe `
  --model ...\DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf `
  --host 127.0.0.1 --port 1236 `
  --ctx-size 16384 `
  --n-gpu-layers 99 `
  --threads 8 `
  --cache-type-k q4_0 --cache-type-v q4_0 `
  --flash-attn on `
  --jinja `
  --reasoning-format deepseek `
  --parallel 1 `
  --alias dsr1-8b
```

**Measured: 9,147–9,569 MB VRAM, 11.1 GB system RAM still free.** Inside the cap.

### Two flags that are load-bearing

| Flag | Why it matters |
| --- | --- |
| `--cache-type-k/v q4_0` | The **only** reason 16k fits. At `f16` the 16k KV cache costs 2.25 GB → 11,355 MB total (over cap). At `q4_0` it costs ~0.56 GB → 9,569 MB. |
| `--parallel 1` | llama.cpp's default of 4 slots multiplies the KV allocation by 4 and splits the context. With 4 slots we measured decode collapse to **22 tok/s** vs **60 tok/s** with 1 slot. |

### Measured fit matrix

| Config | Context | KV | Peak VRAM | Free RAM | ≤10 GB |
| --- | --- | --- | --- | --- | --- |
| 8B Q3_K_L | 4k | f16 | 9,438 MB | 12.2 GB | yes |
| 8B Q3_K_L | 8k | q8_0 | 9,487 MB | 11.4 GB | yes |
| 8B Q3_K_L | 8k | f16 | 10,103 MB | 6.3 GB | marginal |
| 8B Q3_K_L | 12k | q8_0 | 9,775 MB | 11.2 GB | yes |
| **8B Q3_K_L** | **16k** | **q4_0** | **9,569 MB** | **11.1 GB** | **yes — chosen** |
| 8B Q3_K_L | 16k | q8_0 | 10,222 MB | 6.6 GB | marginal |
| 8B Q3_K_L | 32k | q4_0 | 10,324 MB | 6.5 GB | no |
| Qwen3-8B Q4_K_M | 8k | f16 | 10,609 MB | 9.9 GB | no |
| Qwen3-8B Q4_K_M | 16k | q8_0 | 10,707 MB | 9.8 GB | no |
| QwQ-32B Q4_K_M, 24/64 layers GPU | 8k | q4_0 | 12,271 MB | **1.1 GB** | no |

Reproduce with `python scripts/fit_matrix.py` and `scripts/fit_matrix2.py`.

---

## 5. Rejected models

**QwQ-32B Q4_K_M** (18.5 GB, on disk). Served successfully with 30/64 layers on GPU, but:
**12,200 MB VRAM** and only **1.1–1.7 GB free system RAM**, with the server committing 22 GB.
The run was aborted deliberately to avoid freezing the machine. Reaching it would need a Q2_K
quant — the quality loss would confound the accuracy measurements this project depends on — or a
much smaller context, which truncates the long thoughts under study. Either breaks the design.

**Qwen3-8B Q4_K_M** exceeds the 10 GB cap at every context worth using (table above).

---

## 6. Budget forcing — the core control knob

`llama-server` implements budget forcing **natively**, which removes the need for custom
sampling code:

```
--reasoning-budget N           token budget for thinking: -1 unrestricted, 0 immediate end
                               (env: LLAMA_ARG_THINK_BUDGET)
--reasoning-budget-message M   message injected before the end-of-thinking tag
--reasoning-format deepseek    puts thoughts in message.reasoning_content
```

Behaviour: once the model has spent `N` thinking tokens, the server injects the end-of-thinking
tag so the model must commit to an answer with its remaining budget.

**Confirmed working.** With `--reasoning-budget 256` on a MATH500 Level-1 problem, the model was
forced to commit and produced the **correct** answer (`\boxed{\sqrt{51}}`) — a question it had
failed to answer at all when left unbudgeted.

### It is a server-level flag, not a request field

This cost us time, so record it clearly: **the budget cannot be set per request.** We tested four
plausible request fields against `/v1/chat/completions`:

| Request field | Honoured? |
| --- | --- |
| `reasoning_effort` | **no** |
| `chat_template_kwargs.enable_thinking` | **no** |
| `reasoning_budget` | **no** |
| `thinking_budget` | **no** |

All four returned HTTP 200 and generated normally — llama.cpp **silently ignores unknown fields**
instead of erroring, which makes this easy to misdiagnose as "the budget has no effect".
Consequence: the sweep launches **one server process per budget**;
`scripts/budget_sweep.py` manages that lifecycle automatically.

Also worth reporting as a finding: even with `--reasoning-budget 256`, the model still spent
~8.5k tokens before committing. The flag governs *when commitment is forced*, not a hard cap on
the count.

**Baselines**
1. **Greedy CoT**, no budget cap — the unbounded reference.
2. **Fixed budget forcing**, `B ∈ {256, 512, 1024, 2048, 4096}` applied uniformly. *This is the
   baseline the method must beat.* The obvious reviewer objection is "why not just cap every
   question at B tokens?", so the comparison has to be against the **best** fixed B, not a
   strawman.
3. **SC@N** — sample N paths at temperature, majority-vote the extracted answer.
4. **Oracle allocation** — post-hoc upper bound, compute given only to questions that are
   solvable.

**Proposed method**
1. **Difficulty estimate** from an initial cheap rollout (thinking length, token entropy,
   self-consistency of the first steps).
2. **Macro allocation:** choose per-question budget `B_i ∈ [B_min, B_max]`.
3. **Micro early stopping:** monitor step-level consensus across sampled paths; truncate when
   agreement is stable, fall back to full length when variance stays high.

> **Why the method is not optional here:** this model frequently does not terminate on its own
> (§1). Early stopping therefore cannot be a purely prompted decision — it must be a token
> budget plus forced commitment. That is exactly budget forcing, which is why the adaptive
> layer sits *on top of* budget forcing rather than replacing it.

---

## 7. Datasets

| Dataset | n | Difficulty | Role |
| --- | --- | --- | --- |
| **MATH500** | 500 | levels 1–5; counts {1:43, 2:90, 3:105, 4:128, 5:134}; gold solution length rises monotonically 243→364→459→506→816 chars | **Primary.** Only dataset with a built-in difficulty label, so it directly tests whether the allocator spends more on L5 than L1. Already downloaded. |
| **GSM8K-Platinum** | 1,209 | easy, cleaned | Tests whether compute is actually saved on easy inputs, with less label noise. Parquet; `pyarrow` installed. |
| AMC23 + AIME 2024 | 40 + 30 | very hard, integer answers | Hard tail. Longest thinking, largest potential savings, trivial exact grading. |
| GSM8K test | 1,319 | easy | Already downloaded; fallback and calibration source. |
| Calibration | 500 | mixed | Drawn **evenly across MATH levels 1–5**. A uniform draw from MATH training is skewed hard and would mis-fit the stopping thresholds. |

**Answer extraction:** last `\boxed{...}` (nested-brace aware) or `####`. Grading currently uses
conservative normalized exact match plus exact rational equivalence — **not** general symbolic
equivalence, so equivalent-but-differently-written answers are undercounted. Worth noting as a
limitation, and worth improving if time allows.

---

## 8. Evaluation metrics

- **Accuracy** — exact match of the normalized final answer.
- **Mean generated tokens per query** — primary cost proxy, from `usage.completion_tokens`.
- **Thinking tokens** — from `reasoning_content` length, which this server exposes properly.
- **Token savings** = `100 × (1 − adaptive_mean_tokens / baseline_mean_tokens)`.
- **Pareto curve** — accuracy vs. mean tokens.
- **Overthinking rate** — fraction of questions where a longer budget lowers accuracy. Directly
  quantifies the headroom early stopping can recover.
- **Answered rate** — fraction of questions producing any answer content. Non-trivial here,
  since unbudgeted runs often never commit.

---

## 9. Compute budget (at ~55 tok/s)

| Stage | Generations | Est. tokens | Wall-clock |
| --- | --- | --- | --- |
| Greedy CoT, MATH500-300 + GSM8K-300 | 600 | ~1.3 M | ~7 h |
| SC@N, K=8, MATH500-300 + GSM8K-300 | 4,800 | ~10.6 M | ~54 h |
| Fixed budget sweep, B ∈ {256…4096}, 150 q | 750 | ~0.9 M | ~5 h |
| Adaptive method | ~1,500 | ~2.5 M | ~13 h |
| Hard tail K=8, 70 q | 560 | ~5.0 M | ~25 h |
| Ablations | ~2,000 | ~3.5 M | ~18 h |
| **Total** | | | **~5 days continuous** |

Too long. Reductions that keep the result meaningful:
1. **K=8 only on the hard tail and MATH L4–L5; K=4 on L1–L3** is ample to show easy-case savings.
2. **Stratify MATH500 to 60 × 5 = 300**, preserving the full range with usable per-level n.
3. **Keep the hard tail** (70 × K=8 ≈ 25 h) — it produces the most dramatic curves.
4. **Cap baselines with budget forcing** so a non-terminating SC@N baseline doesn't burn 14k on
   every path.

---

## 9b. Preliminary budget sweep (23 generations — smoke test, not results)

Design: MATH500, 2 questions per level at levels 1/3/5, 4 budgets, temperature 0.6, 16k context,
`--reasoning-budget` set at server launch. Raw data: `results/budget_sweep.jsonl`.

| B | n | mean tokens | accuracy | hit token limit |
| --- | --- | --- | --- | --- |
| 256 | 6 | 4,724 | 83% | 1/6 |
| 512 | 6 | 5,446 | 67% | 2/6 |
| 1024 | 6 | 3,652 | 67% | 1/6 |
| **2048** | **5** | **2,450** | **100%** | **0/5** |

### Main finding: low budgets relocate the waste, they do not remove it

At low thinking budgets the model does **not** produce a short committed answer — it panics into
the **answer channel**, emitting huge redundant prose. Every token-limit failure shares one
signature: tiny reasoning, gigantic content.

| B | level | tokens | reasoning chars | **content chars** | correct |
| --- | --- | --- | --- | --- | --- |
| 256 | 5 | 14,336 | 701 | **31,898** | no |
| 512 | 1 | 14,336 | 1,574 | **41,567** | no |
| 512 | 5 | 14,336 | 1,360 | **32,235** | no |
| 1024 | 5 | 14,336 | 2,700 | **30,294** | no |

Contrast B=2048, which works: **5,377 chars thinking, 1,038 chars answering**, 100% correct.

**Mechanism:** forcing `</think>` closed early does not make the model conclude; it makes it
abandon reasoning and pad the answer. `--reasoning-budget` therefore governs *when commitment is
forced*, not how much total work is done — a naive "just cap thinking" policy can **increase**
total tokens. This is a genuine, measured criticism of naive budget capping and a promising
angle for positioning against the surveyed work.

**One problem dominated the failures:** `test/precalculus/768.json` (Level 5) hit the token limit
at B=256, 512 **and** 1024, and was the only Level-5 failure. Best qualitative example so far.

**Level 3 was stable and correct at every budget** (410–1,853 tokens, 100%). The budget's effect
concentrates on the hard tail — exactly where adaptive allocation should pay off.

> **Do not put these accuracy figures in the paper.** n=2 per cell, single run, temperature 0.6;
> the B=512/B=1024 dip is plausibly noise. The *mechanism* finding is the durable part and is
> visible in all four failures.

**Need to fix before scaling up:** four generations each waste the full 14,336 tokens on answer
padding. Add an `--n-predict` cap on the answer phase, or a stop sequence, before running the
stratified 300-question set — otherwise the sweep is far more expensive than the table in §9
assumes.

---

## 10. Implementation notes and open items

**Already working**
- `scripts/prepare_data.py` — pinned downloads with SHA-256 manifest. Datasets verified present.
- `scripts/fit_matrix.py`, `fit_matrix2.py` — VRAM/RAM measurement harness.
- `scripts/pilot_difficulty.py` — difficulty-stratified pilot, streams one JSONL record per question.
- `scripts/budget_sweep.py` — budget-forcing sweep; **launches one `llama-server` per budget**,
  because the budget is a server flag (see below).
- `scripts/serve_primary.ps1` — the reference launch above.
- `scripts/benchmark.py` — existing runner (token usage, TTFT, latency, grading). Reusable
  grading and `extract_answer` are imported by the newer scripts.

**Must fix before final numbers**
- `configs/local-defaults.json` still points at `qwen2.5-math-7b-instruct` and injects a
  `"Please reason step by step…"` system prompt. R1-distills should receive the **raw problem**
  with no CoT system prompt. Prompt choice measurably changed thinking length (raw 11,030 chars
  vs R1-scaffold 13,521 chars) though not termination behaviour.
- **[RESOLVED]** The thinking budget is **not** settable per request. `reasoning_effort`,
  `chat_template_kwargs.enable_thinking`, `reasoning_budget`, and `thinking_budget` are all
  **silently ignored** by `/v1/chat/completions` (HTTP 200, normal generation). It must be set at
  server launch via `--reasoning-budget` / `LLAMA_ARG_THINK_BUDGET`. `scripts/budget_sweep.py`
  handles this by starting one server per budget.
- **[verify]** Whether a `/think`-suppression or continuation trick is needed to make the model
  think *longer* than its natural stop, for the upper end of the budget sweep.
- Contamination check: these models have likely seen GSM8K and MATH. AIME 2025 postdates most
  releases and is a cleaner test. **[verify]** run this.

**Deliberate limitation to state in the paper:** efficiency results measured on a 12 GB
consumer AMD GPU with a Q3-class quant and a q4_0 KV cache do not transfer quantitatively to
datacenter serving. The *relative* comparison between allocation policies is the transferable
claim, not the absolute token counts or latencies.

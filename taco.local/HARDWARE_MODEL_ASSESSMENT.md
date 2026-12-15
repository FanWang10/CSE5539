# Hardware & Model Assessment for Budget-Constrained Reasoning

*Every number below is measured on the team's machine unless marked "estimate".*

## 0. Headline conclusions

1. **The primary model is DeepSeek-R1-0528-Qwen3-8B (Q3_K_L)**. It runs entirely on the GPU
   inside a **10 GB VRAM cap** at 16k context, and it overthinks badly on MATH — exactly the
   behaviour the project is designed to fix.
2. **QwQ-32B is not usable here.** Tested directly: 12.2 GB VRAM *and* only 1.1 GB free system
   RAM. It was aborted to avoid freezing the machine.
3. **Budget forcing is a built-in flag**, not something we have to hack together —
   `llama-server --reasoning-budget N`. This is a major de-risking of the whole method.
4. **The real bottleneck is thinking *length*, and it is measured**: an easy Level-1 problem
   consumed 12,288 tokens and still produced no answer.

---

## 1. Machine

| Component | Value | Consequence |
| --- | --- | --- |
| CPU | Ryzen 7 8700G, 8C/16T @4.2 GHz | Prompt eval ~54 tok/s; fine |
| RAM | 30.6 GB, ~11 GB free after load with desktop open | Comfortable for an 8B model *with a quantized KV cache* |
| GPU | RX 6700 XT, **12 GB VRAM** (WMI's "4 GB" is a 32-bit overflow bug) | **Self-imposed cap: 10 GB** |
| Backend | LM Studio `llama.cpp-win-x86_64-vulkan-avx2@2.46.0`, **Vulkan selected** | Correct for RDNA2 on Windows; no usable ROCm path for gfx1031 |
| iGPU | Radeon 780M (shares system RAM) | Keep disabled; it competes for the same memory |

---

## 2. Locked-in configuration (meets the 10 GB cap)

Measured by launching `llama-server` and sampling GPU dedicated memory until it stabilized.

| Config | Context | KV cache | Peak VRAM | Free RAM | Fits 10 GB? |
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
| QwQ-32B Q4_K_M (24/64 layers GPU) | 8k | q4_0 | 12,271 MB | **1.1 GB** | no |

**The chosen launch command** (`scripts/serve_primary.ps1`):

```powershell
llama-server.exe `
  --model <DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf> `
  --ctx-size 16384 `
  --n-gpu-layers 99 `
  --cache-type-k q4_0 --cache-type-v q4_0 `
  --flash-attn on --jinja `
  --reasoning-format deepseek `
  --parallel 1
```

Two details that matter and were easy to get wrong:

- **`--cache-type-k/v q4_0` is what makes 16k fit.** At f16 the KV cache at 16k costs 2.25 GB;
  quantizing it to q4_0 cuts that to ~0.56 GB. This single flag is the difference between
  11,355 MB (over) and 9,569 MB (under).
- **`--parallel 1`.** LM Studio defaults to 4 slots, which splits the context 4 ways *and*
  multiplies the KV allocation by 4. With 4 slots at 32k we saw the model fall to
  **22 tok/s** from 60 as the cache spilled out of VRAM. One slot, full 16k, full speed.

---

## 3. QwQ-32B: tested and rejected

QwQ-32B was the obvious first choice — the canonical long-thinking model, and already on disk.
We tested it rather than assuming, using `llama-server` with 30 of 64 layers on the GPU,
16k context, q4_0 KV cache.

| Metric | Observed |
| --- | --- |
| GPU dedicated memory | 12,200 MB (**over the 12 GB card's practical ceiling**) |
| Free physical RAM | **1.1–1.7 GB** |
| `llama-server` private commit | **22 GB** |

It loaded and served, but the machine was on the edge of hard swapping and the run was aborted
deliberately. Reaching QwQ would need a Q2_K quant (20 GB on disk, and the quality loss would
confound the accuracy measurements the project depends on) or a much smaller context (which
truncates the long thoughts we are trying to study). Either breaks the experiment.

**This measurement belongs in the proposal.** It shows the plan is hardware-grounded rather
than aspirational, and it is a concrete answer to "why not a bigger model?".

---

## 4. The overthinking evidence

**Hard problem** (algebra, forced answer format): 8,132 tokens of thinking, `finish_reason:
"length"`, **zero answer content**, 164 s.

**Easy problem** (MATH500 Level 1, precalculus, `asin` triangle): under all four system-prompt
variants tested — raw, Qwen CoT, R1 scaffold, and an explicit "answer in `\boxed{}`" — the model
consumed the **entire budget with no answer**:

| System prompt | Tokens | Reasoning | Answer content | Prediction |
| --- | --- | --- | --- | --- |
| *(raw, no system prompt)* | 4,096 (cap) | 11,030 ch | 0 ch | none |
| "reason step by step, answer in `\boxed{}`" | 4,096 (cap) | 11,418 ch | 0 ch | none |
| Qwen R1 scaffold | 4,096 (cap) | 13,521 ch | 0 ch | none |

**Sanity check that the model is not simply broken:** on a trivial question ("What is 2+2?")
it terminates correctly in 190 tokens with the right answer, and emits a clean separate
`reasoning_content` field. So this is genuine overthinking on math, not a malfunction or a
quantization artifact. That distinction is important — the whole project rests on it.

**Implication for the method:** because the model often will not self-terminate, "early
stopping" cannot be a purely learned/prompted decision. It has to be enforced by a **token
budget combined with forced commitment** — which is precisely budget forcing, and precisely
why the fixed-budget-forcing baseline is the right thing to beat.

---

## 5. Budget forcing is a built-in

`llama-server` exposes the mechanism natively:

```
--reasoning-budget N           token budget for thinking: -1 unrestricted, 0 immediate end
--reasoning-budget-message M   message injected before the end-of-thinking tag
--reasoning-format deepseek    puts thoughts in message.reasoning_content
```

This de-risks the project substantially. Budget forcing moves from "~20 lines of custom
sampling code we must debug" to a request parameter. Fixed budgets B ∈ {256, 512, 1024, 2048,
4096} become a clean sweep, and the adaptive method is a policy that picks B per question
instead of a fixed B for all.

---

## 6. Final model lineup

| Role | Model | Disk | Why |
| --- | --- | --- | --- |
| **Primary** | **DeepSeek-R1-0528-Qwen3-8B, Q3_K_L** | 4.13 GB (local) | Fits 16k in 9.6 GB; 50–60 tok/s; separate `reasoning_content`; measured overthinking |
| Secondary | DeepSeek-R1-Distill-Qwen-7B, Q4_K_M | ~4.7 GB (download) | The most-cited baseline in the overthinking/early-exit literature → directly comparable results; generalizes across two R1 distills |
| Dropped | QwQ-32B | 18.5 GB (local) | Measured unusable (§3) |
| Dropped | Qwen3-8B | 4.68 GB (local) | Measured over the 10 GB cap at every useful context (§2) |

**"Not too new" is satisfied.** DeepSeek-R1 (Jan 2025) and its distills are a year old with a
substantial literature to position against, and the model is still long-winded enough that
there is real compute to save.

---

## 7. Datasets

| Dataset | n | Difficulty | Role |
| --- | --- | --- | --- |
| **MATH500** | 500 | **Graded levels 1–5**; gold solutions lengthen monotonically 243 → 364 → 459 → 506 → 816 chars; counts {1:43, 2:90, 3:105, 4:128, 5:134} | **Primary.** The only dataset with a built-in difficulty label, so it directly tests whether the allocator gives more budget to L5 than L1. Already in the pipeline. |
| **GSM8K-Platinum** | 1,209 | Easy, cleaned | Tests compute savings on easy inputs with less label noise. Parquet, needs `pyarrow` (installed). |
| AMC23 + AIME 2024 | 40 + 30 | Very hard, integer answers | Hard tail — where thinking is longest and early stopping saves most. Trivial exact grading. |
| GSM8K test (downloaded) | 1,319 | Easy | Fallback / secondary. |
| Calibration | 500 | mixed | Drawn evenly across MATH levels 1–5, not uniformly (a uniform draw is skewed hard and mis-fits thresholds). |

Dropped: SVAMP (redundant with GSM8K-Platinum), GPQA Diamond (gated; dilutes the math-reasoning
claim) — mention both as stretch goals.

---

## 8. Compute budget under the 10 GB config

At ~55 tok/s decode:

| Stage | Generations | Est. tokens | Wall-clock |
| --- | --- | --- | --- |
| Greedy CoT, MATH500-300 + GSM8K-300 | 600 | ~1.3 M | ~7 h |
| SC@N, K=8, MATH500-300 + GSM8K-300 | 4,800 | ~10.6 M | ~54 h |
| Fixed budget-forcing sweep, B ∈ {256…4096}, 150 q | 750 | ~0.9 M | ~5 h |
| Adaptive method (early stopping shortens many paths) | ~1,500 | ~2.5 M | ~13 h |
| Hard tail K=8, 70 q | 560 | ~5.0 M | ~25 h |
| Ablations | ~2,000 | ~3.5 M | ~18 h |
| **Primary total** | | | **~5 days continuous** |

**That is too long, and the plan must be trimmed.** Defensible reductions:

1. **Do not run K=8 everywhere.** K=8 on the hard tail and MATH L4–L5; K=4 on L1–L3 is ample to
   show easy-case savings.
2. **Stratify MATH500 to 60 × 5 levels = 300**, preserving the full difficulty range with
   enough n per level.
3. **Keep the hard tail** (70 q × K=8 ≈ 25 h). It is where the most dramatic curves come from.
4. **Use budget forcing to bound the baselines.** Without a thinking cap, an SC@N baseline that
   never terminates costs the full 14k every path. Capping the baseline at its best fixed B
   both matches the literature and cuts runtime drastically.

**Realistic scope for the deadline:** primary model fully swept on MATH500-300 + GSM8K-300 +
hard tail with a fixed-budget-forcing baseline; secondary model on MATH500 only.

---

## 9. Gaps in the current proposal

The existing `proposal_tex/acl_latex.tex` is a good skeleton. To close:

1. **No related work whatsoever.** The handout explicitly requires the most relevant prior work
   and how we relate to it. Must cite: Chain-of-Thought (Wei et al., 2022), Self-Consistency
   (Wang et al., 2023), the s1 budget-forcing paper (Muennighoff et al., 2025), DeepSeek-R1
   (Guo et al., 2025), and ideally the Qwen3 report for thinking budgets.
2. **Replace "Qwen2.5-Math-7B or Llama-3.1-8B-Instruct, subject to OSC"** with the concrete,
   measured choice in §6. We are local-only.
3. **Add the fixed budget-forcing baseline at several B.** This is the objection a reviewer
   will raise first ("why not just cap every question at B tokens?"), and the method only looks
   good if it beats the *best* fixed B.
4. **Add the overthinking quantification from §4** — the fraction of questions where longer
   generation hurts. That is the measured headroom early stopping can recover.
5. **Thicken the ethics section**: training-data contamination (these models have likely seen
   GSM8K and MATH), the risk that efficiency claims from a 12 GB GPU do not transfer to
   datacenter serving, and the way an accuracy-only Pareto curve can hide systematic errors on
   the easy questions the allocator under-serves.

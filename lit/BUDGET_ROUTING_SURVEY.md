# Budget / Routing-Level Adaptive Reasoning — Verified Paper Survey (CSE5539)

**Compiled:** 2026-09-28 · **Method:** every arXiv ID below was resolved by fetching `https://arxiv.org/abs/<id>` and reading the *real* title/authors/version history **before** any content was extracted; full text was then read from the arXiv HTML of the current version, the ar5iv HTML, and the papers' official code repositories. Numbers are transcribed from the tables as fetched. Anything I could not read is marked **"not stated in accessed text"** — I never fill gaps from memory or from an ID alone.

**Framing caveat resolved up front.** The task flagged `2601.18146` (Jan 2026) and `2512.14048` (Dec 2025) as possibly fabricated because the IDs look "future-dated". **Both papers are real and both titles match the citations exactly.** The reason the IDs looked impossible is that today's date is **2026-09-28**, so a January-2026 and a December-2025 submission are both in the past. No fabricated citation was found in this batch. Details in the verification section.

**Bottom line for the deliverable:** all three papers fit the parent's taxonomy slot "Budget/Routing-level" (`reference_papers/List.md` lines 75–79), but they are *not* interchangeable: **SelfBudgeter is a training method** (cold-start SFT + budget-guided GRPO that teaches a model to emit its own token budget), while **Think When Needed** and **RoutingGen are inference-time routers** (a trained lightweight router head; and a prompt-only difficulty classifier, respectively). Only SelfBudgeter changes model weights.

---

## Verification status of arXiv IDs

| Cited as | Resolved by fetching `/abs/<id>` | Title match | Real bibliographic record | Verdict |
|---|---|---|---|---|
| `2505.11274` (v6) | [arxiv.org/abs/2505.11274](https://arxiv.org/abs/2505.11274) | ✅ exact | "SelfBudgeter: Adaptive Token Allocation for Efficient LLM Reasoning", Zheng Li, Qingxiu Dong, Jingyuan Ma, Di Zhang, Kai Jia, Zhifang Sui. cs.AI; cs.CL. v1 16 May 2025 → **v6 17 Apr 2026**. No venue/acceptance comment on the abs page. | **REAL, verified** |
| `2601.18146` (v2) | [arxiv.org/abs/2601.18146](https://arxiv.org/abs/2601.18146) | ✅ exact | "Think When Needed: Model-Aware Reasoning Routing for LLM-based Ranking", Huizhong Guo, Tianjun Wei, Dongxia Wang, Yingpeng Du, Ziyan Wang, Jie Zhang, Zhu Sun. cs.IR. v1 **26 Jan 2026** → v2 16 Jul 2026. Comments: **Accepted by SIGIR 2026** (49th ACM SIGIR, 20–24 July 2026, Melbourne). | **REAL, verified — not fabricated** |
| `2512.14048` (v1) | [arxiv.org/abs/2512.14048](https://arxiv.org/abs/2512.14048) | ✅ exact | "Intention Chain-of-Thought Prompting with Dynamic Routing for Code Generation", Shen Li, Li Huang, Shaoxiong Zhan, Weifeng Sun, Tao Yin, Zhongxin Liu, Meng Yan (Chongqing Univ., Tsinghua, Zhejiang). cs.AI. v1 **16 Dec 2025** (only version). Comments: **Accepted at AAAI-2026**; also published in the AAAI proceedings (OJS article 37030 / DOI 10.1609/aaai.v40i1.37030). | **REAL, verified — not fabricated** |

**Independent corroboration of the two "suspicious" papers** (both beyond the arXiv abs page):

- `2601.18146`: the paper's official repository [github.com/Grey-z/reasoning_router](https://github.com/Grey-z/reasoning_router) opens with "This is a repository that contains code for the paper **Think When Needed: Model-Aware Reasoning Routing for LLM-based Ranking** (SIGIR 2026)." Repository tree verified via the GitHub API.
- `2512.14048`: the official repository [github.com/Guai001/RoutingGen](https://github.com/Guai001/RoutingGen) states it "contains the official implementation and evaluation code of the paper 'Intention Chain-of-Thought Prompting with Dynamic Routing for Code Generation'" and supports exactly the three models named in the paper. The AAAI proceedings PDF is indexed at [ojs.aaai.org …/37030/40992](https://ojs.aaai.org/index.php/AAAI/article/download/37030/40992).

**Version drift warning (important for citation hygiene):** SelfBudgeter's *headline compression number changed between versions.* The v2 abstract (still reproduced by third-party aggregators such as [ArxivLens](https://arxivlens.com/paperview/details/selfbudgeter-adaptive-token-allocation-for-efficient-llm-reasoning-1995-f660072b)) claims **"up to 74.47% response length compression on the MATH benchmark"**, whereas the current **v6 abstract claims "an average response length compression of 61% on math reasoning tasks"**. Cite the version you read.

**Access limitations that produced "not stated" entries** (disclosed for auditability): the harness truncates long pages, so for each paper the fetched HTML covered the abstract/method and stopped before the later experiment/discussion sections (SelfBudgeter: after §4.6; Think When Needed (arXiv v2): mid §4.1, partially recovered to §4.4 via the [ar5iv rendering](https://ar5iv.labs.arxiv.org/html/2601.18146); RoutingGen: mid-main-results table). I attempted and failed to bypass this with: `arxiv.org/pdf/...` (unsupported content type), `r.jina.ai` (HTTP 401), `dlnext.acm.org/doi/fullHtml/...` (HTTP 403 Cloudflare), `themoonlight.io` (HTTP 429), `scriptagc.wasmer.app` PDF-to-text (HTTP 410), Semantic Scholar API (HTTP 429), ArxivLens "embedded_pdf" view (no extra content). Everything below that was recovered from ar5iv, the code repos, or indexed snippets of the primary documents is labelled as such.

---

## 1. SelfBudgeter: Adaptive Token Allocation for Efficient LLM Reasoning

**Compact block — Datasets | Models | Headline results**

- **Datasets:** Cold-start SFT: GSM8K (1,500 correct samples), MATH (1,500 correct samples), s1k-1.1 (630 of 1,000 problems DeepSeek-R1 answered correctly) → **3,630 training samples, 1 epoch**. RL: **STILL-3-Preview-RL-Data, 30K samples** (built from MATH, NuminaMathCoT, AIME 1983–2023), 3 epochs. Evaluation: **GSM8K, MATH500, AIME2025**.
- **Models (exact sizes):** DeepSeek-R1-Distill-Qwen-**1.5B** (R1-1.5B) and **7B** (R1-7B) — the two models actually trained (SelfBudgeter-1.5B / -7B). Comparison models: E1-Math-1.5B, Eurus-2-7B-PRIME, Qwen-2.5-7B-Simple-RL, L1-Max(3600) reproduced on R1-1.5B.
- **Headline results:** **61% average response-length compression on math reasoning tasks while maintaining accuracy** (v6 abstract); for SelfBudgeter-1.5B vs. base R1-1.5B: GSM8K **+11.01 accuracy points at 43% of the original length**, MATH500 **+3.54 points at 44%**, AIME2025 **~30% of the original length at comparable accuracy**; SelfBudgeter-7B **48% average compression** and best accuracy on MATH500 (86.87) and AIME2025 (30.00) among the compared 7B models.

### 1.1 Bibliographic record
Zheng Li, Qingxiu Dong, Jingyuan Ma, Di Zhang (Peking University, State Key Laboratory for Multimedia Information Processing / School of CS), Kai Jia (BandAI, ByteDance), Zhifang Sui (PKU). arXiv:2505.11274 [cs.AI; cs.CL], v1 16 May 2025, **v6 17 Apr 2026**. Preprint — no acceptance/venue comment on the abs page as of access.

### 1.2 Core method (one paragraph)
SelfBudgeter makes a reasoning model emit an explicit **integer token budget before it starts solving**, then generate a solution that respects that budget. The output format is literally `<budget>an integer</budget><solution>response</solution>`. Training is **two-stage**: (1) a **cold-start SFT** phase (R1-style) that teaches only the new format, using the model's own *correct* responses with their measured lengths pre-filled into the `<budget>` field; (2) **RL with budget-guided GRPO**, whose reward simultaneously (a) forces the model to keep the predicted budget ≤ the maximum acceptable budget for that question, (b) matches the actual response length to the predicted budget within a tolerance α, and (c) guarantees that correctness dominates length so accuracy cannot fall below the pre-RL level. At inference the model is autonomous: it predicts the budget when the user does not specify one, and the predicted number is presented to the user as an *anticipated wait time* so the user can decide to wait or abort; alternatively the user **pre-fills the `<budget>` field** to impose a hard reasoning-length constraint. Empirically the model allocates long budgets to hard problems and short budgets to easy ones (Fig. 3 tracks response length and allocated budget over training at α = 0.5).

### 1.3 The key question: does it require training? — **Yes, unambiguously. It is not prompt-only.**
- Two trained stages on the model itself: cold-start **SFT** (1 epoch, 3,630 samples) then **GRPO RL** (3 epochs, 30K samples). The model must *learn* both the format and the budget policy — the paper states explicitly that asking the model to master format + budget + length-following + accuracy simultaneously "proved excessively challenging" in RL alone, which is why the cold-start stage exists.
- Training data are computed by *preprocessing*: for each question the base model's response is collected, its correctness `C` and length are measured. Cold-start keeps only correct responses (to avoid reinforcing errors); RL keeps all but derives `b_max` (Eq. 5): `b_max = response length if C = 1, else ∞` — i.e. "if you already got it right in L tokens, then L is an upper bound on the budget you need; if you got it wrong, any budget is acceptable."
- No prompt-only/zero-shot variant of the method is evaluated in the accessed text.

### 1.4 Reward design (verbatim structure, §3.1–3.4)
Eq. (1) — total reward `R(C, F, ℓ, b, b_max)`:

```
R = r_f                                                       if F = 0            (format invalid)
  = P_B(b, b_max) + PreB(s_min^w, s_max^w, ℓ, b, α, b_best^w) if F = 1 and C = 0   (wrong answer)
  = P_B(b, b_max) + PreB(s_min^c, s_max^c, ℓ, b, α, b_best^c) if F = 1 and C = 1   (correct answer)
```
- Inputs: `C` = answer correctness, `F` = format correctness, `ℓ` = response length, `b` = the model's self-predicted budget, `b_max` = maximum acceptable budget.
- Eq. (2): `b_best^c = (1 − α)·b` (best length for a *correct* answer is the *minimally sufficient* length) and `b_best^w = (1 + α)·b` (for a *wrong* answer, longer reasoning is incentivised, so the peak moves up).
- Eq. (3) **Budget Penalty**: `P_B(b, b_max) = 0 if b ≤ b_max, else r_b`. "The model incurs a penalty `r_b` when its estimated token budget exceeds the maximum acceptable budget `b_max`."
- Eq. (4) **Precise Budget Control Reward (PreB)**, a cosine-shaped reward with a hard cliff:
  `PreB = s_min` if `|ℓ − b| / b > α`; otherwise `s_min + (s_max − s_min) × ½(1 + cos(π · |ℓ − b_best| / (2αb)))`.
  Interpretation given by the authors: outside the ±α·b band around the target budget the reward "plummets to its minimum value `s_min`"; the peak sits at `b_best` (below the budget for correct answers → "minimally sufficient length").
- **Accuracy guarantee (§3.4):** hyperparameters are configured so the minimum reward for a correct answer exceeds the maximum reward for a wrong one, formally `s_min^C + r_b ≥ s_max^W` — "To ensure the model's post-training accuracy does not degrade below its initial performance."
- Hyperparameters named in the paper: `r_f` (format penalty), `s_min^{w/c}`, `s_max^{w/c}`, `α` (tightness coefficient of the budget), `r_b` (excessive-budget penalty). Numeric values are in Appendix A.2, **not stated in accessed text**. `α = 0.5` appears in the Figure 3 caption ("across training steps with α = 0.5").
- **Reward hacking finding (§4.6, Dynamic Alpha Schedule):** "using a fixed and relatively loose α can lead to reward hacking: once the model learns to align the budget with the actual response length, it tends to inflate the predicted budget during later training stages, pushing the output length toward the lower bound of the acceptable range" — motivating α scheduling.

### 1.5 The self-estimation-of-budget step
- Target: a single integer inside `<budget>…</budget>` emitted **before** the solution; the paper frames the value as the "minimal token budget required for a correct response".
- Learned through cold-start SFT (budget pre-filled from the preprocessing measurements) and then RL (the model generates it itself and is rewarded/penalised as above).
- At inference the predicted budget is usable as a **pre-generation latency forecast**: "users can see how long generation will take and decide whether to continue or stop."
- User control path: "When users specify a token limit, we pre-fill the `<budget>` field and let the model generate the `<solution>` within this constraint." The paper contrasts this with L1 (limits supplied via prompt template) and E1 (enforced by hard truncation), stressing that SelfBudgeter "autonomously estimates its token constraints during inference."

### 1.6 Experimental results (main table as fetched, accuracy % / average response length in tokens)
Table 1 (caption: "Performance comparison on GSM8K, MATH500, and AIME2025. Accuracy (Acc) is reported in percentage, and length (Len) in tokens."); all results averaged over 3 random seeds.

| Model | GSM8K Acc | GSM8K Len | MATH500 Acc | MATH500 Len | AIME2025 Acc | AIME2025 Len |
|---|---|---|---|---|---|---|
| DeepSeek-R1-Distill-Qwen-1.5B (base) | 73.09 | 2865.08 | 74.93 | 5327.12 | 22.22 | 14444.03 |
| E1-Math-1.5B (0.5K,1K) | 60.20 | 1205.21 | 35.53 | 1499.54 | 4.44 | 3008.44 |
| E1-Math-1.5B (4K,1K) | 72.10 | 1299.62 | 72.47 | 2088.44 | 21.11 | 5578.13 |
| L1-Max(3600) | 79.56 | 571.72 | 76.73 | 1753.42 | 17.88 | 5213.89 |
| **SelfBudgeter-1.5B** | **84.10** | 1231.79 | **78.47** | 2326.85 | 21.11 | 4288.10 |
| DeepSeek-R1-Distill-Qwen-7B (base) | 87.09 | 1918.21 | 86.73 | 5387.19 | 28.89 | 22158.79 |
| Eurus-2-7B-PRIME | 90.98 | 302.72 | 79.73 | 582.58 | 15.56 | 1254.52 |
| Qwen-2.5-7B-Simple-RL | 75.94 | 519.07 | 61.13 | 823.89 | 6.67 | 1429.94 |
| **SelfBudgeter-7B** | 90.30 | 991.13 | **86.87** | 2666.58 | **30.00** | 12241.84 |

Author-stated deltas/compressions (§4.5 "Baseline Comparison"): GSM8K "improves accuracy by 11.01 percentage points while compressing response length to 43% of the original" (73.09→84.10 = +11.01 ✓; 1231.79/2865.08 = 43% ✓); MATH500 "3.54-point accuracy gain with response length reduced to 44%" (74.93→78.47 = +3.54 ✓; 2326.85/5327.12 = 43.7% ✓); AIME2025 "compresses response length to 30% of the original while maintaining comparable accuracy" (4288.10/14444.03 = 29.7% ✓); SelfBudgeter-7B "attains an average compression ratio of 48%".

**Consistency check on the 61% headline:** the three per-dataset length *reductions* are 57% (GSM8K), ~56% (MATH500) and ~70% (AIME2025); their mean is **61.0%**, which reconciles the abstract's "average response length compression of 61%" with §4.5's per-dataset percentages.

**Latency / speedup / cost:** no wall-clock latency, throughput, speedup or dollar-cost measurements appear in the accessed text; the efficiency argument is expressed purely in tokens and in "user waiting time" qualitatively. → **not stated in accessed text** for latency/$.

**GPQA / out-of-domain:** **not stated in accessed text.** No GPQA (or GPQA-Diamond) number appears anywhere in the portions I could fetch (abstract through §4.6). The paper's TOC does contain §5.3 "Generalization Ability", which is where such results would live, but that section was truncated. Do not attribute GPQA results to this paper without re-checking §5.3/appendix.

### 1.7 Baselines compared against
DeepSeek-R1-Distill-Qwen-1.5B (no length control), **L1-Max(3600)** (reproduced by the authors on R1-1.5B), **E1-Math-1.5B** in two data regimes (0.5K/1K and 4K/1K), **Eurus-2-7B-PRIME**, **Qwen-2.5-7B-Simple-RL**, and DeepSeek-R1-Distill-Qwen-7B. Related-work contrasts (not all numerically compared): prompt-based length control (CCoT), TALE, TOPS, L1, Elastic Reasoning, and router-based systems.

### 1.8 Limitations
- The paper's own limitations/conclusion text was **beyond the truncation point** (§5 Discussion, §6 Conclusion, appendices A–F not read) → authors' explicit limitations are **not stated in accessed text**.
- Limitations that *are* evidenced in the accessed text: (i) **fixed/loose α causes reward hacking** (budget inflation), requiring an α schedule; (ii) the reward needs **hand-tuned hyperparameters with an explicit correctness-dominance constraint** (`s_min^C + r_b ≥ s_max^W`); (iii) **the method is a training method**, so it must be re-run per model (the authors do demonstrate scaling 1.5B → 7B); (iv) evaluation is confined to **math reasoning** (GSM8K/MATH500/AIME2025) in the accessed text, so non-math generalization (incl. GPQA) is unverified here.
- A third-party summary on ArxivLens states "the paper does not discuss potential limitations" and "no information is provided on how SelfBudgeter performs on tasks beyond the MATH benchmark" — that reflects the **v2** of the paper and a machine-generated reading, and is contradicted by v6 (which does evaluate GSM8K/AIME2025/7B); treat it as unreliable.

---

## 2. Think When Needed: Model-Aware Reasoning Routing for LLM-based Ranking

**Compact block — Datasets | Models | Headline results**

- **Datasets:** **MS-MARCO** (information retrieval, query → passages), **MovieLens** (movies; the official repo runs `--dataset ml-1m`, i.e. MovieLens-1M), **Amazon-VG** (Amazon video-games recommendation, user history → items). Three public ranking datasets; **exact interaction/user/item counts and candidate-list sizes: not stated in accessed text**.
- **Models (exact sizes):** **Qwen3-4B, Qwen3-8B, Qwen3-14B** (the diagnostic study and the routing experiments). A secondary AI deep-read additionally lists **Gemma3-12B** and **GPT-OSS-20B** as extra backbones (a "Backbone Models" heading appears in indexed text of the paper's §5.1), but I could not confirm those two in the primary text I accessed → treat as **unconfirmed**.
- **Headline results:** **+6.3% NDCG@10 with −49.5% tokens on MovieLens with Qwen3-4B** (UMax policy, abstract; "Table 1 … reports results for the UMax policy of all models across three datasets"). Diagnostic context: Think costs **~8× the tokens of Non-Think**; on MovieLens Think beats Non-Think by only **2.1% NDCG** for **~7× tokens**; **Non-Think wins on 35%** of MS-MARCO instances (Qwen3-14B) and **3.6%** of instances are at zero accuracy under both modes; an oracle "Ideal" router would give **+32% NDCG at −55% tokens** on MovieLens.

### 2.1 Bibliographic record
Huizhong Guo¹, Tianjun Wei², Dongxia Wang¹ (corresponding), Yingpeng Du², Ziyan Wang², Jie Zhang², Zhu Sun³ — ¹Zhejiang University, ²Nanyang Technological University, ³Singapore University of Technology and Design. arXiv:2601.18146 [cs.IR], v1 26 Jan 2026, v2 16 Jul 2026. **Accepted by SIGIR 2026** (Proceedings of the 49th International ACM SIGIR Conference, 20–24 July 2026, Melbourne); ACM DOI 10.1145/3805712.3809709; licence CC BY-NC-ND 4.0; audio summary provided by arXiv. Code: [github.com/Grey-z/reasoning_router](https://github.com/Grey-z/reasoning_router) (v1 pointed to an anonymised mirror). Note: the pre-camera-ready v1 rendering (visible via [ar5iv](https://ar5iv.labs.arxiv.org/html/2601.18146)) still contains the ACM placeholder text "Make sure to enter the correct conference title from your rights confirmation email".

### 2.2 Core method (one paragraph)
The paper formulates **reasoning routing for ranking**: before generating anything, a lightweight router decides per instance between **Non-Think** (direct output, `<output>` prefix) and **Think** (`<thought>` prefix). The router consumes only **pre-generation signals** of two kinds. (i) **Ranking-aware features**: the LLM's final hidden states are pooled into segment embeddings for the context (query `Q` for IR, user history `H` for Rec) and for every candidate `i` (Eq. 2), and high-level statistics are derived along two axes — *context/candidate complexity* (context coherence, candidate dispersion, embedding-space spread) and *context–candidate alignment* (how decisively top candidates separate); the feature set is then compressed by a two-stage refinement (a sparsity-regularised lightweight predictor, then cross-setting consistency filtering across datasets and backbones). (ii) **Model-aware difficulty signals**: a short, domain-tailored **diagnostic yes/no checklist** is appended to the prompt as a suffix, one question per independent block, with a **block-diagonal causal mask** so each probe attends only to the shared prefix and its own tokens ("no effect on ranking generation"); the Yes/No probabilities are read at the `Answer:` anchor through the LM head. Questions are seeded with ChatGPT and refined by reflective elicitation, and are **direction-balanced in pairs** (e.g. "Is the query single-intent and unambiguous?" vs "Is the query ambiguous or multi-intent…?") to counter the LLM's yes-bias. The router head is a **gradient-boosted regressor** trained on a *continuous* label — the compute-aware advantage `A_p = (U_p^Think − U_p^Non) − λ(T_p^Think − T_p^Non)` (Eq. 3) — with a **monotonicity constraint** `∂f_φ/∂ΔT ≤ 0` on the extra-cost feature and a weighted squared loss (Eq. 4) for robustness to noisy instances; feature selection is inspired by ManiFeSt (intra-class relational analysis). At deployment, the operating policy is chosen on the **validation Pareto frontier** of token cost vs ranking utility, either as a calibrated threshold on the predicted advantage or via the indexed routing rule (Eq. 12) `a_p(η) = Think if A_p − η(T_p^Think − T_p^Non) ≥ 0, else Non-Think`. Crucially, everything happens inside a **single forward pass** of the backbone: no architecture change, no decoding change, no weight updates.

### 2.3 Experimental results (verified numbers)
| Quantity | Value | Source in paper |
|---|---|---|
| Token overhead of Think vs Non-Think | **~8×** | §1 Introduction |
| Think vs Non-Think on MovieLens | **+2.1% NDCG** for **~7× tokens** | §3.2 |
| Instances where Non-Think beats Think | **35%** (MS-MARCO, Qwen3-14B) | §3.2 |
| Instances with zero accuracy under both modes | **3.6%** | §3.2 |
| Oracle "Ideal" routing on MovieLens | **+32% NDCG, −55% tokens** | §3.2 |
| **Router (headline, UMax policy)** | **+6.3% NDCG@10 with −49.5% tokens on MovieLens with Qwen3-4B** | Abstract / §1 / §5.1 |
| Self-Select (LLM picks its own mode) | "ranking utility remains well below that of consistently applying Think" — i.e. it fails | §3.2 |
| Per-dataset × per-model Table 1 cells | **not stated in accessed text** (beyond truncation) | Table 1 |
| Wall-clock latency / $ cost | **not stated in accessed text** (cost is measured in tokens only) | §5 |

A partially indexed sentence from the results discussion (ar5iv v1, §5) reads: "Second, while larger backbones raise the overall utility ceiling, per-instance routing remains essential and generalizes across …" — indicating a backbone-scale generalization analysis (RQ3) exists in §5.1.3.

### 2.4 Baselines compared against
**Non-Think** (fixed `<output>` prefix — direct inference), **Think** (fixed `<thought>` prefix — always reason), **Self-Select** (the LLM itself chooses the mode per instance; shown to be unreliable), and **Ideal** (oracle per-instance mode selection, used as an upper bound on the accuracy–efficiency trade-off). The paper's critique targets general adaptive-reasoning methods that reduce reasoning *depth/length* (multi-format supervision, RL with length penalties, latent-reasoning methods) rather than routing *between modes*. Fixed-threshold routing is explicitly rejected in favour of Pareto-frontier policy selection.

### 2.5 Limitations
- The paper has a dedicated section **"6 Conclusion and Limitations"**, but its text lay beyond the truncation point → the authors' stated limitations are **not stated in accessed text**.
- Limitations that are directly evidenced in the accessed text: (i) it is the **first** formulation for ranking, so it is scoped to listwise ranking via an **upstream retriever/sampler providing candidates** ("our focus is on how an LLM scores and ranks these candidates, not on candidate generation"); (ii) the router must be **retrained per backbone** because difficulty perception varies across LLMs (Fig. 2(b) shows Qwen3-4B and Qwen3-14B disagree on the same instances); (iii) the router depends on **λ** (accuracy/efficiency trade-off) and a deployment-time policy choice, i.e. the user must pick an operating point; (iv) **35%** of instances prefer Non-Think and **3.6%** are unanswerable by either mode, so achievable gains are bounded by the oracle (which itself only reaches +32%/−55% on MovieLens); (v) the full feature set and checklist are relegated to the code due to space ("Due to space limitations, we provide the feature set in our open-source code"); (vi) ranking *difficulty lacks an explicit, objective measure* (unlike math/code with verifiable answers), which is the paper's own motivating obstacle.

---

## 3. Intention Chain-of-Thought Prompting with Dynamic Routing for Code Generation (RoutingGen)

**Compact block — Datasets | Models | Headline results**

- **Datasets (six benchmarks):** **HumanEval** (164 Python problems), **MBPP-sanitized** (427 verified tasks, 3 tests each), **HumanEval-ET** and **MBPP-ET** (the above extended with **~100 edge-case tests per problem**), **OpenEval** (178 challenging problems from AVATAR with manually written tests), **McEval** (multilingual; **Python subset of 50 problems**, difficulty labels from the original release).
- **Models (exact sizes):** router/classifier = **Qwen3-8B**; generators = **Qwen2.5-Coder-3B-Instruct** (3B), **DeepSeek-Coder-6.7B-Instruct** (6.7B), **DeepSeek-V3** (MoE, **671B total parameters**).
- **Headline results:** SOTA "in most settings" across the six benchmarks, with **−46.37% total token usage on average** (abstract); ICoT alone beats the six prompting baselines on the challenging benchmarks (e.g. McEval **38.90% vs 26.80% zero-shot** on Qwen2.5-Coder-3B-Instruct ≈ **+45.15% relative**; HumanEval-ET **69.73%**; DeepSeek-Coder McEval **42.90%**). RoutingGen itself: Qwen2.5-Coder-3B **76.65 / 69.02 / 68.84 / 49.33 / 35.76 / 35.30 (%)** on HumanEval / HumanEval-ET / MBPP-sanitized / MBPP-ET / OpenEval / McEval.

### 3.1 Bibliographic record
Shen Li, Li Huang, Shaoxiong Zhan, Weifeng Sun, Tao Yin, Zhongxin Liu, Meng Yan (Chongqing University; Tsinghua University; Zhejiang University). arXiv:2512.14048 [cs.AI], submitted 16 Dec 2025, **v1 only**. Comments: **Accepted at AAAI-2026**; published in the AAAI proceedings (OJS article [37030](https://ojs.aaai.org/index.php/AAAI/article/download/37030/40992); DOI 10.1609/aaai.v40i1.37030). Code: [github.com/Guai001/RoutingGen](https://github.com/Guai001/RoutingGen).

### 3.2 Core method (one paragraph — **prompt-only, no training**)
RoutingGen is *difficulty-aware dynamic routing between prompting strategies*, with no fine-tuning anywhere in the pipeline (the classifier is used as-is with a designed prompt; the only supervision is the classifier's own rationale). A **Qwen3-8B classifier** `M_cls` receives the problem `q` and a classification prompt `T_cls` and outputs both a difficulty label `d* ∈ {Simple, Complex}` and a textual rationale `r*` (Eq. 1). **Simple → `G_Direct`**: direct few-shot generation (`T_Direct`), sampling `n` candidate solutions (Eq. 3–4), which "mitigates unnecessary reasoning and prevents overthinking". **Complex → `G_ICoT`**, a two-stage structured-reasoning path: **Stage 1 (ICoT Generation)** samples `n` candidate *Intention CoT* instances from `P(q | T_ICoT^(1))`; each ICoT is a pair `(Specification, Idea)` generated jointly in a single decoding pass — the **Specification** pins down input/output constraints and boundary conditions, and the **Idea** captures the core algorithmic logic and estimates **time complexity** (Eq. 5). **Stage 2 (Code Generation)** takes each ICoT and **greedily decodes** one code solution conditioned on `(q, ICoT_i, T_ICoT^(2))` (Eq. 6), producing the candidate set `G_ICoT(q)` (Eq. 7). The design is motivated by the cognitive-economy / dual-process (System 1 vs System 2) framing: engage structured deliberation only when necessary. Optional appendices extend the study with *self-routing without an external classifier* (Appendix C), HumanEval-X C++ evaluation (Appendix D), LiveCodeBench (Appendix E), classifier variants other than Qwen3-8B, including Qwen3-8B and GPT-4o routing (Appendix F), and pass@1 split by difficulty (Appendix G).

**Training requirement:** none — this is a prompting/routing framework. (The paper does not describe any SFT/RL for either the classifier or the generators in the accessed text; the third-party note claiming the Qwen3-8B classifier is "used without fine-tuning (prompt-based)" is consistent, but the primary text I read simply presents it as a prompted classifier.)

### 3.3 Experimental results (main results table, as fetched)
Percentages are the reported scores; the parenthesised deltas are **relative to the zero-shot row of the same model/benchmark** (verified by arithmetic, e.g. DeepSeek-Coder HumanEval 45.95 → 72.68 = +58.17%). The table's caption was beyond the truncation point; the benchmark column order is HumanEval, HumanEval-ET, MBPP-sanitized, MBPP-ET, OpenEval, McEval.

**Qwen2.5-Coder-3B-Instruct**

| Method | HumanEval | HumanEval-ET | MBPP-sanitized | MBPP-ET | OpenEval | McEval |
|---|---|---|---|---|---|---|
| zero-shot | 75.49% | 67.29% | 61.42% | 44.12% | 35.06% | 26.80% |
| few-shot | 72.80% (−3.56%) | 65.91% (−2.05%) | 68.74% (+11.92%) | 48.20% (+9.25%) | 34.75% (−0.88%) | 31.10% (+16.04%) |
| Self-CoT | 71.55% (−5.22%) | 64.18% (−4.62%) | 66.01% (+7.47%) | 46.51% (+5.42%) | 34.13% (−2.65%) | 23.50% (−12.31%) |
| ZS-CoT | 75.70% (+0.28%) | 67.99% (+1.04%) | 66.73% (+8.65%) | 47.24% (+7.07%) | 35.42% (+1.03%) | 26.20% (−2.24%) |
| SP (Self-Planning) | 72.84% (−3.51%) | 64.02% (−4.86%) | 53.69% (−12.59%) | 36.93% (−16.30%) | 35.65% (+1.68%) | 25.30% (−5.60%) |
| SCoT | 65.27% (−13.54%) | 58.60% (−12.91%) | 61.62% (+0.33%) | 41.87% (−5.10%) | 33.57% (−4.25%) | 35.10% (+30.97%) |
| **RoutingGen** | **76.65% (+1.54%)** | **69.02% (+2.57%)** | **68.84% (+13.71%)** | **49.33% (+11.81%)** | **35.76% (+2.00%)** | **35.30% (+31.72%)** |
| ICoT (always-on) | 77.10% (+2.13%) | 69.73% (+3.63%) | 69.11% (+12.52%) | 48.58% (+10.11%) | 35.70% (+1.83%) | 38.90% (+45.15%) |

**DeepSeek-Coder-6.7B-Instruct**

| Method | HumanEval | HumanEval-ET | MBPP-sanitized | MBPP-ET | OpenEval | McEval |
|---|---|---|---|---|---|---|
| zero-shot | 45.95% | 39.60% | 46.08% | 31.10% | 16.74% | 23.80% |
| few-shot | 72.68% (+58.17%) | 64.27% (+62.30%) | 73.40% (+59.29%) | 51.64% (+66.05%) | 37.89% (+126.34%) | 39.30% (+65.13%) |
| Self-CoT | 68.29% (+48.62%) | 60.27% (+52.20%) | 36.70% (−20.36%) | 23.95% (−22.99%) | 35.34% (+111.11%) | 38.70% (+62.61%) |
| ZS-CoT | 63.66% (+38.54%) | 55.58% (+40.35%) | 38.01% (−17.51%) | 24.75% (−20.42%) | 34.35% (+105.20%) | 34.80% (+46.22%) |
| SP | 58.90% (+28.18%) | 52.47% (+32.50%) | 49.19% (+6.75%) | 33.72% (+8.42%) | 25.17% (+50.36%) | 30.50% (+28.15%) |
| SCoT | 70.79% (+54.06%) | 62.87% (+58.76%) | 67.70% (+46.92%) | 46.58% (+49.77%) | 36.91% (+120.49%) | 40.90% (+71.85%) |
| **RoutingGen** | **73.51% (+59.97%)** | **64.76% (+63.53%)** | **72.30% (+56.90%)** | **51.73% (+66.33%)** | **38.74% (+131.42%)** | **41.00% (+72.27%)** |
| ICoT (always-on) | 73.14% (+59.17%) | 65.03% (+64.22%) | 71.24% (+54.60%) | 50.85% (+63.50%) | 38.23% (+128.38%) | 42.90% (+80.25%) |

**DeepSeek-V3-671B**: only the first row was captured before truncation → **zero-shot 85.61% HumanEval, 77.93% HumanEval-ET, 88.99% MBPP-sanitized, 63.04% MBPP-ET** (remaining columns, and all few-shot/CoT/RoutingGen/ICoT rows for this model: **not stated in accessed text**).

**Efficiency:** "reducing total token usage by **46.37%** on average across settings" (abstract and §1). Per-benchmark/per-model token counts and the efficiency table are **not stated in accessed text**. No wall-clock latency, throughput or $ cost numbers were accessed.
**Sampling settings (from indexed text of the published AAAI version):** for few-shot prompting "we set the sampling temperature to **0.8**, top-p to **0.95**, and the maximum output length to **300 tokens**"; the number of sampled candidates `n` per method is **not stated in accessed text**.
**Metric:** reported as percentages labeled by the paper's "Effectiveness" metric; the repository includes a `diff_pass` module "to compute pass@k scores based on task difficulty", and the paper's efficiency metric module is `token_consume`. The explicit pass@k definition sentence was **not in the accessed text** — treat the numbers as the paper's Effectiveness scores (pass@k family) rather than assuming k.

### 3.4 Baselines compared against
Six prompting baselines: **zero-shot**, **few-shot**, **Self-CoT** (natural-language reasoning before the final output), **ZS-CoT** (zero-shot CoT with a trigger prefix), **SP / Self-Planning** (two-stage: numbered subtask plan then guided code generation), **SCoT** (sequential/branching/looping structures to align prompts with program logic). Related-work contrasts also include Program-of-Thought, CodeCoT, Self-Consistency, ToT, Reflexion, Auto-CoT and routing-for-demonstration-selection work.

### 3.5 Limitations
- There is **no dedicated "Limitations" section** in the fetched table of contents (Abstract, Introduction, Related Work, Methodology, Experiment Setup, Experimental Results, Conclusion, Acknowledgments, appendices A–K). The conclusion text itself was beyond the truncation point → the authors' explicit limitations are **not stated in accessed text**.
- Limitations evidenced in the accessed text: (i) the framework **depends on a two-way difficulty decision** made by a prompted classifier, and the paper must argue robustness to classifier variants (Appendices C, F) *because* misrouting is the obvious failure mode; (ii) the complex path roughly **doubles the number of LLM calls** (n ICoT generations + n code generations), so the 46.37% average token saving is a *net* figure whose sign depends on the Simple/Complex mix; (iii) gains are **not uniform**: on Qwen2.5-Coder-3B-Instruct, always-on ICoT beats RoutingGen on HumanEval (77.10 vs 76.65), HumanEval-ET (69.73 vs 69.02) and McEval (38.90 vs 35.30), so routing costs a little accuracy on the hardest subsets while saving tokens — the "state-of-the-art in most settings" claim is accurate as worded; (iv) the McEval evidence rests on only **50 Python problems**, and the paper's McEval baseline numbers swing wildly (SCoT 35.10% vs zero-shot 26.80%) — small-sample caution applies; (v) evaluation is confined to **functional-level Python (plus a C++ appendix)**; no repository-level or agentic coding tasks in the accessed text.
- A third-party AI note ([Paper-Notes-en](https://raw.githubusercontent.com/zhaoyang97/Paper-Notes-en/refs/heads/main/docs/AAAI2026/llm_reasoning/intention_chain-of-thought_prompting_with_dynamic_routing_for_code_generation.md)) lists plausible limitations (classifier misclassification, binary difficulty too coarse, ICoT quality bounded by algorithmic knowledge) — **these are the note author's inferences, not verified author statements, and the note's tabulated numbers are partly inconsistent with the primary table** (it labels 74.97%/56.59% as baselines and mixes RoutingGen and ICoT rows). Do not cite that note.

---

## Cross-cutting observations for the CSE5539 write-up

1. **Two distinct cost models.** SelfBudgeter reduces *per-query output tokens* by teaching the same model to be brief (57–70% length cuts on math). Think When Needed and RoutingGen reduce *expected tokens* by choosing a cheaper execution path per instance (mode routing; prompt-strategy routing). Only the second family is architecture-agnostic.
2. **Training vs. plug-in is the sharpest differentiator.** SelfBudgeter = SFT + GRPO on the generator. Think When Needed = no weight updates, but a **trained router head** (gradient boosting + isotonic calibration, per-backbone). RoutingGen = **no training at all** (prompt-only classifier + prompts). For a course project measuring latency/energy, the plug-in two have no training cost but add a pre-generation forward pass (RoutingGen adds a classifier call; Think When Needed claims everything is inside one forward pass).
3. **All three quantify savings in tokens, none in wall-clock latency or energy in the text I could access.** That is precisely the gap flagged in `reference_papers/List.md` (lines 129–131) and is a legitimate contribution angle.
4. **Number reconciliation is feasible for SelfBudgeter only**: the 61% headline equals the mean of the per-dataset compressions (57%, 56%, 70%) computed from Table 1 — a good audit exercise. For Think When Needed the −49.5%/−49.5%-token and RoutingGen's −46.37% figures are abstract-level aggregates whose per-cell breakdowns I could not reach.
5. **Cite versions.** SelfBudgeter's compression claim changed from "up to 74.47% (MATH)" in v2 to "61% average" in v6; RoutingGen has a single version; Think When Needed's v1 vs v2 differ by camera-ready polish (v2 = SIGIR 2026).

## Sources used (all fetched 2026-09-28)

**Primary**
- [arxiv.org/abs/2505.11274](https://arxiv.org/abs/2505.11274) · [arxiv.org/html/2505.11274v6](https://arxiv.org/html/2505.11274v6) (SelfBudgeter, v6)
- [arxiv.org/abs/2601.18146](https://arxiv.org/abs/2601.18146) · [arxiv.org/html/2601.18146v2](https://arxiv.org/html/2601.18146v2) · [ar5iv.labs.arxiv.org/html/2601.18146](https://ar5iv.labs.arxiv.org/html/2601.18146) (Think When Needed)
- [arxiv.org/abs/2512.14048](https://arxiv.org/abs/2512.14048) · [arxiv.org/html/2512.14048v1](https://arxiv.org/html/2512.14048v1) (RoutingGen)
- Official code: [Grey-z/reasoning_router](https://github.com/Grey-z/reasoning_router) (+ [raw README](https://raw.githubusercontent.com/Grey-z/reasoning_router/main/README.md), [repo tree via GitHub API](https://api.github.com/repos/Grey-z/reasoning_router/git/trees/main?recursive=1)) · [Guai001/RoutingGen](https://github.com/Guai001/RoutingGen) (+ [raw README](https://raw.githubusercontent.com/Guai001/RoutingGen/main/README.md))
- Published AAAI-2026 version of RoutingGen: [ojs.aaai.org …/article/download/37030/40992](https://ojs.aaai.org/index.php/AAAI/article/download/37030/40992) (indexed text only; the PDF itself is not fetchable by this harness)

**Secondary (flagged, not used for any headline number)**
- [ArxivLens – SelfBudgeter](https://arxivlens.com/paperview/details/selfbudgeter-adaptive-token-allocation-for-efficient-llm-reasoning-1995-f660072b) (v2 abstract + AI summary)
- [swiftscholar deep-read – Think When Needed](https://www.swiftscholar.net/zh/paper/69a28fcee930e51d3bdf3864) (AI-generated, Chinese; source of the unconfirmed Gemma3-12B / GPT-OSS-20B backbones)
- [HyperAI – RoutingGen](https://hyper.ai/cn/papers/aaai__2026__37030) (Chinese AI summary; consistent with the primary datasets/models)
- [Paper-Notes-en – RoutingGen](https://raw.githubusercontent.com/zhaoyang97/Paper-Notes-en/refs/heads/main/docs/AAAI2026/llm_reasoning/intention_chain-of-thought_prompting_with_dynamic_routing_for_code_generation.md) (**numbers inconsistent with the primary table — do not cite**)
- [emergentmind.com/papers/2512.14048](https://www.emergentmind.com/papers/2512.14048) (abstract only)

**Attempted and blocked:** `arxiv.org/pdf/*` (PDF unsupported), [r.jina.ai](https://r.jina.ai/https://arxiv.org/html/2505.11274v6) (401), [ACM fullHtml](https://dlnext.acm.org/doi/fullHtml/10.1145/3805712.3809709) (403), [themoonlight.io review](https://www.themoonlight.io/en/review/2512.14048) (429), [scriptagc PDF→text](https://scriptagc.wasmer.app/https_arxiv_org/pdf/2601_18146) (410), Semantic Scholar Graph API (429).

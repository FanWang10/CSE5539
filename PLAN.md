# Implementation Plan

*CSE 5539 — Budget-Constrained Reasoning. Written after reading the latest proposal
(`proposal_tex/acl_latex.tex`) and the survey material, and grounded in hardware measurements
already taken on this machine.*

> ## ⚠️ Status: this plan's central component was falsified
>
> **Read this before treating anything below as the current design.** §1 specifies a
> **Difficulty Estimator** that assigns a per-question budget `B_i` from an initial rollout's
> thinking length and confidence. The project then **implemented it, measured it, and found the
> premise does not hold on the benchmarks in this plan**:
>
> | what the plan assumes | what we measured |
> | --- | --- |
> | difficulty is inferable from thinking length / confidence | permutation tests give **p = 0.16–0.92 for every feature on every run**; the ceiling of a *perfect, free, clairvoyant* per-question router is only **+2.5 to +6.7 points** on MATH500 (`docs/findings/headroom_correction.md`) |
> | the estimator is worth building | the standard difficulty probe costs **2,048 samples per question** (Snell et al.), more than the headroom it could reach (`scripts/probe_payoff.py`) |
> | the adaptive arm beats a fixed budget | it **ties the cheapest fixed budget at 4.8× the cost** |
>
> **The deliverable therefore changed shape**, from "we propose an allocation method" to
> "we show when allocation cannot pay, and give a procedure that decides it in advance". That is
> `scripts/decide.py` plus the relocation correction in `docs/findings/answer_relocation.md`. See
> `PROGRESS.md` §16 for the current position and `TASKS.md` for the live queue.
>
> **One thing this plan commits us to that still matters:** *"no training or fine-tuning"* (row 1).
> The project has kept that constraint, which is why the SelfBudgeter comparison is an untrained
> prompt-only test — see `docs/methods/training_ladder.md` for why each further rung was declined.
>
> Everything below is retained as the record of what was planned, because the gap between it and
> what was measured **is the project's result**.

---

## 1. What the proposal commits us to

Reading the current proposal, the contract is:

| Component | Specified in proposal |
| --- | --- |
| **Models** | `DeepSeek-R1-Distill-Qwen` 7B (primary) + 1.5B; `Qwen3` 4B + 8B (second family). GGUF releases, served locally, **no training or fine-tuning** |
| **Datasets** | MATH500 (primary, has levels 1–5), GSM8K-Platinum, AMC23, AIME 2024/2025, StrategyQA |
| **Budget control** | Forced commitment via `--reasoning-budget`; the model frequently cannot terminate alone |
| **New component 1** | **Difficulty Estimator** — training-free, assigns `B_i ∈ [B_min, B_max]` from the initial greedy rollout's *thinking length* and *confidence* |
| **New component 2** | **Step-Level Early Stopping** — monitor consensus across traces, truncate when stabilized; uncertainty gate extends `B_i` when consensus stays low |
| **Baselines** | Greedy CoT; Fixed Thinking Budget `B ∈ {512,1024,2048,3072,4096}`; Fixed-step SC@N |
| **Metrics** | Accuracy (exact match); compute efficiency (mean tokens/query, prompt + generated); overthinking rate = token-reduction-to-accuracy-loss ratio vs. unbudgeted |
| **Published comparison** | R1-Distill-Qwen-7B: MATH500 86.73, ~22,159 gen tokens on AIME 2025; SelfBudgeter reaches 86.87 at ~45% shorter output |

Two of the proposal's own TODO comments ask questions that are now **answered by measurement**,
so they can be closed:

- *"Whether the local llama.cpp server returns log-probabilities has not been verified."*
  → **Verified. It does.** `logprobs` + `top_logprobs` on `/v1/chat/completions` returns real
  per-token top-k, **including for the reasoning tokens** (399 logprob entries measured on a
  pure-thinking trace). Thinking confidence is therefore observable. See §3.
- *"The upper end of the fixed-budget grid is 4096, but your context is 16k."*
  → Correct concern. See §5.

---

## 2. Architecture summary

```
                    ┌─────────────────────────────────────────┐
   question q  ────▶ │ Stage A: Probe rollout                  │
                    │   budget B_probe, greedy/temp 0.6       │
                    │   → thinking length L_i                 │
                    │   → mean token logprob  C_i             │
                    └───────────────┬─────────────────────────┘
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │ Stage B: Difficulty Estimator (new)     │
                    │   S_i = f(L_i, C_i)                     │
                    │   B_i = B_min + (B_max-B_min)·g(S_i)    │
                    │   training-free, no extra ranking pass  │
                    └───────────────┬─────────────────────────┘
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │ Stage C: n samples at budget B_i        │
                    │   forced commitment (--reasoning-budget)│
                    └───────────────┬─────────────────────────┘
                                    ▼
                    ┌─────────────────────────────────────────┐
                    │ Stage D: Step-level early stopping (new)│
                    │   consensus over prefixes / answers     │
                    │   if stable  → stop, accept             │
                    │   if unstable→ uncertainty gate:        │
                    │                raise B_i, extend        │
                    └───────────────┬─────────────────────────┘
                                    ▼
                          answer + token cost
```

### Why this is not just "adaptive self-consistency"

DSC / Adaptive-Consistency adapt the **number of samples**. s1 / L1 / SelfBudgeter adapt the
**length of one trace**. We do both, and the distinguishing claim is **what the second signal
is**: step-level consensus *within* the thinking trace is used to decide whether to stop, rather
than agreement over final answers alone. The proposal already positions this correctly
(`acl_latex.tex:129-131`).

### The one genuinely new empirical finding to exploit

Our pilot sweep produced a failure mode that the surveyed work does not appear to cover: when
forced commitment is applied *too early*, the model does not produce a short answer — it
**abandons reasoning and pads the answer channel**, so total cost *rises*. Measured instances
(see `PROGRESS.md` §7): a Level-1 question spent 1,574 thinking chars and **41,567 answer
chars**, burning the full 14,336-token budget and still failing.

This makes "pick the smallest budget that works" a naive and *incorrect* objective, and it is a
direct, measured criticism of the fixed-budget baseline. **It should be a headline result, not a
footnote.**

---

## 3. Verified technical facts (measured, not assumed)

| Fact | Evidence |
| --- | --- |
| llama.cpp `--reasoning-budget N` forces commitment | Correct answer produced at B=256 on an L1 problem that previously never terminated |
| The budget is **server-level only** | `reasoning_effort`, `reasoning_budget`, `thinking_budget`, `chat_template_kwargs.enable_thinking` are **all silently ignored** on `/v1/chat/completions` |
| `logprobs` + `top_logprobs` work | Real top-k returned per token |
| **logprobs include reasoning tokens** | 399 entries attributed to `reasoning_content`, 0 to `content` on a pure-thinking trace |
| **Quantized KV cache is UNSAFE for this model family** | `q4_0` KV makes R1-Distill-7B emit token salad (`'222222222222<think> Okay, so so...'`) and never terminate; `q8_0` fails to load on this build. Only `f16` is safe. Isolated by a settings matrix at temperature 0 |
| `--parallel 1` matters | 4 slots → 22 tok/s; 1 slot → 60+ tok/s |
| No AMD GPU power counter exists here | `root\WMI AMD_PM_CurrentPower` unavailable → **no Joules/Query** |

> The `/props` endpoint returns HTTP 501 on this build. Do not build on it.

**The KV-cache finding changed the fit table.** Because only `f16` is safe, context had to
shrink to stay inside the 10 GB cap. Corrected, measured configs:

| model | ctx | KV | VRAM | decode |
| --- | --- | --- | --- | --- |
| `r1-distill-7b` (primary) | 16384 | f16 | 9,947 MB | 67.4 tok/s |
| `r1-distill-1.5b` | 32768 | f16 | 6,189 MB | 213.0 tok/s |
| `qwen3-4b` | 16384 | f16 | 9,046 MB | 101.7 tok/s |
| `qwen3-8b` | 8192 | f16 | 10,150 MB | 63.2 tok/s |

The 7B with f16 measured 8k=9,463 / 12k=9,707 / 16k=9,947 / 20k=10,183 / 32k=10,903 MB.
Fixing the KV type also roughly doubled the 1.5B's speed, so earlier throughput figures
were pessimistic by about 2×.

### The difficulty signal is NOT established — and an earlier claim of mine was wrong

This section previously stated that the probe features were "inverted" (AUC 0.238), that the
allocator was "spending its budget backwards", and that `--invert-length` was "the calibrated
direction". **That conclusion was over-read from noise and is withdrawn.**

`scripts/test_signal_significance.py` runs a permutation test (20,000 shuffles) on the AUC:

| run | pairs | solved / unsolved | feature | AUC | permutation p |
| --- | --- | --- | --- | --- | --- |
| pooled | 33 | 30 / 3 | thinking length | 0.356 | **0.45** |
| pooled | 33 | 30 / 3 | negated log-prob | 0.567 | **0.75** |
| 1.5B | 20 | 18 / 2 | thinking length | 0.306 | **0.44** |
| 1.5B | 20 | 18 / 2 | negated log-prob | 0.417 | **0.76** |
| 7B | 13 | 12 / 1 | thinking length | 0.417 | **0.92** |
| 7B | 13 | 12 / 1 | negated log-prob | 1.000 | **0.16** |

**Nothing is significant.** The problem is structural: the model solves ~90% of these questions,
so there are only 1–3 unsolved items to explain. An AUC computed from three positives is
essentially arbitrary, and a grid search over feature direction and weight will happily fit it.

Why this matters more than a footnote: the "calibrated" direction allocated the **largest** budget
to short, *confident* probes — the questions the model already handles. Applied at scale that
would have wasted compute on the easiest questions while looking principled and data-driven.

Guards now in place:
- `calibrate.py` runs the same permutation test and **refuses to endorse a direction** that is not
  established, printing that the fit is noise.
- `run_adaptive_online.py` defaults to `invert_length=False` and warns loudly if the flag is used.
- `suite_phase2.ps1` **no longer passes `--invert-length`** to any arm. The arms called "1" and
  "2" in that script are the plain-direction adaptive runs.

**Design consequence.** Difficulty-adaptive allocation cannot be calibrated against correctness on
a benchmark the model already scores 80–90% on. Either:
1. use a harder item set where failures are plentiful (AIME, AMC23, MATH L4–L5 only), or
2. use a signal that varies continuously rather than one gated on a rare binary outcome —
   step-entropy trajectory, self-consistency disagreement counts, or probe-length *variance*
   across repeats, or
3. drop the macro layer and report a fixed budget, which the §1 results show is genuinely
   competitive (80% at 1,510 tokens).

Option 1 is the cleanest test and the data is already ingested.

### What is still missing (proposal promises not yet implemented)

| Proposal claim | Status |
| --- | --- |
| Difficulty estimator, training-free | implemented; **sign calibrated but sample is small** |
| Per-question budget `B_i ∈ [B_min, B_max]` | implemented, 5-level discrete grid |
| **Step-level early stopping** | **only partially** — implemented as *answer*-consensus stopping. The proposal describes monitoring *intermediate step* consensus and truncating mid-trace, which needs a prefix-continuation pass and is not built |
| Uncertainty gate that raises `B_i` | **not implemented** |
| Overthinking rate metric | computed (token reduction vs accuracy loss) |
| Pareto curves | implemented (`scripts/plot_pareto.py`, SVG, no dependencies) |
| Second model family (Qwen3) | measured and ready; **experiments not yet run** |
| Hard tail (AMC23/AIME), GSM8K-Platinum, StrategyQA | data ingested; **experiments not yet run** |

---

## 4. Implementation stages

### Stage 0 — Data (do first, it is cheap)
Extend `scripts/prepare_data.py` to fetch the datasets the proposal names but we do not have:
GSM8K-Platinum, AMC23, AIME 2024, AIME 2025, StrategyQA. Keep the existing pinned-revision +
SHA-256 manifest discipline. These are parquet on the Hub, so `pyarrow` (already installed) is
the reader; add it as an optional dependency and keep the JSONL output the runner consumes.

### Stage 1 — Serving layer (`scripts/serve_model.ps1` → `scripts/serving.py`)
A single place that:
- picks the right `--n-gpu-layers` / context / KV type **per model** from a measured table;
- launches one server per **budget** (because the budget is server-level), waits on `/health`;
- tears down cleanly.

Needed because the current `serve_primary.ps1` is hard-coded to one model.

### Stage 2 — Generation client (`scripts/reason_client.py`)
- streams a request, splitting `reasoning_content` from `content`;
- records **per-token logprobs of the thinking trace** → mean logprob, entropy, and a
  confidence trace for the early-stopping signal;
- handles the answer-channel blowup with a separate `answer_cap` so one bad question cannot
  consume the whole context;
- writes one JSONL row per generation, flushed immediately (crash-safe, and the existing
  `benchmark.py` already established this pattern).

### Stage 3 — Baselines (`scripts/run_baselines.py`)
- **Greedy CoT**: 1 sample, unbudgeted, `answer_cap` applied.
- **Fixed Thinking Budget**: `B ∈ {512, 1024, 2048, 3072, 4096, 8192}` — see §5 on the grid.
- **SC@N**: `N` samples at a fixed `B`, majority vote over extracted answers.

### Stage 4 — Adaptive method (`scripts/run_adaptive.py`)
- Stage A probe → `(L_i, C_i)`;
- estimator → `B_i` (form and calibration in §6);
- n samples at `B_i`, then **prefix-consensus early stopping**: at checkpoints
  `{0.25, 0.5, 0.75, 1.0}·B_i`, draw a continuation with the thinking prefix prefilled and ask
  for the answer; if the top answer's vote share exceeds `tau`, stop and return it;
- uncertainty gate: if the share stays below `tau_low`, raise `B_i` by a step and retry once.

### Stage 5 — Evaluation (`scripts/analyze.py`)
Accuracy; mean tokens (**prompt + generated**, per the proposal); overthinking rate vs. the
unbudgeted run; Pareto curve of accuracy vs. mean tokens; per-MATH-level breakdown; and the
qualitative worst-case table.

---

## 5. Fixed-budget grid — fixing a weakness in the proposal

The proposal's own TODO flags this: the grid tops out at 4096, but our context is 16k and we
have measured runs consuming ~14k on a single hard question. If the cap truncates the fixed
baseline at roughly a third of the model's natural length, "the best fixed B" is a strawman and
our gains are overstated — a reviewer will catch this immediately.

**Action:** extend the grid to `{512, 1024, 2048, 3072, 4096, 8192}` **and** include an
unbudgeted reference. Report which `B` is actually best per dataset rather than assuming.

Because the budget is a server-level flag, a 6-point grid means 6 server launches per model. That
is ~11 s of load time each — acceptable. Alternatively, launch once per budget and vary only the
model in-process, which is the cheaper ordering: **budget-major, model-minor**.

---

## 6. Hyperparameters and how they get set

All of these are calibrated on the existing 500-sample calibration split, **not** on test data.

| Symbol | Meaning | Initial value | How calibrated |
| --- | --- | --- | --- |
| `B_min` | smallest thinking budget | 512 | Lowest B that avoids the answer-channel blowup |
| `B_max` | largest thinking budget | 8192 | Fits 16k context with room for the answer |
| `n` | samples per question | 4 | Cost/accuracy knee on the calibration set |
| `tau` | consensus to accept early | 0.75 | Vote-share vs. accuracy curve |
| `tau_low` | gate to extend | 0.40 | Below this, extend rather than commit |
| `S_i` | difficulty score | see below | Fitted on calibration |

Difficulty score (training-free, both inputs measured from the probe rollout):

```
L̂_i = L_i / B_probe                      # normalized thinking length
Ĉ_i = (mean_logprob_i - lo) / (hi - lo)  # normalized confidence, lo/hi from calibration
S_i = α·L̂_i + (1-α)·(1 - Ĉ_i)           # long AND low-confidence ⇒ hard
B_i = B_min + round((B_max - B_min) · clip(S_i, 0, 1) / step) · step
```

`α = 0.5` as a starting point; the calibration set decides whether length or confidence carries
more signal. **The estimator must never see test-set labels.**

---

## 7. Risks and mitigations

| Risk | Severity | Mitigation |
| --- | --- | --- |
| **RAM exhaustion.** 27B at Q4 left 0.8 GB free; QwQ-32B forced an abort | **High** | Stay on ≤8B models — which is exactly what the proposal specifies. Never run two servers at once. Always check free RAM before generating |
| 16k context too small for R1-Distill on AIME (measured ~22k tokens in the literature) | **High** | This is precisely why early stopping is needed. Report token-limit finishes as a distinct outcome rather than silently scoring them wrong |
| Answer-channel blowup inflates every measurement | High | Separate `answer_cap`; report `finish=length` cases explicitly |
| Per-question `B_i` means one server launch per distinct budget | Medium | Round `B_i` to a small discrete set (e.g. 5 levels) so servers are reused |
| Consensus check costs extra generations | Medium | Checkpoints, not continuous monitoring; charge the probe and checks into the reported token count so the comparison is honest |
| Grading undercounts symbolically equivalent answers | Medium | Current grader is exact-match + rational equivalence only. Adding symbolic equivalence would change results on exactly the hard problems we care about — treat as a known limitation, or improve deliberately and re-report |
| No energy measurement possible | Low | Report tokens + wall-clock latency; state the limitation. Do not claim Joules |
| Another agent works in this repo concurrently | Medium | Do not move or rewrite files owned by others; add new files and document them |

---

## 8. Execution order

1. **Models** — download R1-Distill 7B/1.5B and Qwen3 4B; index the Qwen3-8B already on disk.
2. **Data** — extend the downloader for the five new datasets.
3. **Fit** — measure VRAM/RAM/tok-s for each of the four models; pick context per model.
4. **Pilot** — one model, ~24 questions, all baselines, to shake out the pipeline end-to-end.
5. **Calibrate** — thresholds and the grid on the calibration split.
6. **Main run** — baselines + adaptive on MATH500 (stratified) and GSM8K-Platinum.
7. **Hard tail** — AMC23 + AIME.
8. **Second family** — Qwen3 4B (and 8B if it fits).
9. **Analysis** — Pareto curves, per-level breakdown, worst-case examples.

Success is not all-or-nothing: steps 1–5 alone already yield a working system, a measured fit
table, and a preliminary Pareto point, which is enough for the check-in. Steps 6–9 produce the
results section. Step 9's qualitative analysis can carry the paper even if the adaptive method
only matches the fixed baseline, because the *answer-channel blowup* finding stands on its own.

---

## 9. Immediate next actions

- [ ] Finish model downloads; verify each loads and measure its fit.
- [ ] Add the five datasets with pinned hashes.
- [ ] Write the serving layer and the generation client.
- [ ] Run the Stage-4 pilot to validate the pipeline.
- [ ] Calibrate, then launch the main run.

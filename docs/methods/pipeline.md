# Experiment Pipeline — Operator's Guide

How to run the budget-constrained reasoning experiments on this machine. Written for a
teammate picking this up cold: every command below has been executed at least once.

---

## 0. Constraints that shape everything

| Constraint | Value | Consequence |
| --- | --- | --- |
| GPU | Radeon RX 6700 XT, 12 GB, **working cap 10 GB** | Model context sizes are chosen to fit |
| RAM | 30.6 GB — and the desktop already uses a lot | **Never run two servers at once** |
| Backend | llama.cpp **Vulkan** | No ROCm path for RDNA2 on Windows |
| Thinking budget | **Server-level flag only** | One server launch per budget; request fields are ignored |

---

## 1. One-time setup

```powershell
# Models (R1-Distill-Qwen 1.5B/7B, Qwen3 4B). Qwen3-8B is already on disk.
python -u scripts/download_models.py

# Benchmark data
python scripts/prepare_data.py      # MATH500, GSM8K (stdlib only)
python -u scripts/ingest_datasets.py  # GSM8K-Platinum, AMC23, AIME, StrategyQA (needs pyarrow)

# Verify the model registry and measured fit
python scripts/models.py
```

`scripts/models.py` is the registry. It records each model's context, KV cache type,
measured VRAM and decode speed. **Update it if you add a model.**

Measured fit (all inside the 10 GB cap):

| key | role | ctx | KV | VRAM | decode |
| --- | --- | --- | --- | --- | --- |
| `r1-distill-1.5b` | small | 32768 | q8_0 | 6,221 MB | 121.6 tok/s |
| `r1-distill-7b` | **primary** | 32768 | q4_0 | 9,409 MB | 61.9 tok/s |
| `qwen3-4b` | second family | 32768 | q8_0 | 9,799 MB | 95.4 tok/s |
| `qwen3-8b` | second family | 16384 | q4_0 | 10,090 MB | 59.4 tok/s |

---

## 2. Running experiments

```powershell
# Unbudgeted single trace (the lowest-compute reference)
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset math500 --limit 50

# Fixed thinking budget — the baseline the method must beat.
# Each value costs one server launch, so pass them together.
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset math500 --limit 50 `
    --budgets 1024,2048,4096

# Self-consistency: N traces at one budget, majority vote
python -u scripts/run_experiment.py --mode sc --model r1-distill-7b --dataset math500 --limit 50 `
    --samples 4 --budget 2048

# The proposed method
python -u scripts/run_experiment.py --mode adaptive --model r1-distill-7b --dataset math500 --limit 50 `
    --samples 4 --probe-budget 2048
```

Every run writes a timestamped folder under `results/`:

```
results/20260930-183203_adaptive_r1-distill-1.5b_math500/
├── metadata.json      # exact configuration, model spec, platform
├── generations.jsonl  # one record per generation (ignored by git, regenerable)
└── summary.json       # aggregate metrics
```

`generations.jsonl` is appended and flushed per generation, so a crash or a power cut
costs at most one question. Re-running never overwrites: a new timestamped folder is made.

---

## 3. Analysis

```powershell
python -u scripts/analyze.py                 # runs with >= 16 questions
python -u scripts/analyze.py --include-smoke  # include small runs
```

Writes to `results/analysis/`:

| File | Contents |
| --- | --- |
| `table.md` | one row per run: accuracy, tokens/query, tokens/trace, traces |
| `pareto.md` | accuracy/compute trade-off, grouped by model+dataset |
| `by_level.md` | per-MATH-level behaviour — where allocation should show up |
| `overthinking.md` | the answer-channel blowup evidence |

### Read token costs carefully

`tok/query` is what a deployment pays. `tok/trace` normalises across arms that sample
different numbers of traces. **A single-trace arm and a four-trace arm are not
comparable on totals** — that comparison would make whichever family you favour look
good by construction. Compare like with like:

- greedy / fixed ↔ each other (both 1 trace)
- sc@N / adaptive ↔ each other (both multi-trace)

---

## 4. What the metrics mean

| Metric | Meaning |
| --- | --- |
| `reasoning_tokens` | thinking tokens, counted from the logprob entries on the thinking channel |
| `content_tokens` | answer tokens, counted separately |
| `mean_logprob` / `perplexity` | confidence over the thinking trace |
| `step_entropies` | mean predictive entropy per quarter of the thinking trace — the stabilization signal |
| `answer_cap_rate` | share of runs where the answer channel had to be cut off |
| `finish_reason=length` | the model never committed; scored as incorrect, and reported |

`answer_cap` (default 4,000 characters) exists because a too-small thinking budget makes
the model abandon reasoning and pad the answer instead. Without it, one bad question
consumes the whole context. Truncation is recorded, never hidden.

---

## 5. Diagnostics

```powershell
python scripts/grading.py                       # grading unit checks
python -u scripts/check_logprobs.py             # does the server return logprobs?
python -u scripts/check_reasoning_logprobs.py   # do they cover reasoning tokens?
python -u scripts/fit_models.py                 # re-measure VRAM / speed for every model
python -u scripts/probe_model.py --model <id>   # quick throughput and length probe
```

---

## 6. Traps we already hit — do not rediscover these

1. **The thinking budget is not a request field.** `reasoning_budget`, `thinking_budget`,
   `reasoning_effort`, and `chat_template_kwargs.enable_thinking` are all silently
   ignored. The server returns HTTP 200 and generates normally, which makes it look like
   the budget simply has no effect. It must be `--reasoning-budget` at launch.
2. **`--cache-type-k/v q4_0` is what makes 16k fit.** At `f16` the 16k KV cache pushes the
   8B models over the cap.
3. **Keep `--parallel 1`.** llama.cpp defaults to 4 slots, multiplying the KV allocation
   and splitting the context; measured decode drops from 60 to 22 tok/s.
4. **Prefer many GPU layers, not many threads.** Prompt processing on this CPU is ~54 tok/s,
   so a long prompt is expensive if it lands on the CPU.
5. **Do not run two servers.** RAM, not VRAM, is what runs out.
6. **`/props` returns HTTP 501** on this build. Do not build on it.

---

## 7. Web UI / LM Studio note

Experiments do **not** go through LM Studio's server. `reasoning_client.py` launches the
`llama-server.exe` binary from the LM Studio backend directory directly, because the
per-budget flag and the reasoning-trace splitting are not reachable through the LM Studio
API. LM Studio is still where the model files live.

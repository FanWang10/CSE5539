# Session Handoff

*State of the CSE 5539 budget-constrained reasoning project at the end of an autonomous
working session. Written so a teammate can pick this up cold.*

> **⚠️ This handoff is from 2026-10-03 and is now a historical record.** It predates the n=120
> matched-seed sweep, the headroom retraction, the AIME and Qwen3-4B results, the 5090 coming back,
> and the literature positioning.
>
> **For the current state start at [`TASKS.md`](TASKS.md)** (the live queue, both machines) **and
> [`PROGRESS.md`](PROGRESS.md) §16** (this session's record: four retractions, the literature
> verdicts, the two proposals, the engineering findings). `README.md` carries the current findings
> and `docs/paper/plan.md` the contribution framing.
>
> The value below is in the **engineering** sections — the guards, the bugs, and the failure modes.
> Most still apply, and several recurred this session in new forms.

**Headline:** the pipeline is built and working end to end; three arms of the main experiment
have produced data; **two significant bugs were found and fixed**, one of which silently
corrupted model output. The adaptive method's core assumption was shown to be **wrong as first
implemented** and has been re-calibrated.

---

## 1. What was asked for, and what got done

| Asked | Status |
| --- | --- |
| Read the latest proposal and the project | done — `proposal_tex/acl_latex.tex` |
| Download the models the proposal names | **done** — R1-Distill-Qwen 7B + 1.5B, Qwen3 4B (Qwen3-8B was already on disk) |
| Organise the repo contents | done — see §6 |
| Write a plan and an implementation | done — `PLAN.md`, `docs/methods/pipeline.md` |
| Start implementing | done — runner, grading, analysis, plotting, calibration, ablations |
| Commit and push promptly | done — 8 commits, all pushed to `origin/main` |
| Keep documentation in English | done |

---

## 2. The two bugs that mattered

### 2.1 A quantized KV cache silently corrupted the model

The first 7B run **hung for four hours with zero output**. Isolating it (`scripts/debug_quality.py`)
produced this:

> With `--cache-type-k/v q4_0`, DeepSeek-R1-Distill-Qwen-7B emits token salad and never stops:
> `'222222222222<think>\nOkay, so so, I need to convert...'`. With `f16` it is clean.

| KV type | flash-attn | reasoning format | result |
| --- | --- | --- | --- |
| `q4_0` | on | deepseek | **garbage**, never terminates |
| `q4_0` | on | none | **garbage**, never terminates |
| `f16` | on | deepseek | clean, terminates |
| `f16` | on | none | clean, terminates |
| `q8_0` | off | deepseek | server fails to load |

**Why it mattered:** quantizing the KV cache was the only way 16k fit inside the 10 GB cap, so
there was real pressure to keep it. Every config now uses `f16`, and fixing it also **roughly
doubled the 1.5B's speed** (121.6 → 213.0 tok/s). This is a reportable finding in its own right:
a common small-GPU trick produced fluent-looking but degenerate output rather than an obvious
crash.

Corrected, measured configs:

| model | ctx | KV | VRAM | decode |
| --- | --- | --- | --- | --- |
| `r1-distill-7b` (primary) | 16384 | f16 | 9,947 MB | 67.4 tok/s |
| `r1-distill-1.5b` | 32768 | f16 | 6,189 MB | 213.0 tok/s |
| `qwen3-4b` | 16384 | f16 | 9,046 MB | 101.7 tok/s |
| `qwen3-8b` | 8192 | f16 | 10,150 MB | 63.2 tok/s |

### 2.2 The difficulty signal is not established (an earlier claim of mine was wrong)

An earlier revision of this file said the probe features were "inverted" (AUC 0.238) and that the
allocator was "spending its budget backwards", then fitted `--invert-length`. **That was
over-read from noise and is withdrawn.**

`scripts/test_signal_significance.py` permutation-tests the AUC with 20,000 shuffles:

| run | pairs | solved / unsolved | feature | AUC | p |
| --- | --- | --- | --- | --- | --- |
| pooled | 33 | 30 / 3 | thinking length | 0.356 | **0.45** |
| pooled | 33 | 30 / 3 | negated log-prob | 0.567 | **0.75** |
| 1.5B | 20 | 18 / 2 | thinking length | 0.306 | **0.44** |
| 7B | 13 | 12 / 1 | negated log-prob | 1.000 | **0.16** |

**Nothing is significant.** The cause is structural, not a bug: the 7B solves ~80–90% of MATH500,
so one to three unsolved items carry the entire contrast, and a grid search over feature direction
will happily fit that noise.

Why it mattered: the "calibrated" direction allocated the **largest** budget to short, *confident*
probes — the questions the model already handles. Applied at scale it would have wasted compute on
the easiest questions while appearing data-driven.

Guards now prevent recurrence:
- `calibrate.py` permutation-tests each feature and **refuses to endorse** an unestablished
  direction, printing that the fit is noise rather than emitting a recommendation.
- `run_adaptive_online.py` defaults `invert_length=False` and warns if the flag is used.
- `suite_phase2.ps1` no longer passes `--invert-length` to any arm.

**Design consequence:** difficulty-adaptive allocation cannot be calibrated against correctness on
a benchmark the model already scores 80–90% on. Either use a harder item set, use a signal that
varies continuously rather than one gated on a rare binary outcome, or drop the macro layer. The
first option is implemented as phase 3.

---

## 3. Results so far

### 7B primary model, 30 stratified MATH500 questions (6 per level)

| arm | traces | accuracy | tok/query |
| --- | --- | --- | --- |
| greedy, unbudgeted | 1 | 80.0% | 3,559 |
| fixed B=1024 | 1 | 80.0% | **1,510** |
| fixed B=2048 | 1 | **87.5%** | 1,699 |
| fixed B=4096 | 1 | 80.0% | 1,903 |

**Fixed B=2048 beats unbudgeted generation on both axes** — more accurate *and* 52% cheaper.
That is the overthinking premise as a number. (B=2048's 87.5% is on n=24; arms were still
completing.)

### Per-level, 7B — where the compute actually goes

| level | greedy | fixed B=1024 | fixed B=2048 | fixed B=4096 |
| --- | --- | --- | --- | --- |
| L1 | 100% @ 1,930 | 83% @ 1,328 | 100% @ 1,451 | — |
| L2 | 83% @ 936 | 100% @ 866 | 83% @ 1,127 | — |
| L3 | 100% @ 2,385 | 100% @ 1,669 | 100% @ 1,840 | — |
| L4 | 67% @ 2,184 | 67% @ 1,624 | 67% @ 2,377 | — |
| L5 | **50% @ 10,361** | 50% @ 2,064 | 50% @ 2,719 | — |

Two robust observations:

1. **L1–L4 accuracy barely moves across arms while cost varies up to 3×.** The budget hardly
   matters on easy questions.
2. **L5 greedily burns 10,361 tokens for 50%**, and three of its six questions ran to the
   16,384-token limit without answering. **All the failures live at L5.** That is the case for
   per-question allocation, stated in numbers.

### 1.5B, 20 questions

| arm | traces | accuracy | tok/query |
| --- | --- | --- | --- |
| greedy, unbudgeted | 1 | 85% | 3,193 |
| fixed B=1024 | 1 | 80% | 1,206 |
| fixed B=4096 | 1 | 85% | 2,327 |
| SC@N=4 B=2048 | 4 | 80% | 7,190 |
| adaptive | ~1.7 | 75% | 4,681 |

### 7B primary, 30 questions — final

| arm | traces | accuracy | tok/query |
| --- | --- | --- | --- |
| greedy, unbudgeted | 1 | 80.0% | 3,559 |
| fixed B=1024 | 1 | 80.0% | **1,510** |
| fixed B=2048 | 1 | 80.0% | 1,903 |
| fixed B=4096 | 1 | 80.0% | 2,372 |
| SC@N=4 B=2048 | 4 | 83.3% | 7,772 |
| adaptive | 2.4 | 80.0% | 7,312 |

**The adaptive method does not beat a fixed budget.** It ties the cheapest fixed budget on
accuracy at **4.8× the tokens**, so it is dominated rather than a Pareto improvement.

Three findings that do hold, and they are consistent with each other:

1. **Within the fixed-budget family there is nothing to gain.** Every single-trace budget scores
   80% while cost varies 2.4× — the overthinking result, measured.
2. **Self-consistency is a poor trade.** SC@N buys 3.3 points over the best fixed budget for 5.1×
   the compute, and all of those points come from Level 1; at L4 and L5, where accuracy is scarce,
   four traces change nothing.
3. **Early stopping cuts traces but not tokens.** It fired on 27 of 30 questions and drew 2.4
   traces against SC@N's 4.0 — a 40% reduction — but adaptive's per-trace cost is 46% higher, so
   the token total is unchanged. The mechanism works; the economics do not.
4. **Per-question allocation can be actively harmful when the signal is noise.** Four questions
   sent to B=3072 consumed **19,886 tokens each for 25% accuracy** — 13% of the question set
   absorbing 36% of the compute for almost no correct answers. This is the permutation test's
   warning made concrete.

> **Two of my own earlier conclusions about this arm were wrong, in opposite directions.** At 24 of
> 30 questions it appeared to be a Pareto improvement at 87.5%; before that it read as 2,383
> tok/query. Both were artifacts of a budget-split bug: the probe is written at `probe_budget`
> while traces are written at `B_i`, so a budget filter separated them and the question was scored
> by summing trace records on top of the choice record that already totalled them.
>
> The lesson worth keeping: an in-flight run is not merely noisier. This one pointed the **opposite
> way** from the final result, twice.

### The alloc-only ablation, and a trap in running it correctly

The attribution test: one trace per question, budget chosen by the allocator from that same
rollout, no consensus and no early stopping.

**The first attempt produced a plausible-looking but invalid measurement.** It read 83.3% at
4,430 tok/query — which would have been a good result, matching SC@N's accuracy for 43% fewer
tokens. Inspection showed `reused=0` for all 30 questions: the probe ran at `--probe-budget 4096`
while every allocation was 512–3072, so the probe was **never** reused and each question generated
a second trace. Those traces then ran to a mean of **2,130 reasoning tokens against a nominal
`B=1024`**, so the budget label did not describe the cost.

The arm was measuring a fixed ~4,096-token generate — a fixed-budget run wearing an allocation
label. It is rejected as a measurement.

Three consequences, all now handled:

1. `run_experiment.py` records `reused_probe` per question and reports `probe_reuse`
   `{count, of, rate}` in `summary.json`, warning that zero reuse means the probe budget exceeded
   every allocation. A silently degenerate ablation is exactly how a wrong conclusion reaches a
   paper.
2. A **cheap-probe variant** (`--probe-budget 1024`) makes most allocations at or below the probe,
   so the rollout is genuinely reused. That is the valid alloc-only measurement, and it is the
   stage that must be cited.
3. **Budget labels are not costs.** Where a rollout is reused, its token count is whatever the
   probe budget produced, not the allocated number. Any per-budget cost table must read
   `completion_tokens`, never the `budget` field.

This is the third time in this project that a number looked reasonable and was not. The pattern was
identical each time: aggregated cost disagreed with the per-question records, and only reading the
records revealed it.

---

## 4. What is implemented vs. promised

| Proposal claim | Status |
| --- | --- |
| Difficulty estimator, training-free | implemented; **sign now calibrated, sample small** |
| Per-question budget `B_i ∈ [B_min, B_max]` | implemented, 5-level discrete grid |
| **Step-level early stopping** | implemented as `--stop-signal consensus+entropy`: requires both answer-vote consensus **and** the thinking trace's mean step entropy to fall below a threshold, so stopping reflects stabilised *reasoning* not just agreeing answers. Code complete; **not yet run** |
| Uncertainty gate raising `B_i` | **not implemented** |
| Greedy / Fixed-B / SC@N baselines | implemented |
| Overthinking rate, Pareto curves | implemented (`scripts/plot_pareto.py`, SVG, **no dependencies**) |
| Second family (Qwen3) | measured and ready; **experiments not run** |
| Hard tail (AMC23/AIME), GSM8K-Platinum, StrategyQA | data ingested; **experiments not run** |

---

## 5. How to continue

```powershell
python scripts/models.py                      # model registry + measured fit
pwsh -NoProfile -File scripts/suite_7b.ps1    # the 7-arm primary suite
pwsh -NoProfile -File scripts/suite_phase2.ps1  # calibrated allocator + second family
python -u scripts/validate_signal.py          # does the probe predict solvability?
python -u scripts/calibrate.py                # fit the allocator's sign and weight
python -u scripts/analyze.py                  # tables -> results/analysis/
python -u scripts/plot_pareto.py              # SVG Pareto figure
python -u scripts/clean_results.py            # archive smoke runs
```

`suite_phase2.ps1` refuses to start while a `llama-server` is alive, because two servers exhaust
system RAM on this machine. `scripts/watchdog_phase2.ps1` launches it automatically once the GPU
goes idle, then chains phase 3. Phase 2 contains:

1. adaptive with the **plain** allocator direction (`--alpha 0.75`). `--invert-length` is
   deliberately **not** passed — the permutation test did not establish that direction.
2. `--ablate alloc-only`, isolating per-question allocation from trace consensus
3. a step-level stopping arm (consensus **and** stabilised step entropy)
4. a matched SC@N control at **B=1024**, the budget the allocator mostly picks
5. the **second model family** (Qwen3-4B): greedy, fixed grid, SC@N, adaptive

`suite_phase3_hard.ps1` then re-runs baselines and the adaptive method on **AMC23** and
**AIME 2024**, where the model actually fails often enough for the difficulty signal to be
measurable at all. It uses `run_adaptive_online.py`, which is the only runner that can escalate a
question's budget after seeing low consensus.

### Priorities, in order

1. **Let the 7B suite finish**, then the chained phase 2 and phase 3 (armed via
   `scripts/watchdog_phase2.ps1`).
2. **Close the matched-control gap (stage 3b of `suite_phase2.ps1`).** The allocator mostly picks
   `B=1024`, but the only completed SC@N control used `B=2048` — so the adaptive arm **cannot yet
   be separated from plain self-consistency at its own budget**. A `--mode sc --budget 1024` arm
   is required before any adaptive claim can be made. This is a comparison-design gap, not a bug,
   and it would have been easy to present an unfair win.
3. **Settle the allocator with `--ablate alloc-only`.** If allocation-only ≈ fixed budget, the
   macro layer is not earning its keep and the paper's contribution must shift to the micro layer.
4. **Re-run the signal test on the hard sets** (phase 3). MATH500 cannot establish the signal
   because the model solves too much of it; AMC23 and AIME can.
5. **Run the second family** (Qwen3-4B) to test generalization.
6. **The uncertainty gate is now implemented** — in `run_adaptive_online.py`, not in the batched
   runner. The batched mode cannot escalate by construction, since it groups questions by budget
   and never revisits one. The online runner keeps an LRU server pool and retries at a higher
   budget when the final vote share falls below `--tau-low`. It has **not been run yet**;
   phase 3 exercises it on AMC23 and AIME.
7. **Hard tail and GSM8K-Platinum / StrategyQA** for the difficulty-range argument.

---

## 6. Repository layout

```
CSE5539/
├── PLAN.md                      implementation plan and measured constraints
├── PROGRESS.md                  detailed session record (earlier phase)
├── README.md                    project overview
├── docs/
│   ├── PIPELINE.md              operator's guide: how to run everything
│   └── PILOT_RESULTS.md         pilot findings, both subjects
├── scripts/
│   ├── models.py                model registry (ctx, KV, measured VRAM/speed)
│   ├── reasoning_client.py      server lifecycle + streamed client with logprobs
│   ├── run_experiment.py        all four strategies + adaptive ablations
│   ├── grading.py               answer extraction and grading
│   ├── analyze.py               question-level metrics -> analysis tables
│   ├── plot_pareto.py           dependency-free SVG figures
│   ├── validate_signal.py       does the probe predict solvability? (AUC)
│   ├── verify_sc_metric.py      independent recount of the SC majority vote
│   ├── calibrate.py             fit the allocator's sign and weight
│   ├── ingest_datasets.py       5 new benchmarks, pinned + hashed
│   ├── prepare_data.py          MATH500 / GSM8K (pre-existing, stdlib only)
│   ├── download_models.py       resumable GGUF downloads
│   ├── fit_models.py            VRAM/RAM/speed harness
│   ├── fit_7b_safe.py           context search under the f16 KV constraint
│   ├── debug_generate.py        single-generation hang locator
│   ├── debug_quality.py         settings matrix for output corruption
│   ├── check_logprobs.py        capability probes
│   ├── check_reasoning_logprobs.py
│   ├── clean_results.py         archive smoke runs
│   └── suite_7b.ps1 / pilot_1p5b.ps1 / verify_models_safe.ps1
├── results/
│   ├── analysis/                rendered tables + SVG figures
│   ├── *_<run>/                 metadata.json + summary.json (generations ignored)
│   └── _archive/                smoke runs, excluded from headline analysis
├── data/                        downloaded datasets (gitignored) + manifests
└── proposal_tex/                the LaTeX proposal
```

---

## 7. Known limitations to state in the paper

- **Pilot scale.** 20–30 questions, 4–6 per difficulty level. One flip moves a level 17–25
  points. Nothing here is publishable as a result yet.
- **No energy measurement.** No AMD power counter is exposed (`root\WMI AMD_PM_CurrentPower`
  unavailable), so **no Joules/Query**. Report tokens and wall-clock and say so.
- **Grading is exact-match plus rational equivalence**, not symbolic. This understates accuracy
  on hard problems, which biases *against* the arms that solve them.
- **Single run per configuration, temperature 0.6.** No error bars.
- **Efficiency results are from a 12 GB consumer AMD GPU with Q3/Q4 quantisation.** The
  *relative* comparison between allocation policies transfers; absolute token counts and
  latencies do not.
- **Contamination.** These models have likely seen GSM8K/MATH. AIME 2025 postdates most releases
  and is the cleaner test — data is ingested but experiments have not run.
- **The adaptive arm mixes three effects** (probe, per-question budget, trace consensus). The
  ablations exist to separate them and had not finished.

### Literature positioning

Two related lines exist and should be cited rather than rediscovered:

- KV-cache quantisation quality trade-offs are actively discussed in the llama.cpp community
  ([llama.cpp discussion #20969](https://github.com/ggml-org/llama.cpp/discussions/20969)) — our
  result is a concrete, reproducible instance on a specific model/GPU pairing.
- Overthinking has a substantial literature, including mitigations for tool reasoning
  ([ThinkBrake](https://browse-export.arxiv.org/pdf/2510.00546)) and how batching suppresses it
  ([arXiv 2511.04108](https://browse-export.arxiv.org/pdf/2511.04108)).

Our sharper, less-covered angle is the **answer-channel blowup**: forcing commitment *too early*
does not make the model answer briefly — it abandons reasoning and pads the answer. Measured
worst case: 1,023 thinking tokens followed by 2,500+ characters of answer padding, cut off, never
converging. That is a direct, measured criticism of naive budget capping, and it should be a
headline result rather than a footnote.

---

## 8. A second machine: the RTX 5090 (`--remote`)

Added 2026-10-03. Read `docs/records/remote_5090.md` (integration and usage) and
`docs/records/remote_reproducibility.md` (whether a remote number means the same thing as a local one)
before using any of it. `taco.local/RTX5090_RUNBOOK.md` is the machine itself.

The motivation is §2 of the hardware assessment: a 12 GB card under a self-imposed 10 GB cap is
what forces Q3/Q4 quantisation, the 16k f16-KV ceiling, ~5.5 h AIME arms, and the outright
rejection of QwQ-32B. The second machine has 32 GB and about 3× the decode rate.

**Three results that matter more than the speedup.**

1. **QwQ-32B runs.** §3 rejected it at 12,271 MB with 1.1–1.7 GB of system RAM free. The same
   checkpoint now runs at a stable **66.4 tok/s at 32k with 27 GB of RAM free**. That rejection
   was the card's ceiling, not the model's. Note the speed: 66.4 tok/s for a 32B is about what
   the 7B manages locally (67.4).

2. **The 32 GB card has a sharp edge at 64k.** QwQ-32B at 65536 loads and answers, but decode
   falls 66.4 → **11.2 tok/s**. The card reads 31,298 MB of 32,607 MB, ~1.3 GB of headroom
   against a desktop that wants 2.1 GB, so WDDM is paging GPU memory to system RAM. No error,
   no warning, a 6× slowdown. **The practical ceiling is 32k.**

3. **Remote arms must not be pooled with local ones for anything that depends on termination.**
   A completed local arm was re-run on the remote changing only the machine. Throughput
   reproduced (2.93× decode, 3.8× wall clock) and accuracy was within sampling noise (L1/L2/L3
   identical). Mean tokens/question went 3,559 → 2,643 — but `scripts/remote/compare_runs.py`
   shows that **the whole of that gap is three questions**, ids 1, 96 and 425, which are the
   three the local build ran to the 16,384-token limit without answering. Excluding them the two
   machines agree to **1.065×**. So the difference is neither a cost shift nor a capability gap:
   it is that **the local build does not stop on the hardest Level-5 questions and the remote
   build does** (non-termination 3/30 → 0/30). That is the answer-channel blowup of §7, so the
   instability sits exactly where the paper's claim lives.

**New subjects are exempt from (3)** and are the right thing to spend the 5090 on: QwQ-32B and
Qwen3.8-27B have no local baseline at all, so remote measurements of them introduce no confound.

**Operational warning.** The remote box is somebody's gaming desktop and it is not reliable. Its
`llama-server` exited mid-arm three times with no diagnostic, and the whole machine rebooted once
mid-arm. Three separate code paths turned those failures into plausible-looking results before
they were caught — the same shape as §2.2, §3 and the alloc-only ablation. They now abort with
exit 3 and write **no** `summary.json`, and `scripts/remote/run_remote_arm.ps1` resumes
automatically. Do not run a remote arm without it.

# Cross-machine reproducibility: does a remote arm mean the same thing as a local one?

*2026-10-03. The check that must pass before any remote number is pooled with a local one.*

---

## 1. The question

`docs/REMOTE_5090.md` adds `--remote`, which runs an arm on the RTX 5090 over SSH. That is
roughly 3× faster on decode and 4× faster on wall clock, so the temptation is to move the
remaining sweep over and merge the results.

The two machines are **not the same execution environment**:

| | local (RX 6700 XT) | remote (RTX 5090) |
| --- | --- | --- |
| `llama-server.exe` | `llama.cpp-win-x86_64-vulkan-avx2-2.46.0` | ggml-org **build 11368**, Clang 20.1.8, CUDA 13.4 |
| GPU / driver | RX 6700 XT 12 GB | RTX 5090 32 GB, driver 617.14 |

Two llama.cpp revisions, two backends, two GPU vendors. So "remote = local but faster" is an
**assumption to test, not a fact**. This document tests it.

---

## 2. Method

Re-ran a completed local arm from scratch on the remote, changing **only** the machine.

| held constant | value |
| --- | --- |
| model file | `DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf` (same bytes; 4,683,073,248) |
| arm | `--mode greedy`, 30 stratified MATH500 questions |
| sampler | `temperature 0.6`, `top_k`/`top_p`/`min_p` at llama.cpp defaults |
| context / KV | `--ctx-size 16384`, `--cache-type-k/v f16` |
| server flags | `--n-gpu-layers 99 --threads 8 --flash-attn on --jinja --reasoning-format deepseek --parallel 1 --no-warmup` |
| budget | unbudgeted (`--reasoning-budget -1`) |
| limits | `--max-tokens 16384 --answer-cap 3000` |
| question selection | identical (same dataset file, `--limit 30`, stratified, `--seed 5539`) |

The local server argv was read off the running process (`Get-CimInstance Win32_Process`) rather
than copied from a script, so the comparison is against what actually ran.

Runs:
* local — `results/20260930-194853_greedy_r1-distill-7b_math500`
* remote — `results/20261003-055722_greedy_r1-distill-7b_math500`

### Model file identity

The comparison only means anything if both machines served the same weights, so the file was
hashed rather than assumed:

| file | bytes | SHA-256 |
| --- | ---: | --- |
| `DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf` (local) | 4,683,073,248 | `78272d8d32084548bd450394a560eb2d70de8232ab96a725769b1f9171235c1c` |
| `DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf` (remote) | 4,683,073,248 | *pending — the host was unreachable when this was written* |
| `QwQ-32B-Q4_K_M.gguf` (local) | 19,851,336,256 | `327f7e1bbb83f0ac930cf58a9afe89a58af8937ee77f6322128730a30a0f0e3b` |

The remote file was compared by **size only** at transfer time (the transfer itself is
integrity-checked by SSH's MAC, and every other model matched its source size exactly). Sizes
agreeing is not the same as bytes agreeing, so the remote hash is recorded here as outstanding
rather than asserted. It does not change the verdict below: the discrepancies found are in
*sampling and termination behaviour*, and a differing file would only make those more
confounded, not less.

Note that generation is **not seeded** (`run_experiment.py`'s `--seed` selects questions only),
so single-question differences carry no information. Only aggregate and per-level patterns do.

---

## 3. Results

### 3.1 Headline

| metric | local | remote | ratio |
| --- | ---: | ---: | ---: |
| accuracy | 80.0% | **86.7%** | +6.7 pt |
| mean tokens / question | 3,559 | **2,643** | **0.74×** |
| mean seconds / question | 59.1 | **15.0** | **0.25×** |
| decode (tokens/s, incl. prefill) | 60.2 | **176.5** | **2.93×** |
| wall clock, whole arm | 1,786 s | **467 s** | **0.26×** |
| errors | 0 | 0 | — |

**Throughput reproduces cleanly and is the point of the exercise: 2.93× decode, 3.8× wall
clock.** Everything else needs care.

### 3.2 Per level

| level | local acc | remote acc | local tok | remote tok | token ratio |
| --- | ---: | ---: | ---: | ---: | ---: |
| L1 | 100% | **100%** | 1,930 | 1,705 | 0.88× |
| L2 | 83.3% | **83.3%** | 936 | 1,434 | **1.53×** |
| L3 | 100% | **100%** | 2,385 | 2,189 | 0.92× |
| L4 | 66.7% | 83.3% | 2,184 | 2,071 | 0.95× |
| L5 | 50.0% | 66.7% | **10,361** | **5,816** | **0.56×** |
| overall | 80.0% | 86.7% | 3,559 | 2,643 | 0.74× |

### 3.3 Per question, not per average

The aggregate hid the mechanism. `scripts/remote/compare_runs.py` compares the two runs question
by question, and it changes the reading completely:

| | all 30 | excluding the 3 capped |
| --- | ---: | ---: |
| mean tokens, local | 3,559 | **2,146** |
| mean tokens, remote | 2,643 | **2,286** |
| ratio | 0.74× | **1.065×** |

**The entire aggregate gap is three questions.** Excluding the ones that hit the token cap, the
two machines agree on token cost to within 6.5%. Those three are ids 1, 96 and 425 — all Level 5
— and on the local machine **every one of them ran to the 16,384-token limit without producing
an answer**:

| id | level | local tokens | remote tokens | outcome |
| ---: | ---: | ---: | ---: | --- |
| 1 | L5 | **16,271** (capped) | 1,993 | local never answered; remote solved it |
| 96 | L5 | **16,273** (capped) | 8,671 | neither solved it |
| 425 | L5 | **16,302** (capped) | 6,917 | local never answered; remote solved it |

Agreement everywhere else:

| metric | value |
| --- | ---: |
| same outcome | 26/30 (87%) |
| solved by both | 23 |
| solved by exactly one | 4 (local only 1, remote only 3) |
| median per-question token ratio | 0.88 |
| Pearson r, token counts | 0.675 |
| `length_finish_rate` | **0.10 → 0.00** |
| `answered_rate` | **0.90 → 1.00** |

So the difference is **not** a systematic cost shift and **not** a capability gap. It is
categorical: the local build does not stop on the hardest Level-5 questions, the remote build
does.

A plausible mechanism, offered as a hypothesis rather than a finding: llama.cpp's handling of
reasoning channels and stop conditions moved substantially between 2.46.0 and build 11368 (the
`--reasoning-*` flag family, `--jinja` template handling, the reasoning parsers). A build that
ends a thinking block differently will change how often a generation terminates. It was not
isolated — see §6.

---

## 4. Verdict

**Accuracy reproduces within sampling noise, and so does token cost — but only for questions
that terminate. What does not reproduce is whether the hardest questions terminate at all.**

* Accuracy: L1/L2/L3 agree exactly; L4 and L5 differ by one question each. At n=30 one flip is
  3.3 points, so 80.0% → 86.7% is two flips and is not evidence of a real capability gap.
* Token cost: excluding the three capped questions, 2,146 → 2,286 — a ratio of **1.065**.
* Non-termination: **3/30 → 0/30**, and those three questions carry the whole of the −26%
  aggregate difference.

The failure mode is the concerning one, because **it is the phenomenon the project is about.**
`HANDOFF.md` §7 names the answer-channel blowup — "forcing commitment too early does not make the
model answer briefly, it abandons reasoning and pads the answer" — as a headline result. Rates of
`length` finishes and answer truncation are direct measurements of it, they are not stable across
these two builds, and the instability sits precisely where the paper's claim lives.

---

## 5. Rules for using remote numbers

1. **Do not pool local and remote records for anything that depends on termination** — tokens
   per question, `length_finish_rate`, `answer_cap_rate`. The 0.74× token ratio is not a speedup
   and not a cost difference: it is three non-terminating questions on one machine. Restricting
   a per-question cost comparison to items that *did* terminate is defensible — they agree to
   6.5% — but say that the restriction was made, because the restriction is the finding.
2. **Accuracy is the safest cross-machine statistic** — it agreed at L1/L2/L3 exactly — but
   still carries ±3.3 pt per flip at n=30.
3. **Compare remote arms against other remote arms.** A remote arm's baseline must be a remote
   arm. `--remote` is recorded in every `metadata.json` so this is checkable after the fact
   and cannot be got wrong by accident.
4. **Wall-clock and throughput claims may use the ratio**, since those are properties of the
   hardware and reproduced at 2.93×.
5. **The definitive matched-control arm (`sc --budget 1024`) must be re-run locally** before it
   is used to separate the adaptive method from plain self-consistency at its own budget
   (`HANDOFF.md` §5 priority 2). A remote version of that arm can inform, but cannot close, the
   gap — the comparison it feeds is a *cost* comparison, which is exactly rule 1.
6. **New subjects are exempt**, and this is where the remote earns its keep: QwQ-32B and
   Qwen3.8-27B have **no local baseline at all** (see `HARDWARE_MODEL_ASSESSMENT.md` §3, §6),
   so remote measurements of them introduce no confound. They are the right thing to spend the
   5090 on.

---

## 6. What was not isolated, and how to isolate it

The remote differs from the local machine in **four** ways at once:

| variable | local | remote |
| --- | --- | --- |
| llama.cpp revision | 2.46.0 | 11368 |
| backend | Vulkan | CUDA |
| GPU | RX 6700 XT | RTX 5090 |
| driver | AMD | NVIDIA 617.14 |

The check above shows *that* they differ, not *which* variable causes it. Separating them
would need, in increasing order of cost:

1. **`llama.cpp-win-x86_64-vulkan-avx2-2.46.0` on the 5090.** The remote already has LM
   Studio's 2.49.0 Vulkan and CUDA backends, but those are engine-protocol binaries that
   cannot be driven from a command line (§`RTX5090_RUNBOOK.md` 3.1). Build 2.46.0 for CUDA on
   the remote and re-run this arm: same revision, same backend family, nothing left but the
   GPU.
2. **Build 11368 (CUDA) on the local machine** — impossible, the card is AMD.
3. **Build 11368 with `-DGGML_VULKAN=ON` locally** — isolates revision from backend, at the
   cost of a build.

Option 1 is the cheap and decisive one, and it is the obvious next step if any remote cost
number is ever to be used.

---

## 7. Raw artifacts

| what | where |
| --- | --- |
| local arm | `results/20260930-194853_greedy_r1-distill-7b_math500/` |
| remote arm | `results/20261003-055722_greedy_r1-distill-7b_math500/` |
| remote fit | `results/model_fit_remote.json` |
| remote support | `scripts/remote/`, `scripts/reasoning_client.py` (`RemoteLlamaServer`) |
| operator guide | `docs/REMOTE_5090.md`, `taco.local/RTX5090_RUNBOOK.md` |

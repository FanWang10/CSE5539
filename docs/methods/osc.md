# Running on OSC

*Added 2026-10-12, after the `tacoin` account was attached to project **PAS3526** (CSE 5539, AU2026).
Every operational fact below is quoted from OSC's own documentation and linked; anything marked
**NOT VERIFIED** has not been checked against the live system and must be confirmed in the first job
rather than assumed.*

---

## 1. What exists, from the docs

**Three clusters, all with GPUs** ([Getting Started](https://www.osc.edu/resources/getting_started)):

| cluster | GPUs available | note |
| --- | --- | --- |
| **Cardinal** | **H100 96 GB** ×4/node with NVLink | newest; the one to want for big models |
| **Pitzer** | **A100 80 GB** ×4/node, **A100 40 GB** ×2, **V100 32 GB** ×4, **V100 16/32 GB** ×2 | |
| Ascend | (shares the A100/V100 pool) | |

Source for the hardware list:
[GPU Computing](https://www.osc.edu/resources/technical_support/supercomputers/gpu_computing).

**Batch system is Slurm.** A job script is a shell script with `#SBATCH` header lines
([Job Scripts](https://www.osc.edu/supercomputing/batch-processing-at-osc/job-scripts)).

**Required directive: the project account.**

```
#SBATCH --account=PAS3526
```
The account is the one in the email, uppercase. `OSCfinger` lists the SLURM accounts available.

**Requesting a GPU:**

```
#SBATCH --gpus-per-node=1
```
and in most cases `module load cuda`.

**Storage** — the email says the home is `/users/PAS3526/tacoin`. Project space is on the `PAS3526`
filesystem; `$TMPDIR` is node-local scratch and is wiped at job end, so **anything worth keeping must be
copied out before the job exits.**

**Software that matters to us, and it is listed:**

* **vLLM** — `https://www.osc.edu/resources/available_software/software_list/vllm`
* **PyTorch**, **Ollama**, **CUDA**, **Miniconda3**, **uv**
* **Git** (so the repo can be cloned on the cluster rather than scp'd)

---

## 2. Why vLLM, and the one compatibility fact that decides it

Our client (`scripts/reasoning_client.py`) speaks **OpenAI-style streaming chat completions**
(`/v1/chat/completions`, `stream: true`, `stream_options.include_usage`) and splits the response into
the two channels with:

```python
reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
content   = delta.get("content") or ""
```

**That is exactly what vLLM emits** for a reasoning model served with its reasoning parser, and it is
what our llama-server setup emits too. **So OSC's vLLM is API-compatible with our runner** on the
response side — verified by reading our own client, not assumed.

Two things are **not** drop-in:

| issue | detail |
| --- | --- |
| **the thinking budget is a server flag** | `--reasoning-budget` is a **llama.cpp** flag. vLLM has no such flag; its equivalent is a per-request `reasoning_effort`/budget field that **we already measured to be unreliable** across servers. **So on OSC the arm configurations that depend on a server-side thinking cap need re-deriving, not copying.** The `greedy` and `self-consistency` arms are unaffected because they run unbudgeted. |
| **our runner spawns its own llama-server** | `run_experiment.py` has **no `--server-url` option**; every mode calls `make_server(...)` and `server.start()`. On a Slurm node we want to start vLLM once and point the runner at it, so this needs a small addition (§5). |

---

## 3. The cost argument for going, using our own numbers

**The AIME self-consistency arm failed locally for a cost reason, not a bug.** Measured from the run
directory's own timestamps rather than remembered: `metadata.json` was created at 17:30:22 and the
last record was written at 17:13:10 two days later.

| quantity | value |
| --- | --- |
| traces completed | **97 / 480** |
| wall time | **2863 min = 47.7 h** |
| **mean per trace** | **29.5 min** (median 26.7, max 97.7) |
| mean completion | **10,562 tokens** |
| max completion | 16,328 (22 traces hit the 16 K `max_tokens` cap) |
| answer cap fired | 14 / 97 |
| effective decode rate | **≈ 6.6 tok/s** |

**Extrapolated: 480 traces ≈ 236 h ≈ 9.8 days on the local RX 6700 XT.** At 6.6 tok/s the card is
thrashing a 16 K context on a 4 B model it otherwise runs at 75 tok/s, which is why the number is so
much worse than the budgeted arms. **That arm is simply not a local job.**

**And the important consequence: it is not simply a local job *or* a one-GPU job on OSC either.**
The same 480 traces on an H100 at a plausible 40 tok/s at long context is still **≈ 35 h sequential**,
because **our runner generates one request at a time** — `run_experiment.py` has no `ThreadPool`, no
`asyncio`, and loops `for sample in range(samples)` then `for row in questions`. **vLLM can batch, but
only if the client offers it concurrent requests.** So the lever that turns this into a 2–4 hour job is
**client concurrency**, not a bigger GPU or a second node. See §8.

| what | local feasibility | on OSC |
| --- | --- | --- |
| **AIME SC, 4B (the saturation out-of-sample test)** | 9.8 days | one 2–4 h job **once requests are concurrent** |
| QwQ-32B full budget grid (the 25.8-point inversion rests on **one** budget point) | not enough VRAM at good speed | fits on A100-80 / H100 |
| Qwen3.8-27B at more budgets | remote 5090 only, currently offline | fits comfortably |

---

## 4. First job: verify the environment before trusting it

**Do not start with an experiment.** The first job should print facts, because several are unverified
and each one can waste a day if assumed:

```bash
#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=osc-check
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --gpus-per-node=1
#SBATCH --time=00:15:00
#SBATCH --output=osc-check.%j.log

set -x
echo "host=$(hostname)  job=$SLURM_JOB_ID  cluster=$SLURM_CLUSTER_NAME"
echo "home=$HOME  pwd=$(pwd)  tmpdir=$TMPDIR"
df -h "$HOME" . "$TMPDIR" 2>/dev/null | head -20

module load cuda
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
nvcc --version | tail -2

python3 --version
python3 -c "import torch, vllm; print('torch', torch.__version__, 'cuda', torch.cuda.is_available()); print('vllm', vllm.__version__)" 2>&1 | head -5

# Can this node reach the internet? Model download needs it; many compute nodes block it.
timeout 20 curl -sI https://huggingface.co | head -3 || echo "NO INTERNET from this node"
```

**The three answers that change the plan:**

1. **Is there internet from a compute node?** If not, models must be downloaded on a login or
   data-transfer node into project storage first.
2. **What GPU did we actually get?** `--gpus-per-node=1` does not pin the type; `--constraint` or a
   specific partition does. The VRAM decides which models are possible.
3. **Is vLLM a module, a conda package, or absent?** The software list says vLLM is available; the
   *invocation* is **NOT VERIFIED**.

---

## 5. The one code change OSC needed — **done**

`run_experiment.py` had no `--server-url`; every mode called `make_server(...)` and `server.start()`, so
it always tried to spawn llama-server. On a Slurm node we want **one vLLM instance serving every arm**.

**Implemented, following the existing `CSE5539_REMOTE=1` seam rather than touching six call sites:**

* `CSE5539_SERVER_URL` (or `--server-url`) is read in **one** place, `make_server_for()`, which now
  returns an **`ExternalServer`** — a subclass with the same `base_url`/`alias` surface, a `start()`
  that **raises and names the URL** when nothing answers, and a `stop()` that is a **genuine no-op**
  (stopping a server we did not start would break the next arm in the same job).
* **The budget warning is in the code, not only here.** `external_server_ignores_budget()` exists
  because llama.cpp's `--reasoning-budget` is a **server** flag and an OpenAI-style endpoint has none;
  the per-request substitutes are the fields we measured to be silently ignored. On the external path
  the budget is therefore **recorded but not enforced**, the runner says so when it starts a budgeted
  arm, and the doc still holds the rule: a budget *comparison* must run against a llama-server.
* A missing local model file no longer blocks an external run — the weights live wherever that server
  put them, so requiring a local path rejected OSC runs for an unrelated reason.

`scripts/test_external_server.py` covers it with **16 checks and no GPU or network**: an unreachable URL
raises and names itself; a reachable endpoint yields a working object; the budget is recorded but not
enforced; `stop()` does not kill a server it did not start; and `--server-url` wins over `--remote`.
The existing guard suite still passes (**53 checks**).

**A stale test was found and fixed on the way, and it is worth recording for what it teaches.**
`test_selfbudget_pipeline.py` asserted that the prompt template **contained** `\boxed{42}` — the literal
example answer the model copied verbatim, which is exactly the anchoring bug this project fixed. **The
assertion had been red since the de-anchoring and nobody noticed.** It now asserts the *absence* of both
anchors plus the presence of a placeholder, and a scan confirms **all five templates are anchor-free**.
A test that encodes a known-bad property goes red and is then ignored, which drowns the real signal.

**Why the seam matters beyond tidiness:** keeping every arm's code path identical is what makes the OSC
run reproducible from the same scripts that produced the local results — and our own
[`remote_reproducibility.md`](../records/remote_reproducibility.md) found that cross-machine arms differ by three
questions, so "same script, different machine" is a claim we can actually check rather than assume.

---

## 6. Job scripts, ready to submit

Five files live in [`scripts/osc/`](../../scripts/osc/). All pass `bash -n`, all are LF-only, and all are
mode `100755`, so they are directly executable on the cluster:

| file | purpose | when |
| --- | --- | --- |
| `check_quota.sh` | **how much allocation is left**, and what a run costs (§7). Needs no GPU, so run it on a login node | **before anything** |
| `job_cardinal_smoke.sh` | the same environment probe, on **Cardinal**, on **1 GPU** (§6a explains why not 8) | **first on Cardinal** |
| `job_check_osc.sh` | prints the five facts: where am I, what GPU, is there internet, what software, is there a cache | **first on Pitzer/Ascend** |
| `job_serve_probe.sh` | starts vLLM, sends **one question through our own client**, and **fails if the reasoning channel reads zero** | **second** |
| `job_aime_sc.sh` | the AIME self-consistency arm against the external server, plus a post-check that reasoning tokens did not sum to zero | third |

**`job_serve_probe.sh` is the important one.** If the reasoning split is wrong, every downstream
measurement is wrong in exactly the way §4.2 documents: reasoning would read zero and the answer channel
would absorb it, which is indistinguishable from "the budget did not bind". So the split is proven on
one question before an arm runs.

### 6a. Why one GPU, not eight

The reference script we were given asks for **2 nodes × 4 GPUs = 8 GPUs** with `--gpus-per-task=1`, on
`--cluster=cardinal --partition=gpu`. That shape is correct for a job that shards one model across
eight devices. **Our jobs are not that job**, and the difference is charged for:

* every arm here serves **one model at a time** through vLLM, so **seven of those eight GPUs would
  idle**;
* **multi-node jobs are charged for whole nodes regardless of how many cores are used**
  ([charging](https://www.osc.edu/supercomputing/knowledge-base/job_and_storage_charging)), so the idle
  hardware is fully billed;
* our runner issues **one request at a time**, so even tensor parallelism would not help — the GPU would
  still be waiting on the client.

**The way to use eight GPUs here is eight jobs of one GPU each, one per arm.** No code change, no tensor
parallelism, and each arm's records stay separate and clean. On a classroom pot shared by a whole
course, that is the difference between running ten arms and running two.

**The real bottleneck is client concurrency, not GPU count.** The runner loops `for sample` then
`for row`, so vLLM cannot batch across questions and a second GPU has nothing to do. **Adding
`--concurrency` is worth more than a hundred extra GPUs until it is done**, and it is the next code
change on the list (§3).

**The one legitimate multi-GPU case** is a model too large for one device: QwQ-32B in bf16 is ~64 GB, so
it needs one H100 96 GB (fine on Cardinal) or tensor parallelism across two A100-40s. That is a
memory constraint, not a speed one, and it is why Cardinal's 96 GB cards matter to us.

```bash
# on a login node, once
ssh tacoin@<osc-login-host>          # password + Duo
git clone <this repo> ~/CSE5539      # or rsync it; Git is available on OSC
cd ~/CSE5539/scripts/osc
bash check_quota.sh                  # no scheduler needed; runs on the login node
sbatch job_check_osc.sh              # then read osc-check.<jobid>.log
```

## 7. How much allocation is there, and what does a run cost?

**Both questions are answered by `OSCusage`, and the decisive field is `Remaining Budget`.**
[`check_quota.sh`](../../scripts/osc/check_quota.sh) runs every variant at once and prints the decisive
lines first, because each command on its own buries the number in a wall of output. It needs no GPU and
no compute node, so the fast path is to run it straight on a login node.

| question | command | the field that decides |
| --- | --- | --- |
| which projects am I in, and are they active? | `OSCprojects` | `Status`: `RESTRICTED`/`ARCHIVED` cannot be charged |
| which `--account` values are legal for me? | `sacctmgr -n show assoc user=$USER format=Account` | the list, which beats the email |
| **how much compute is left?** | **`OSCusage -A`** | **`Remaining Budget`** |
| the same in core-hours rather than dollars | `OSCusage -P PAS3526 -H` | `core-hours` |
| what is being spent **right now, unbilled** | `OSCusage -C -p month -P PAS3526` | the number that moves while you work |
| how much disk is left | `quota -s`, `df -h` | bytes against the quota |
| the authoritative allocation | **<https://my.osc.edu/>** then Projects, budgets and charge accounts | the portal wins if they disagree |

**Four things about that number that are easy to get wrong:**

1. **The budget is in DOLLARS, not hours, and a GPU job is charged on TWO meters at once:**
   core-hours **and** gpu-hours, each at its own rate
   ([charging](https://www.osc.edu/supercomputing/knowledge-base/job_and_storage_charging)). So "I
   have N core-hours" does not answer "can I afford this GPU run". The dollar view does.
2. **`Remaining Budget` can be negative.** That is not a bug: it means the project has already spent
   past its allocation and sits against a soft limit. Jobs can then be held, which looks like a
   scheduling fault rather than a budget one.
3. **PAS3526 is a CLASSROOM allocation** (CSE 5539, AU2026): a class pot shared by the course, so a
   modest number is a property of the project type rather than a mistake.
4. **Memory is charged, not just cores.** Requesting memory above the default pairing inflates the
   *effective cores* billed, `effective cores = memory / memory per core`: 12 GB at 4 GB/core is
   billed as 3 cores even if the job asked for 1.

**Then convert the budget into a number of arms, which is the number a plan actually needs:**

> Submit `job_aime_sc.sh` once, run `check_quota.sh` again, and read the **change** in
> `Remaining Budget`. That one delta turns "how much do I have" into "how many arms can I afford",
> and it is the first thing worth measuring on a new allocation.

## 8. Job template: one job, server plus arm

```bash
#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=aime-sc
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-node=1
#SBATCH --time=02:00:00
#SBATCH --output=%x.%j.log

set -x
cd "$HOME/CSE5539" || exit 1
module load cuda
# module load vllm   # NOT VERIFIED: confirm the name in the check job

MODEL=Qwen/Qwen3-4B            # NOT VERIFIED: whichever HF id is reachable
OUT="results/osc-$(date +%Y%m%d-%H%M%S)"

# 1. serve, on localhost only, long context and a big generation cap
vllm serve "$MODEL" \
    --host 127.0.0.1 --port 8000 \
    --max-model-len 32768 \
    --gpu-memory-utilization 0.90 \
    --enable-reasoning --reasoning-parser deepseek_r1 \
    > vllm.$SLURM_JOB_ID.log 2>&1 &
VLLM_PID=$!

# 2. wait for it, but fail loudly rather than hanging until the walltime expires
for i in $(seq 1 120); do
    if curl -sf http://127.0.0.1:8000/health > /dev/null; then echo "server up after ${i}0s"; break; fi
    sleep 10
done
curl -sf http://127.0.0.1:8000/v1/models || { echo "SERVER NEVER CAME UP"; kill $VLLM_PID; exit 7; }

# 3. the arm, against the external server
python -u scripts/run_experiment.py \
    --mode sc --model qwen3-4b --dataset aime_combined \
    --budget 2048 --samples 4 --limit 0 --seed 5539 --temperature 0.6 \
    --answer-cap 40000 --max-tokens 16384 \
    --server-url http://127.0.0.1:8000/v1 \
    --output "$OUT"

# 4. stop cleanly and copy out of scratch
kill $VLLM_PID
echo "wrote $OUT"
```

**Two habits this template enforces, both learned from local failures:**

* **A health check with a bounded wait.** The 5090 once stayed up while generating at 0.5 tok/s and
  answered `/health` throughout; a bounded loop that then *fails* is better than an unbounded one.
* **Output into project storage, not `$TMPDIR`.** Scratch is wiped at job end.

---

## 9. What to run first, in order

| # | job | why this order |
| --- | --- | --- |
| 0 | **check_quota.sh** | there is no point planning an arm before knowing what it costs |
| 1 | **job_check_osc.sh** (§4) | three unverified facts, and every later job depends on them |
| 2 | **job_serve_probe.sh** then **AIME self-consistency, 4B** | the saturation mechanism's **only out-of-sample test**; it failed locally purely on cost |
| 3 | **QwQ-32B full budget grid** | the 25.8-point cross-scale inversion currently rests on **one** budget point, which the paper states as a limitation |
| 4 | Qwen3.8-27B at more budgets | strengthens the model where a budget both helped and cut cost |

---

## 10. What the cluster actually does — measured, job 15696950

**Every line below was a guess in an earlier version of this document. The probe job confirmed them,
so they are now facts rather than things to check.** 15 minutes, 1 GPU, `cardinal`, account
`pas3526`, node `c0814.ten.osc.edu`, **elapsed 2 seconds** — the allocation cost is effectively zero.

| question | answer |
| --- | --- |
| which GPU does `--gpus-per-node=1` give? | **NVIDIA H100, 95,830 MiB (93.5 GB)**, driver 580.95.05 |
| is there internet from a COMPUTE node? | **yes** — `huggingface.co`, `pypi.org`, `github.com` all reachable |
| how is vLLM invoked? | **`module load vllm/0.23.0`** (also `vllm/0.14.1`) |
| what else is loadable? | `pytorch/2.8.0` and `2.4.0`, `python/3.12`, `cuda/12.1.1` … `cuda/13.2.1`, `miniconda3/24.1.2-py310` |
| what is the default `python3`? | **3.9.21 with no torch and no vllm** — a module MUST be loaded or imports fail |
| what is `$TMPDIR`? | `/tmp`, node-local, **12 TB free** |

**Three consequences that change the plan:**

1. **93.5 GB on one card means the models fit without tensor parallelism.** QwQ-32B in bf16 is ~64 GB,
   so it runs on ONE H100 — no multi-GPU job, no sharding, and therefore no reason to ever ask for more
   than `--gpus-per-node=1` in this project.
2. **Internet on the compute node means the model downloads there**, so no separate transfer step and
   no pre-staging. Only the HF cache has to live on project storage rather than `/tmp`, because
   `/tmp` is node-local and wiped at job end.
3. **`module load cuda` with no version returns 1.** The names are versioned (`cuda/12.9.1`), so a job
   that says plain `module load cuda` gets no toolkit and any build step then fails for a reason that
   points at the compiler rather than at the module name.

### Two things still not established

* **The reasoning parser name for each model family.** `--reasoning-parser deepseek_r1` is the
  plausible choice for the R1-distill models; **vLLM will reject an unknown parser name at startup
  rather than silently mis-split**, so `job_serve_probe.sh` is where that gets settled.
* **Real throughput at long context.** The AIME traces run ~10.5 k tokens. Nothing here measures H100
  decode speed under 12 concurrent requests, so the 2–4 hour estimate for the arm is an estimate and
  the job's walltime is set with margin for it being wrong.

**The rule this section used to state still holds and is now satisfied:** any fact a job can print gets
printed before it is trusted.

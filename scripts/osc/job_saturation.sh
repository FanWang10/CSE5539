#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J sat-60q
#SBATCH -o sat_%j.out
#SBATCH -e sat_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=gpu
#SBATCH --time=02:00:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=12
#SBATCH --gpus-per-task=1

# THE SATURATION MECHANISM'S OUT-OF-SAMPLE TEST (60-question version).
#
# CUT FROM 120 TO 60 QUESTIONS PURELY TO FIT A SCHEDULABLE WALLTIME, and that is a scheduling fact
# rather than a scientific one: the gpu partition had 464 pending jobs against 24 nodes and
# `squeue --start` estimated the earlier 6-hour request a week out (2026-11-03). 235 of those pending
# jobs ask for ten minutes, so short requests backfill into gaps immediately -- the first smoke job
# started in eight minutes. A six-hour request needs a six-hour hole. The walltime request, not the
# work, is what made it unschedulable.
#
# Both benchmarks get the SAME 60 questions, so the entropy comparison stays symmetric. It is a
# smaller sample than the local MATH500 arms (n=120), which the analysis must state rather than gloss:
# a difference that only appears at n=120 would be too small to act on.
#
# docs/findings/saturation_mechanism.md: per-question budget allocation can only gain where a
# question's success probability is not already 0 or 1, and MATH500 turned out to be almost
# all-or-nothing (109 of 120 questions identical in all four samples, ~0.16 bits of entropy). The
# mechanism predicts AIME -- where the oracle headroom is +8.3 against MATH500's +2.5..+6.7 -- must be
# LESS saturated. The repository held six self-consistency arms and all six were MATH500, so that
# prediction had never been tested.
#
# BOTH BENCHMARKS RUN HERE, against the same server and the same settings, because measuring AIME on
# OSC and comparing it to a locally-measured MATH500 that used a llama.cpp thinking budget would
# confound "different benchmark" with "different intervention".
#
# ---- WHAT JOB 15717440 GOT WRONG, and what changed ----------------------------------------------
#
# 1. vLLM died with `FileNotFoundError: [Errno 2] No such file or directory: 'ninja'`. Its flashinfer
#    backend JIT-compiles kernels and shells out to ninja, which IS installed at
#    /apps/vllm/0.23.0/.venv/bin/ninja -- but `module load vllm/0.23.0` does not put that directory on
#    PATH, so the build could not find it. The failure surfaces as "Engine core initialization
#    failed", which reads like a GPU or memory problem and sent me looking at parser names instead.
#    FIX: prepend the venv's bin to PATH.
#
# 2. The startup loop waited the full 30 minutes per parser even though the server had already DIED
#    two minutes in. That burned an hour of a six-hour allocation on a process that was never coming
#    back. FIX: the loop checks the process is alive and gives up the moment it is not.
#
# 3. The parser was never the problem -- both failed identically -- so the fallback list is gone and
#    one parser is tried. If it is rejected, vLLM says so at startup and the job fails fast.

set -u
cd "$HOME/CSE5539" || { echo "repo missing"; exit 1; }

module load vllm/0.23.0 2>&1 | tail -2

# THE FIX. vllm's own venv holds vllm, ninja and the matching python. Without this the module is loaded
# but none of its tools resolve, because the module does not actually put .venv/bin on PATH.
export PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
PY=/apps/vllm/0.23.0/.venv/bin/python3
VLLM=/apps/vllm/0.23.0/.venv/bin/vllm

echo "python : $($PY --version 2>&1)"
echo "vllm   : $("$PY" -c 'import vllm; print(vllm.__version__)' 2>&1 | tail -1)"
echo "ninja  : $(command -v ninja || echo STILL-MISSING)"
echo "gcc    : $(command -v gcc || echo MISSING)"
echo "cmake  : $(command -v cmake || echo MISSING)"

# THE SECOND FIX: nvcc fatal: Unsupported host compiler 'ICC'.
# `module load vllm/0.23.0` pulls in intel/2021.10.0 (for MKL), which points the host-compiler
# variables at Intel's ICC. flashinfer JITs sampling kernels with nvcc, and nvcc refuses ICC outright,
# so the build dies -- again surfaced as "Engine core initialization failed" rather than as a compiler
# problem. Pinning CC/CXX/CUDAHOSTCXX to the system GCC overrides whatever the Intel module left behind.
#
# Note this happens LATE in startup: the weights had already loaded (7.56 GiB) and the KV cache had
# already been sized (75.05 GiB, 546k tokens, "Maximum concurrency 13.34x"), so the failure looked like
# a model-loading or memory problem when it was a compiler mismatch in a sampling kernel.
export CC=/usr/bin/gcc
export CXX=/usr/bin/g++
export CUDAHOSTCXX=/usr/bin/g++
echo "CC=$CC  CXX=$CXX  CUDAHOSTCXX=$CUDAHOSTCXX"

# BOTH OF THESE ARE UNCONDITIONAL NOW, because job 15971831 measured that both are required:
#
#   VLLM_USE_FLASHINFER_SAMPLER=0 -- without it flashinfer JIT-compiles sampling kernels and the build
#       dies with "nvcc fatal: Unsupported host compiler 'ICC'". Pinning CC/CXX was NOT sufficient:
#       job 15943966 attempt 1 had the pin and still failed, and only attempt 2 -- which also disabled
#       the sampler -- came up in 90 seconds. Disabling it is the actual fix, not a precaution.
#
#   VLLM_USE_V2_MODEL_RUNNER=0 -- REQUIRED FOR thinking_token_budget. vLLM 0.23 logs "Model Runner V2
#       does not yet support the thinking_token_budget request parameter" and then ignores it. That
#       field is the per-request equivalent of llama.cpp's --reasoning-budget, which the local MATH500
#       baselines used at 2048. Without this the OSC arms would record a budget they never applied.
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0
echo "VLLM_USE_FLASHINFER_SAMPLER=$VLLM_USE_FLASHINFER_SAMPLER  VLLM_USE_V2_MODEL_RUNNER=$VLLM_USE_V2_MODEL_RUNNER"

# flashinfer compiles kernels on first use and caches them. The cache must be writable and should
# survive the job, so it goes on home rather than node-local /tmp, which is wiped at exit.
export FLASHINFER_WORKSPACE_BASE="$HOME/.cache/flashinfer"
mkdir -p "$FLASHINFER_WORKSPACE_BASE"
export HF_HOME="$HOME/hf"
mkdir -p "$HF_HOME"

PORT=8000
MODEL="${MODEL:-Qwen/Qwen3-4B}"
MAXLEN="${MAXLEN:-40960}"
PARSER="${PARSER:-qwen3}"

# Start, wait, and if it dies, try ONE fallback -- all inside a single queue slot.
#
# TWO FAILURES IN A ROW ON THIS STARTUP PATH, each of which looked like something else:
#   1. FileNotFoundError 'ninja'      -> the venv's bin was not on PATH (fixed above)
#   2. nvcc: Unsupported host compiler 'ICC' -> the Intel module's CC leaked into flashinfer's JIT
#
# Rather than discover a third one a queue wait later, the two candidate remedies are attempted back to
# back. The fallback disables flashinfer's sampler, which removes the JIT step entirely even if the
# compiler pinning somehow does not take. Fail-fast is 90 seconds per attempt, so trying both costs
# nothing compared with another day in the queue.
start_and_wait() {
    local label="$1"; shift
    echo "=== attempt [$label] starting vLLM ==="
    echo "    extra env: $*"
    env "$@" "$VLLM" serve "$MODEL" \
        --host 127.0.0.1 --port "$PORT" \
        --max-model-len "$MAXLEN" \
        --gpu-memory-utilization 0.90 \
        --reasoning-parser "$PARSER" \
        > "vllm.${SLURM_JOB_ID}.${label}.log" 2>&1 &
    SERVER_PID=$!
    echo "    server pid=$SERVER_PID"

    local up=0
    for i in $(seq 1 120); do
        if ! kill -0 "$SERVER_PID" 2>/dev/null; then
            echo "    !!! process DIED after $((i*10))s"
            break
        fi
        if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
            up=1; echo "    server up after $((i*10))s"; break
        fi
        sleep 10
    done
    if [ "$up" -ne 1 ]; then
        echo "    !!! never came up. Root-cause lines:"
        grep -E "nvcc fatal|FileNotFoundError|CalledProcessError|ImportError|ModuleNotFound|Error:" \
            "vllm.${SLURM_JOB_ID}.${label}.log" 2>/dev/null | head -6 | cut -c1-200 | sed 's/^/      /'
        kill "$SERVER_PID" 2>/dev/null
        wait "$SERVER_PID" 2>/dev/null
        SERVER_PID=""
        return 1
    fi
    return 0
}

SERVER_PID=""
# Attempt 1: system GCC pinned as host compiler.
start_and_wait gcc CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++ \
    || start_and_wait nogpu \
       CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++ VLLM_USE_FLASHINFER_SAMPLER=0

if [ -z "$SERVER_PID" ]; then
    echo "!!! BOTH startup attempts failed; see vllm.${SLURM_JOB_ID}.*.log"
    exit 7
fi
curl -s "http://127.0.0.1:${PORT}/v1/models" | head -c 200; echo

# PROBE BEFORE THE ARMS. If the reasoning split is wrong, reasoning reads zero and the answer channel
# absorbs it -- indistinguishable from "the budget did not bind", the artifact section 4.2 documents.
#
# THIS PROBE MUST PRINT result.error. The previous version printed only reasoning_tokens,
# content_tokens and finish_reason, which cannot distinguish "the model did not think" from "the
# request was rejected": generate() catches every exception and stores it on result.error rather than
# raising. A 404 from a doubled /v1 path therefore read as "the reasoning split is wrong" and sent this
# project chasing parser names. Whatever fails here is now named.
echo
echo "=== PROBE: one question through our own client ==="
"$PY" - <<PY
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc
r = rc.generate("http://127.0.0.1:${PORT}", "What is 2+2? Think briefly then answer.",
                max_tokens=512, temperature=0.0, answer_cap=40000,
                want_logprobs=False, timeout=600, model_alias="$MODEL")
d = r.to_dict()
rea, ans = d.get("reasoning_tokens") or 0, d.get("content_tokens") or 0
print(f"  reasoning_tokens={rea}  content_tokens={ans}  finish={d.get('finish_reason')}")
print(f"  ERROR FIELD: {d.get('error')!r}")
print(f"  reasoning head: {(d.get('reasoning') or '')[:100]!r}")
print(f"  content head:   {(d.get('content') or '')[:100]!r}")
if d.get("error"):
    print("  !!! the request itself failed; the reason is above, not the parser.")
    raise SystemExit(10)
if rea == 0:
    print("  !!! reasoning channel EMPTY but no error: the parser or the model's thinking default.")
    raise SystemExit(10)
print("  split OK")
PY
if [ $? -ne 0 ]; then echo "!!! probe failed"; kill "$SERVER_PID"; exit 10; fi

run_arm() {
    local dataset="$1" out="$2"
    echo
    echo "##### ARM: $dataset -> $out #####"
    "$PY" -u scripts/run_experiment.py \
        --mode sc --model qwen3-4b --dataset "$dataset" \
        --budget 2048 --samples 4 --limit 60 \
        --seed 5539 --temperature 0.6 \
        --answer-cap 40000 --max-tokens 16384 \
        --concurrency 12 \
        --server-url "http://127.0.0.1:${PORT}" \
        --server-model "$MODEL" \
        --output "$out"
    echo "  arm exit=$?"
}

STAMP=$(date +%Y%m%d-%H%M%S)
# AIME first: it is the out-of-sample test and the expensive one, so it gets the guaranteed slot. If
# the walltime runs out, the arm that matters is the one that finished.
run_arm aime_combined "results/osc-${STAMP}-sc-aime60"
run_arm math500 "results/osc-${STAMP}-sc-math500-60q"

echo
echo "=== POST-CHECK: is each arm a measurement at all? ==="
"$PY" - <<PY
import json, glob
for gp in sorted(glob.glob("results/osc-${STAMP}-sc-*/generations.jsonl")):
    rows = [json.loads(l) for l in open(gp, encoding="utf-8") if l.strip()]
    if not rows:
        print(f"  {gp}: NO RECORDS"); continue
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    n_q = len({str(r.get("id")) for r in rows})
    capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
    ok = sum(1 for r in rows if r.get("correct"))
    print(f"  {gp.split('/')[1]}: {len(rows)} traces, {n_q} questions, acc {ok/len(rows):.1%}, "
          f"reasoning mean {rea/len(rows):,.0f}, answer_cap {capped}/{len(rows)}")
    if rea == 0:
        print("  !!! reasoning ZERO -- not a measurement")
PY

kill "$SERVER_PID" 2>/dev/null
wait "$SERVER_PID" 2>/dev/null
echo "=== DONE ==="

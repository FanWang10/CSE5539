#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J arm
#SBATCH -o arm_%j.out
#SBATCH -e arm_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:55:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# ONE ARM, ONE JOB, parameterised by environment. Submit with:
#
#   sbatch --export=ALL,DATASET=aime_combined,LIMIT=60 scripts/osc/job_arm.sh
#   sbatch --export=ALL,DATASET=math500,LIMIT=60      scripts/osc/job_arm.sh
#
# WHY SPLIT. The debug partition caps at ONE HOUR (scontrol show partition debug: MaxTime=01:00:00) but
# has the same H100s and roughly a twentieth of the queue. Measured on this partition: the 30-question
# two-arm job completed in 26 minutes, AIME taking ~19 of them. So 60 questions is ~38 minutes for AIME
# and ~10 for MATH500 -- each fits an hour alone, together they do not. Splitting also means a failure in
# one arm costs one arm rather than both.
#
# WHY NOT WAIT FOR THE gpu PARTITION: a 2-hour request there has been pending through repeated checks
# while ~388 jobs queue ahead of it, and its estimate moved between 10-29 and 11-03 without our job
# changing at all.

set -u
export DATASET="${DATASET:?give DATASET=aime_combined or math500}"
export LIMIT="${LIMIT:-60}"

cd "$HOME/CSE5539" || { echo "repo missing"; exit 1; }

module load vllm/0.23.0 2>&1 | tail -1
export PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++
# Measured requirements, both discovered by failure:
#   sampler off  -> without it flashinfer JIT-compiles and nvcc rejects the Intel host compiler
#   V2 runner off -> without it thinking_token_budget is logged as unsupported and silently ignored
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0
export HF_HOME="$HOME/hf"
export FLASHINFER_WORKSPACE_BASE="$HOME/.cache/flashinfer"
mkdir -p "$HF_HOME" "$FLASHINFER_WORKSPACE_BASE"

PY=/apps/vllm/0.23.0/.venv/bin/python3
VLLM=/apps/vllm/0.23.0/.venv/bin/vllm
PORT=8000
MODEL=Qwen/Qwen3-4B

echo "dataset=$DATASET  limit=$LIMIT  budget=2048  concurrency=12"
echo "=== starting vLLM ==="
"$VLLM" serve "$MODEL" --host 127.0.0.1 --port "$PORT" \
    --max-model-len 40960 --gpu-memory-utilization 0.90 \
    --reasoning-parser qwen3 \
    > "vllm.arm.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0
for i in $(seq 1 60); do
    kill -0 "$PID" 2>/dev/null || { echo "!!! server died"; tail -25 "vllm.arm.${SLURM_JOB_ID}.log"; exit 7; }
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "up after $((i*10))s"; break; fi
    sleep 10
done
[ "$UP" -eq 1 ] || { echo "!!! never up"; tail -25 "vllm.arm.${SLURM_JOB_ID}.log"; exit 7; }

echo
echo "=== PROBE (prints the error field) ==="
"$PY" - <<PY
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc
r = rc.generate("http://127.0.0.1:${PORT}", "What is 2+2? Think briefly then answer.",
                max_tokens=512, temperature=0.0, answer_cap=40000,
                want_logprobs=False, timeout=600, model_alias="$MODEL")
d = r.to_dict()
print(f"  reasoning_tokens={d.get('reasoning_tokens')} content_tokens={d.get('content_tokens')} "
      f"finish={d.get('finish_reason')}")
print(f"  ERROR FIELD: {d.get('error')!r}")
if d.get("error") or not (d.get("reasoning_tokens") or 0):
    raise SystemExit(10)
print("  split OK")
PY
[ $? -eq 0 ] || { echo "!!! probe failed"; kill "$PID"; exit 10; }

STAMP=$(date +%Y%m%d-%H%M%S)
SHORT=$([ "$DATASET" = "aime_combined" ] && echo aime || echo math500)
OUT="results/osc-${STAMP}-sc-${SHORT}-n${LIMIT}"
echo
echo "##### ARM $DATASET limit=$LIMIT -> $OUT #####"
"$PY" -u scripts/run_experiment.py \
    --mode sc --model qwen3-4b --dataset "$DATASET" \
    --budget 2048 --samples 4 --limit "$LIMIT" \
    --seed 5539 --temperature 0.6 \
    --answer-cap 40000 --max-tokens 16384 \
    --concurrency 12 \
    --server-url "http://127.0.0.1:${PORT}" \
    --server-model "$MODEL" \
    --output "$OUT"
echo "  exit=$?"

echo
echo "=== POST-CHECK ==="
"$PY" - <<PY
import glob, json
for gp in sorted(glob.glob("results/osc-${STAMP}-sc-*/generations.jsonl")):
    rows = [json.loads(l) for l in open(gp, encoding="utf-8") if l.strip()]
    if not rows:
        print(f"  {gp}: NO RECORDS"); continue
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    ok = sum(1 for r in rows if r.get("correct"))
    nq = len({str(r.get("id")) for r in rows})
    capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
    print(f"  {gp.split('/')[1]}: {len(rows)} traces, {nq} q, acc {ok/len(rows):.1%}, "
          f"reasoning mean {rea/len(rows):,.0f}, cap {capped}/{len(rows)}")
PY

kill "$PID" 2>/dev/null
wait "$PID" 2>/dev/null
echo "=== DONE ==="

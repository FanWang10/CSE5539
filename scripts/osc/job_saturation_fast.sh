#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J sat-30q-fast
#SBATCH -o fast_%j.out
#SBATCH -e fast_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=gpu
#SBATCH --time=00:50:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# A FIRST LOOK, deliberately smaller than the real arm, because the queue rewards short requests.
#
# MEASURED: a 40-minute capability job started within about two and a half hours. A 2-hour request was
# estimated 21 hours out, and re-submitting it -- even as a 1-HOUR request -- pushed the estimate to 41
# hours, because Slurm's estimate is driven by AGE priority and a new job starts behind everything that
# already waited. Shorter is not automatically sooner for a NEW job, but SHORT REQUESTS BACKFILL into
# gaps that a long one cannot use, which is what made the 40-minute job run on the day it was submitted.
#
# So this job asks for 50 minutes and 30 questions instead of 120 minutes and 60. It is a FIRST LOOK at
# the saturation mechanism's out-of-sample test, not the final measurement: 30 AIME questions at 4
# samples is 120 traces, enough to compare per-question success dispersion against MATH500, but with a
# wider interval than the 60-question job still queued for 2026-10-31.
#
# Both benchmarks get the same 30 questions so the comparison stays symmetric.

set -u
cd "$HOME/CSE5539" || { echo "repo missing"; exit 1; }

module load vllm/0.23.0 2>&1 | tail -1
export PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++
# Both required, both measured: the sampler flag is what actually fixed startup (pinning GCC alone was
# not enough), and the V2-runner flag is what makes thinking_token_budget bind instead of being logged
# and ignored.
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0
export HF_HOME="$HOME/hf"
export FLASHINFER_WORKSPACE_BASE="$HOME/.cache/flashinfer"
mkdir -p "$HF_HOME" "$FLASHINFER_WORKSPACE_BASE"

PY=/apps/vllm/0.23.0/.venv/bin/python3
VLLM=/apps/vllm/0.23.0/.venv/bin/vllm
PORT=8000
MODEL=Qwen/Qwen3-4B
LIMIT=30

echo "=== starting vLLM ==="
"$VLLM" serve "$MODEL" --host 127.0.0.1 --port "$PORT" \
    --max-model-len 40960 --gpu-memory-utilization 0.90 \
    --reasoning-parser qwen3 \
    > "vllm.fast.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0
for i in $(seq 1 60); do
    kill -0 "$PID" 2>/dev/null || { echo "!!! server died"; tail -25 "vllm.fast.${SLURM_JOB_ID}.log"; exit 7; }
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "up after $((i*10))s"; break; fi
    sleep 10
done
[ "$UP" -eq 1 ] || { echo "!!! never up"; tail -25 "vllm.fast.${SLURM_JOB_ID}.log"; exit 7; }

echo
echo "=== PROBE (prints the error field; that is the whole point) ==="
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
if d.get("error"):
    raise SystemExit(10)
if not (d.get("reasoning_tokens") or 0):
    print("  reasoning EMPTY with no error -> parser or thinking default")
    raise SystemExit(10)
print("  split OK")
PY
[ $? -eq 0 ] || { echo "!!! probe failed"; kill "$PID"; exit 10; }

STAMP=$(date +%Y%m%d-%H%M%S)
for ds in aime_combined math500; do
    short=$([ "$ds" = "aime_combined" ] && echo aime30 || echo math500-30q)
    echo
    echo "##### ARM $ds (limit $LIMIT) #####"
    "$PY" -u scripts/run_experiment.py \
        --mode sc --model qwen3-4b --dataset "$ds" \
        --budget 2048 --samples 4 --limit "$LIMIT" \
        --seed 5539 --temperature 0.6 \
        --answer-cap 40000 --max-tokens 16384 \
        --concurrency 12 \
        --server-url "http://127.0.0.1:${PORT}" \
        --server-model "$MODEL" \
        --output "results/osc-${STAMP}-sc-${short}"
    echo "  exit=$?"
done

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

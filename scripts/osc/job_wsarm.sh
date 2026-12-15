#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J wsarm
#SBATCH -o wsarm_%j.out
#SBATCH -e wsarm_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:50:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# One weight-space arm, driven through reasoning_client.generate() instead of run_experiment.py, because that is
# the path the in-job probe proves works against this server. See scripts/ws_arm.py for why.
#
#   sbatch --export=ALL,WHICH=base   scripts/osc/job_wsarm.sh
#   sbatch --export=ALL,WHICH=edited scripts/osc/job_wsarm.sh
set -u
cd "$HOME/CSE5539" || exit 1
PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
export VLLM_USE_V2_MODEL_RUNNER=0 VLLM_USE_FLASHINFER_SAMPLER=0
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/gcc
export HF_HOME="$HOME/.cache/huggingface"

WHICH="${WHICH:?give WHICH=base or WHICH=edited}"
case "$WHICH" in
    base)   MODEL="Qwen/Qwen3.5-0.8B" ;;
    edited) MODEL="RikiyaT/Qwen3.5-0.8B-weight-space-programming" ;;
    *) echo "WHICH must be base or edited"; exit 2 ;;
esac
PORT=$((8500 + RANDOM % 90))
MAXTOK="${MAXTOK:-8192}"

echo "=== WHICH=$WHICH MODEL=$MODEL MAXTOK=$MAXTOK ==="
hostname

echo "=== vLLM ==="
python -m vllm.entrypoints.openai.api_server \
    --model "$MODEL" --served-model-name "$MODEL" \
    --port "$PORT" --max-model-len 32768 \
    --reasoning-parser qwen3 --gpu-memory-utilization 0.90 \
    > "vllm.wsarm.${WHICH}.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0; start=$(date +%s)
while [ $(( $(date +%s) - start )) -lt 2400 ]; do
    kill -0 "$PID" 2>/dev/null || { echo "  server died"; break; }
    curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1 && { UP=1; break; }
    sleep 10
done
if [ "$UP" -ne 1 ]; then
    echo "  FAILED TO START -- last 20 log lines:"
    tail -20 "vllm.wsarm.${WHICH}.${SLURM_JOB_ID}.log"
    kill "$PID" 2>/dev/null
    exit 1
fi
echo "  up after $(( $(date +%s) - start ))s"

echo "=== single-request sanity check before the arm ==="
python - <<PY
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc
r = rc.generate("http://127.0.0.1:${PORT}", "What is 17*23?", max_tokens=256,
                temperature=0.0, answer_cap=40000, want_logprobs=False, timeout=600,
                model_alias="$MODEL").to_dict()
print(f"  err={r.get('error')!r} reason={r.get('reasoning_tokens')} content={r.get('content_tokens')}")
if r.get("error"):
    raise SystemExit(12)
PY
if [ $? -ne 0 ]; then
    echo "  sanity check failed; not running 120 questions against a broken path"
    kill "$PID" 2>/dev/null
    exit 12
fi

echo "=== ARM ==="
python -u scripts/ws_arm.py --which "$WHICH" --server-url "http://127.0.0.1:${PORT}" \
    --limit "${LIMIT:-120}" --max-tokens "$MAXTOK" --concurrency "${CONC:-8}"
RC=$?
echo "  ws_arm exit: $RC"

kill "$PID" 2>/dev/null
exit "$RC"

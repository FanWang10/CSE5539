#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J wsprobe
#SBATCH -o wsprobe_%j.out
#SBATCH -e wsprobe_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:50:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# PROBE: can vLLM serve Qwen3.5-0.8B and the weight-edited variant, and do their traces expose the two
# channels?
#
# WHY THIS MATTERS TO US. Takehi et al. (2026) edit 0.016% of Qwen3.5-0.8B's weights to remove a "thinking
# loop", reporting MATH-500 7.9% -> 48.1% and the share of answers hitting the 32,768-token limit falling from
# 93.0% to 33.1%. That is a DIFFERENT intervention from the thinking-channel caps this project studies: a cap
# forces the model to stop while it still wants to reason, whereas the edit removes the desire. Our theory
# predicts the difference is visible in the channels -- a cap should inflate the answer channel (we measured
# lambda up to 61.5), while removing the loop should leave lambda near its unbudgeted value.
#
# So this is a testable prediction about someone else's released artefact. The probe checks only feasibility:
# does vLLM accept the architecture, and does the server return reasoning and answer tokens separately?
set -u
cd "$HOME/CSE5539" || exit 1

PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
export VLLM_USE_V2_MODEL_RUNNER=0
export VLLM_USE_FLASHINFER_SAMPLER=0
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/gcc
export HF_HOME="$HOME/.cache/huggingface"

MODEL="${MODEL:-Qwen/Qwen3.5-0.8B}"
PORT=8399

echo "=== host ==="
hostname; nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -1

echo
echo "=== trying to serve: $MODEL ==="
python -m vllm.entrypoints.openai.api_server \
    --model "$MODEL" --served-model-name probe \
    --port "$PORT" --max-model-len 32768 \
    --gpu-memory-utilization 0.90 \
    > "vllm_probe_${SLURM_JOB_ID}.log" 2>&1 &
SERVER_PID=$!

echo "  server pid: $SERVER_PID"
start=$(date +%s)
ok=0
while [ $(( $(date +%s) - start )) -lt 1800 ]; do
    if ! kill -0 "$SERVER_PID" 2>/dev/null; then
        echo "  SERVER DIED after $(( $(date +%s) - start ))s"
        break
    fi
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
        ok=1
        echo "  up after $(( $(date +%s) - start ))s"
        break
    fi
    sleep 10
done

if [ "$ok" -ne 1 ]; then
    echo
    echo "=== FAILED TO START. Last 40 lines of the server log: ==="
    tail -40 "vllm_probe_${SLURM_JOB_ID}.log"
    echo
    echo "=== and any architecture complaint: ==="
    grep -iE "architect|unsupported|not supported|ValueError|KeyError|does not support" \
        "vllm_probe_${SLURM_JOB_ID}.log" | head -10
    kill "$SERVER_PID" 2>/dev/null
    exit 1
fi

echo
echo "=== the architecture vLLM resolved ==="
grep -iE "architecture|qwen3" "vllm_probe_${SLURM_JOB_ID}.log" | head -5

echo
echo "=== one request: does the response split reasoning from answer? ==="
python - <<'PY'
import json, urllib.request
body = {
    "model": "probe",
    "messages": [{"role": "user",
                  "content": "Convert the point (0,3) to polar coordinates (r,theta) with r>0. Show your work."}],
    "max_tokens": 2048, "temperature": 0.6,
}
req = urllib.request.Request("http://127.0.0.1:8399/v1/chat/completions",
                             data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
try:
    with urllib.request.urlopen(req, timeout=900) as r:
        d = json.loads(r.read())
    msg = d["choices"][0]["message"]
    print(f"  finish_reason: {d['choices'][0].get('finish_reason')}")
    print(f"  usage: {d.get('usage')}")
    print(f"  message keys: {sorted(msg.keys())}")
    for k in ("reasoning", "reasoning_content", "content"):
        v = msg.get(k)
        if v:
            print(f"  {k}: {len(v)} chars")
    print("  SPLIT AVAILABLE" if (msg.get("reasoning") or msg.get("reasoning_content")) and msg.get("content")
          else "  SPLIT NOT AVAILABLE IN THIS RESPONSE SHAPE")
except Exception as e:
    print(f"  REQUEST FAILED: {type(e).__name__}: {e}")
PY

echo
echo "=== throughput on a short prompt (is this model fast enough to matter?) ==="
python - <<'PY'
import json, time, urllib.request
body = {"model": "probe", "messages": [{"role": "user", "content": "What is 12*7? Think briefly."}],
        "max_tokens": 512, "temperature": 0.6}
req = urllib.request.Request("http://127.0.0.1:8399/v1/chat/completions",
                             data=json.dumps(body).encode(),
                             headers={"Content-Type": "application/json"})
t0 = time.time()
try:
    with urllib.request.urlopen(req, timeout=600) as r:
        d = json.loads(r.read())
    dt = time.time() - t0
    n = d.get("usage", {}).get("completion_tokens") or 0
    print(f"  {n} tokens in {dt:.1f}s = {n / dt:.1f} tok/s")
except Exception as e:
    print(f"  FAILED: {type(e).__name__}: {e}")
PY

kill "$SERVER_PID" 2>/dev/null
echo
echo "=== probe done ==="

#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=serve-probe
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-node=1
#SBATCH --time=00:30:00
#SBATCH --output=serve-probe.%j.log

# WHAT THIS IS FOR: to prove, on one question, that the whole path works on OSC before an arm runs.
#
#   vLLM serves a reasoning model  ->  it reports reasoning in "reasoning_content"
#   our client splits on reasoning_content  ->  the two channel token counts come out non-zero
#
# If the reasoning split is wrong, EVERY downstream measurement is wrong in the way this project's
# relocation section documents: the reasoning channel would read zero and the answer channel would
# absorb it, which looks exactly like "the budget did not bind". So this is checked before any arm.
#
#   submit:  sbatch job_serve_probe.sh
#   read:    cat serve-probe.<jobid>.log
#
# ---------------------------------- CONFIGURE ---------------------------------
MODEL="${MODEL:-Qwen/Qwen3-4B}"          # NOT VERIFIED: confirm the HF id is reachable first
MAX_LEN="${MAX_LEN:-32768}"              # our AIME traces reached 16,328 tokens, so 32K is the floor
PORT="${PORT:-8000}"
# Where the model cache lives. Project storage, NOT $TMPDIR -- scratch is wiped at job end.
export HF_HOME="/users/PAS3526/${USER}/hf"
mkdir -p "$HF_HOME"
# ------------------------------------------------------------------------------

set -x
cd "$HOME/CSE5539" 2>/dev/null || { echo "repo not found at $HOME/CSE5539 -- clone it first"; exit 1; }

module load cuda 2>&1 | tail -2
# NOT VERIFIED: the module name. If `module avail | grep vllm` shows something else, use that.
module load vllm 2>&1 | tail -2 || echo "module load vllm failed; falling back to whatever vllm is on PATH"
which vllm || { echo "vllm not on PATH; see the environment check job"; exit 2; }

echo "=== starting vLLM for $MODEL on port $PORT ==="
vllm serve "$MODEL" \
    --host 127.0.0.1 --port "$PORT" \
    --max-model-len "$MAX_LEN" \
    --gpu-memory-utilization 0.90 \
    --enable-reasoning \
    --reasoning-parser deepseek_r1 \
    > "vllm.${SLURM_JOB_ID}.log" 2>&1 &
VLLM_PID=$!
echo "vllm pid=$VLLM_PID"

# BOUNDED wait that FAILS LOUDLY. The RTX 5090 once stayed up while generating at 0.5 tok/s and
# answered /health throughout, so an unbounded wait hides a broken server behind the walltime limit.
UP=0
for i in $(seq 1 120); do
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "server up after $((i*10))s"; break; fi
    sleep 10
done
if [ "$UP" -ne 1 ]; then
    echo "!!! SERVER NEVER CAME UP -- last 60 lines of its log:"
    tail -60 "vllm.${SLURM_JOB_ID}.log"
    kill $VLLM_PID 2>/dev/null
    exit 7
fi

curl -s "http://127.0.0.1:${PORT}/v1/models" | head -c 600; echo

echo
echo "=== ONE QUESTION THROUGH OUR OWN CLIENT ==="
python3 - <<PY
import json, sys, urllib.request
sys.path.insert(0, "scripts")
import reasoning_client as rc

BASE = "http://127.0.0.1:${PORT}"
print("client base:", BASE)

# The cheapest possible call: one short prompt. We are testing the SPLIT, not the accuracy.
q = "What is 2 + 2? Think briefly, then answer."
try:
    r = rc.generate(BASE, q, max_tokens=512, temperature=0.0,
                    answer_cap=40000, want_logprobs=False, timeout=300,
                    model_alias="${MODEL}")
except Exception as exc:
    print("GENERATION FAILED:", type(exc).__name__, exc)
    raise SystemExit(9)

d = r.to_dict()
rea, ans = d.get("reasoning_tokens") or 0, d.get("content_tokens") or 0
print(json.dumps({k: d.get(k) for k in
                  ("reasoning_tokens", "content_tokens", "completion_tokens",
                   "finish_reason", "prediction", "correct")}, indent=2))
print(f"reasoning text length: {len(d.get('reasoning') or '')}")
print(f"answer text length:    {len(d.get('content') or '')}")

print()
print("=== THE VERDICT THAT MATTERS ===")
if rea == 0:
    print("reasoning_tokens == 0. EITHER the model did not think, OR the reasoning split is broken")
    print("and every downstream channel measurement is invalid. Check --reasoning-parser in the")
    print("vllm command above against what this model actually emits.")
    raise SystemExit(10)
if ans == 0:
    print("content_tokens == 0: the answer channel is empty, so parsing/grading will fail.")
    raise SystemExit(11)
print(f"OK: both channels populated (reasoning {rea}, answer {ans}).")
print("The path works. The next job can run an arm.")
PY

STATUS=$?
echo
echo "=== cleanup ==="
kill $VLLM_PID 2>/dev/null
wait $VLLM_PID 2>/dev/null
echo "probe exit status: $STATUS"
exit $STATUS

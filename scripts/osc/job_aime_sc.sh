#!/bin/bash
#SBATCH --account=PAS3526
#SBATCH --job-name=aime-sc-4b
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-node=1
#SBATCH --time=03:00:00
#SBATCH --output=aime-sc-4b.%j.log

# THE ARM THIS RUNS. Qwen3-4B, AIME combined, self-consistency at 4 samples per question, unbudgeted.
# It is the saturation mechanism's ONLY out-of-sample test (docs/findings/saturation_mechanism.md):
# the mechanism says per-question allocation can only help where a question's success probability is
# not already 0 or 1, and MATH500 turned out to be nearly all-or-nothing (109/120). AIME must be LESS
# saturated for the mechanism to survive.
#
# WHY IT IS AN OSC JOB AND NOT A LOCAL ONE: measured from the run directory timestamps, the same arm
# got 97/480 traces in 2863 minutes = 47.7 hours -- 29.5 minutes per trace at an effective 6.6 tok/s,
# because AIME traces average 10,562 tokens, 22 hit the 16K cap, and the local card thrashes a 16K
# context. Extrapolated that is 236 hours = 9.8 days on the RX 6700 XT.
#
# AND IT IS NOT JUST A BIGGER GPU. Our runner issues ONE request at a time (no ThreadPool, no asyncio;
# it loops for sample then for row), so vLLM cannot batch across questions. On an H100 at a plausible
# 40 tok/s the 480 traces are still about 35 hours SEQUENTIAL. The lever is client concurrency: with
# 8-16 requests in flight this becomes a 2-4 hour job on ONE GPU. See scripts/parallel_eval.py.
#
# PROTOCOL, matched to the existing AIME arms in this repository so the numbers are comparable:
#   dataset aime_combined (120 questions), seed 5539, answer_cap 40000, temperature 0.6
#   budget 2048 for the thinking channel, which is what the existing AIME arms used.
#
# NOTE ON THE BUDGET: the external vLLM server has no server-side thinking-budget flag, so `--budget
# 2048` is RECORDED BUT NOT ENFORCED. For THIS arm that is harmless and worth stating: the arm is
# unbudgeted by design, and 2048 was only ever the cap that kept local traces tractable. The arm's
# measurement does not depend on the cap. Do NOT use this template for a budget COMPARISON.
#
#   submit:  sbatch job_aime_sc.sh
#   watch:   squeue -u $USER ; tail -f aime-sc-4b.<jobid>.log

# ---------------------------------- CONFIGURE ---------------------------------
MODEL="${MODEL:-Qwen/Qwen3-4B}"        # NOT VERIFIED: confirm reachable in the check job
MAX_LEN="${MAX_LEN:-32768}"
PORT="${PORT:-8000}"
export HF_HOME="/users/PAS3526/${USER}/hf"
mkdir -p "$HF_HOME"
# ------------------------------------------------------------------------------

set -x
cd "$HOME/CSE5539" || { echo "repo not found at $HOME/CSE5539"; exit 1; }
module load cuda 2>&1 | tail -2
module load vllm 2>&1 | tail -2

echo "=== starting vLLM for $MODEL ==="
vllm serve "$MODEL" \
    --host 127.0.0.1 --port "$PORT" \
    --max-model-len "$MAX_LEN" \
    --gpu-memory-utilization 0.90 \
    --enable-reasoning \
    --reasoning-parser deepseek_r1 \
    > "vllm.${SLURM_JOB_ID}.log" 2>&1 &
VLLM_PID=$!

UP=0
for i in $(seq 1 120); do
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "server up after $((i*10))s"; break; fi
    sleep 10
done
if [ "$UP" -ne 1 ]; then
    echo "!!! SERVER NEVER CAME UP -- last 60 lines:"; tail -60 "vllm.${SLURM_JOB_ID}.log"
    kill $VLLM_PID 2>/dev/null; exit 7
fi

# The split is proven in job_serve_probe.sh before this runs. If that probe was skipped, this arm can
# still silently produce zero reasoning tokens, so the count is checked again here on the result.
OUT="results/osc-aime-sc-qwen3-4b-$(date +%Y%m%d-%H%M%S)"
echo "=== running the arm -> $OUT ==="
python3 -u scripts/run_experiment.py \
    --mode sc \
    --model qwen3-4b \
    --dataset aime_combined \
    --budget 2048 --samples 4 --limit 0 \
    --seed 5539 --temperature 0.6 \
    --answer-cap 40000 --max-tokens 16384 \
    --server-url "http://127.0.0.1:${PORT}" \
    --output "$OUT"
ARM_STATUS=$?

echo "=== post-check: did the arm measure what it claims? ==="
python3 - "$OUT" <<'PY'
import json, sys
from pathlib import Path

folder = Path(sys.argv[1])
gp = folder / "generations.jsonl"
if not gp.exists():
    print("NO RECORDS WRITTEN -- the arm failed before producing anything. Exit status above.")
    raise SystemExit(20)

rows = [json.loads(l) for l in gp.read_text(encoding="utf-8").splitlines() if l.strip()]
n_q = len({str(r.get("id")) for r in rows})
tot_rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
print(f"records {len(rows)}  questions {n_q}  {folder.name}")

# The failure this catches: if the reasoning parser is wrong, reasoning totals zero and the answer
# channel absorbs everything -- which reads as "the budget did not bind" rather than as a bug.
if tot_rea == 0:
    print("!!! reasoning_tokens sums to ZERO across the whole arm.")
    print("!!! Either the model did not think or --reasoning-parser is wrong. Do not analyse this arm.")
    raise SystemExit(21)
print(f"reasoning tokens total {tot_rea:,}  (mean {tot_rea/len(rows):,.0f} per trace)")

if capped:
    print(f"WARNING: answer cap fired on {capped}/{len(rows)} traces "
          f"({capped/len(rows):.0%}). Per this project's rule an arm whose cap-fire rate is not "
          f"comparable is not a measurement -- check the rate against the local AIME arms before use.")
else:
    print("answer cap did not fire: the two-channel measurement is well defined.")
PY
CHECK_STATUS=$?

kill $VLLM_PID 2>/dev/null; wait $VLLM_PID 2>/dev/null
echo "arm status=$ARM_STATUS  check status=$CHECK_STATUS  output=$OUT"
exit $(( ARM_STATUS != 0 ? ARM_STATUS : CHECK_STATUS ))

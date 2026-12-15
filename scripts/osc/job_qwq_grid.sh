#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J qwq
#SBATCH -o qwq_%j.out
#SBATCH -e qwq_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:55:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# ONE BUDGET OF THE QwQ-32B GRID, one job, parameterised by environment:
#
#   sbatch --export=ALL,BUDGET=128  scripts/osc/job_qwq_grid.sh
#   sbatch --export=ALL,BUDGET=-1   scripts/osc/job_qwq_grid.sh      # unbudgeted
#
# WHY THIS GRID EXISTS. The paper's section 7 states that the 25.8-point cross-scale inversion on
# QwQ-32B -- the claim that a large model tolerates a tight budget far worse than a small one -- rests
# on ONE budget point. The existing local arm is a `fixed` run at budgets 128..4096 that was killed
# partway: 170 of 720 traces, no summary. So the inversion is currently a single measurement.
#
# WHY ONE BUDGET PER JOB, ON debug. That partition caps at ONE HOUR. A 32B model needs ~8 minutes just to
# load, so two budgets in one slot risks losing the second; and every budget is an independent arm, so
# splitting loses nothing. The whole grid is run on vLLM here rather than mixing engines, so the curve is
# self-consistent -- the cross-engine hazard this project documents would otherwise confound exactly the
# comparison the grid exists to make.
#
# WHY ONE H100 IS ENOUGH: QwQ-32B in bf16 is ~61 GiB and the card is 93.5 GiB (measured, job 15696950).

set -u
export BUDGET="${BUDGET:?-give BUDGET=128 or 256 ... or -1 for unbudgeted}"

# QUESTIONS PER ARM, as an explicit parameter with the value every published arm here uses.
#
# `--limit 0` means ALL questions, and MATH500 has 500. That default cost two runs in one session. In a
# walltime-capped batch job the failure is worse than wasted time: records are written in question order,
# so a job killed at N covers questions 1..N, and two budgets killed at different N are measured on
# DIFFERENT question sets -- which is precisely the confound a budget curve cannot survive.
#
# It was also lost once in a way worth recording: the fix was applied to the copy ON THE CLUSTER with sed,
# and then a fresh `tar` upload of scripts/ silently restored the broken local version. Parameters belong
# in the file, not in a one-off edit to one machine's copy.
export LIMIT="${LIMIT:-120}"
cd "$HOME/CSE5539" || { echo "repo missing"; exit 1; }

module load vllm/0.23.0 2>&1 | tail -1
export PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/g++
# Both measured requirements: without the sampler flag flashinfer's JIT dies on the Intel host compiler,
# and without V2-runner-off vLLM logs thinking_token_budget as unsupported and ignores it.
export VLLM_USE_FLASHINFER_SAMPLER=0
export VLLM_USE_V2_MODEL_RUNNER=0
export HF_HOME="$HOME/hf"
export FLASHINFER_WORKSPACE_BASE="$HOME/.cache/flashinfer"
mkdir -p "$HF_HOME" "$FLASHINFER_WORKSPACE_BASE"

PY=/apps/vllm/0.23.0/.venv/bin/python3
VLLM=/apps/vllm/0.23.0/.venv/bin/vllm
PORT=8000
MODEL=Qwen/QwQ-32B
MAXLEN=32768

echo "budget=$BUDGET  model=$MODEL  maxlen=$MAXLEN"
echo "=== starting vLLM (a 32B model takes several minutes to load) ==="
"$VLLM" serve "$MODEL" --host 127.0.0.1 --port "$PORT" \
    --max-model-len "$MAXLEN" --gpu-memory-utilization 0.92 \
    --reasoning-parser deepseek_r1 \
    > "vllm.qwq.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!
UP=0
for i in $(seq 1 90); do
    kill -0 "$PID" 2>/dev/null || { echo "!!! server died"; tail -30 "vllm.qwq.${SLURM_JOB_ID}.log"; exit 7; }
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then UP=1; echo "up after $((i*10))s"; break; fi
    sleep 10
done
[ "$UP" -eq 1 ] || { echo "!!! never up"; tail -30 "vllm.qwq.${SLURM_JOB_ID}.log"; exit 7; }

echo
echo "=== PROBE (prints the error field, which is the only way to tell a 404 from a parser fault) ==="
"$PY" - <<PY
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc
r = rc.generate("http://127.0.0.1:${PORT}", "What is 2+2? Think briefly then answer.",
                max_tokens=512, temperature=0.0, answer_cap=40000,
                want_logprobs=False, timeout=900, model_alias="$MODEL")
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
if [ "$BUDGET" = "-1" ]; then
    LABEL="unbudgeted"; MODE=greedy; BUDGETS="1024,2048,4096"
else
    LABEL="b${BUDGET}"; MODE=fixed; BUDGETS="$BUDGET"
fi
OUT="results/osc-qwq-${STAMP}-${LABEL}"
echo
echo "##### QwQ math500 mode=$MODE budgets=$BUDGETS -> $OUT #####"
"$PY" -u scripts/run_experiment.py \
    --mode "$MODE" --model qwq-32b --dataset math500 \
    --budgets "$BUDGETS" --limit "$LIMIT" \
    --seed 7781 --temperature 0.6 \
    --answer-cap 40000 --max-tokens 16384 \
    --concurrency 8 \
    --server-url "http://127.0.0.1:${PORT}" \
    --server-model "$MODEL" \
    --output "$OUT"
echo "  exit=$?"

echo
echo "=== POST-CHECK ==="
"$PY" - <<PY
import glob, json
for gp in sorted(glob.glob("results/osc-qwq-${STAMP}-*/generations.jsonl")):
    rows = [json.loads(l) for l in open(gp, encoding="utf-8") if l.strip()]
    if not rows:
        print(f"  {gp}: NO RECORDS"); continue
    rea = sum(r.get("reasoning_tokens") or 0 for r in rows)
    ok = sum(1 for r in rows if r.get("correct"))
    nq = len({str(r.get("id")) for r in rows})
    capped = sum(1 for r in rows if r.get("truncated_by_answer_cap"))
    print(f"  {gp.split('/')[1]}: {len(rows)} traces, {nq} q, acc {ok/len(rows):.1%}, "
          f"reasoning mean {rea/len(rows):,.0f}, cap {capped}/{len(rows)}")
    if rea == 0:
        print("  !!! reasoning ZERO -- not a measurement")
PY

kill "$PID" 2>/dev/null
wait "$PID" 2>/dev/null
echo "=== DONE ==="

#!/bin/bash
#SBATCH -A PAS3526
#SBATCH -J wsruns
#SBATCH -o wsruns_%j.out
#SBATCH -e wsruns_%j.err
#SBATCH --cluster=cardinal
#SBATCH --partition=debug
#SBATCH --time=00:55:00
#SBATCH --nodes=1
#SBATCH --ntasks-per-node=1
#SBATCH --cpus-per-task=8
#SBATCH --gpus-per-task=1

# Does removing a reasoning loop in WEIGHT SPACE leave the cost removed, where capping only moves it?
#
# THE COMPARISON. Takehi et al. (2026) subtract a loop direction from 131,072 of Qwen3.5-0.8B's 0.8 billion
# weights and report MATH-500 7.9% -> 48.1% with the share of answers hitting the 32,768-token limit falling
# from 93.0% to 33.1%. That intervention REMOVES the loop; a thinking-channel cap SUPPRESSES it. This project
# measured the second: the work relocates into the answer channel (lambda 21.5-61.5) and a reasoning-token
# saving overstates the cost saving by up to 15.4x. If relocation is caused by suppression rather than by
# overthinking, the edited model should show a LOW lambda near its unbudgeted value.
#
# WHAT THIS MEASURES: accuracy (a reproduction check), mean reasoning and answer tokens SEPARATELY -- the pair
# nobody reports -- lambda, and the share of traces that hit the cap.
#
#   sbatch --export=ALL,WHICH=base    scripts/osc/job_wsrun.sh
#   sbatch --export=ALL,WHICH=edited  scripts/osc/job_wsrun.sh
set -u
cd "$HOME/CSE5539" || exit 1

PATH="/apps/vllm/0.23.0/.venv/bin:$PATH"
export PATH
export VLLM_USE_V2_MODEL_RUNNER=0
export VLLM_USE_FLASHINFER_SAMPLER=0
export CC=/usr/bin/gcc CXX=/usr/bin/g++ CUDAHOSTCXX=/usr/bin/gcc
export HF_HOME="$HOME/.cache/huggingface"
export TOKENIZERS_PARALLELISM=false

WHICH="${WHICH:?give WHICH=base or WHICH=edited}"
case "$WHICH" in
    base)   MODEL="Qwen/Qwen3.5-0.8B" ;;
    edited) MODEL="RikiyaT/Qwen3.5-0.8B-weight-space-programming" ;;
    *) echo "WHICH must be base or edited"; exit 2 ;;
esac
PORT=$((8400 + RANDOM % 100))
LIMIT="${LIMIT:-120}"
MAXTOK="${MAXTOK:-32768}"
OUT="results/ws-${WHICH}"

echo "=== WHICH=$WHICH  MODEL=$MODEL ==="
hostname
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader | head -1

echo
echo "=== starting vLLM (reasoning-parser qwen3, so the two channels are separable) ==="
python -m vllm.entrypoints.openai.api_server \
    --model "$MODEL" --served-model-name "$MODEL" \
    --port "$PORT" --max-model-len "$MAXTOK" \
    --reasoning-parser qwen3 \
    --gpu-memory-utilization 0.90 \
    > "vllm.ws.${WHICH}.${SLURM_JOB_ID}.log" 2>&1 &
PID=$!

UP=0
start=$(date +%s)
while [ $(( $(date +%s) - start )) -lt 2400 ]; do
    if ! kill -0 "$PID" 2>/dev/null; then
        echo "  SERVER DIED after $(( $(date +%s) - start ))s"
        break
    fi
    if curl -sf "http://127.0.0.1:${PORT}/health" >/dev/null 2>&1; then
        UP=1
        echo "  up after $(( $(date +%s) - start ))s"
        break
    fi
    sleep 10
done
if [ "$UP" -ne 1 ]; then
    echo "  FAILED TO START; last 30 log lines:"
    tail -30 "vllm.ws.${WHICH}.${SLURM_JOB_ID}.log"
    kill "$PID" 2>/dev/null
    exit 1
fi

echo
echo "=== PROBE: is the reasoning channel separable? ==="
# THE PROBE QUESTION MATTERS. An earlier version asked "What is 2+2? Think briefly then answer." and the arm
# aborted with reasoning_tokens=0 -- not because the parser was broken but because a 0.8B model does not emit a
#  thinking block for arithmetic it can do instantly. Probing on a real MATH-style problem separates "the parser
# does not work" from "this question did not need thinking", and only the first should stop the run.
#
# MEASURED, on job 16109260: with --reasoning-parser qwen3 the reasoning field is populated (1353-3047 chars on
# a MATH-style prompt) and content is ZERO in every thinking mode -- the base model finishes its think block and
# stops without emitting an answer. That is the uploaded pathology, not a parsing failure, so the probe requires
# only that reasoning be non-empty.
python - <<PY
import sys
sys.path.insert(0, "scripts")
import reasoning_client as rc
# THE PROBE MUST MATCH THE ARM IT GUARDS, on temperature AND on budget.
#
# Two failed versions taught this. At temperature 0.0 a MATH question returns
#     reasoning_tokens=0  content_tokens=380  finish=stop
# i.e. the model answers straight away with no think block, and a probe that requires reasoning aborts the
# arm. At temperature 0.6 the same model returns 1353 characters of reasoning and ZERO content -- it thinks
# and never answers. Same question, same model, opposite failure.
#
# So the probe runs at the arm's temperature and budget, and it requires the pair to be measurable rather
# than requiring reasoning specifically: what matters is whether the two channels can be counted at all.
T = 0.6
try:
    r = rc.generate("http://127.0.0.1:${PORT}",
                    "Convert the point (0,3) to polar coordinates (r,theta) with r>0. Show your work.",
                    max_tokens=8192, temperature=T, answer_cap=40000,
                    want_logprobs=False, timeout=1800, model_alias="$MODEL")
except Exception as e:
    print(f"  PROBE RAISED: {type(e).__name__}: {e}")
    raise SystemExit(10)
d = r.to_dict()
rea, ctn = d.get("reasoning_tokens") or 0, d.get("content_tokens") or 0
print(f"  T={T}  reasoning_tokens={rea}  content_tokens={ctn}  finish={d.get('finish_reason')}")
print(f"  ERROR FIELD: {d.get('error')!r}")
if d.get("error"):
    raise SystemExit(10)
if rea == 0 and ctn == 0:
    print("  neither channel produced tokens -- the arm would be unmeasurable")
    raise SystemExit(10)
if rea == 0:
    print("  WARNING: no thinking at this temperature -- lambda will be undefined for these traces")
if ctn == 0:
    print("  WARNING: thinking but NO answer -- the uploaded pathology; accuracy will be ~0")
print("  split OK")
PY
if [ $? -ne 0 ]; then
    echo "  probe failed; the traceback, if any, is in the .err file"
    tail -6 "wsruns_${SLURM_JOB_ID}.err" 2>/dev/null | sed 's/^/    /'
    kill "$PID" 2>/dev/null
    exit 10
fi

echo
echo "=== ARM: $WHICH  (greedy / unbudgeted, n=$LIMIT, max $MAXTOK) ==="
# Plain `python`, not "$PATH/python": PATH is a colon-separated list, so that expands to the entire search path
# with "/python" glued on and the arm dies with "No such file or directory" while the job still exits 0 -- which
# is how two submissions reported COMPLETED without writing a single record.
python -u scripts/run_experiment.py \
    --mode greedy --model qwen3.5-0.8b --dataset math500 \
    --budgets 1024,2048,4096 \
    --limit "$LIMIT" --max-tokens "$MAXTOK" --answer-cap "$MAXTOK" \
    --seed 7781 --temperature 0.6 \
    --concurrency 16 \
    --server-url "http://127.0.0.1:${PORT}" \
    --server-model "$MODEL" \
    --output "$OUT" 2>&1 | tail -40
RUN_RC=${PIPESTATUS[0]}
echo
echo "  run_experiment exit code: $RUN_RC"
# A JOB THAT WRITES NOTHING MUST NOT REPORT SUCCESS. Two earlier submissions exited 0 with zero records
# because the arm's launcher was broken but the last command in the script was `kill`, which succeeds. The
# exit code of the measurement is now carried out of the script.
if [ "$RUN_RC" -ne 0 ]; then
    echo "  the arm failed (exit $RUN_RC); stopping"
    kill "$PID" 2>/dev/null
    exit "$RUN_RC"
fi

echo
echo "=== SUMMARY for $WHICH ==="
python - <<PY
import json, glob, os, statistics
# --output names the run folder ITSELF, so generations.jsonl sits directly under it; an earlier version of this
# block globbed for a timestamped subdirectory and crashed with NotADirectoryError on the file it found instead.
gp = "$OUT/generations.jsonl"
if not os.path.exists(gp):
    print(f"  NO records file at {gp} -- the arm never started")
    raise SystemExit(11)
rows = [json.loads(l) for l in open(gp, encoding="utf-8") if l.strip()]
if not rows:
    print("  empty records file"); raise SystemExit(1)
rea = statistics.mean(r.get("reasoning_tokens") or 0 for r in rows)
ans = statistics.mean(r.get("content_tokens") or 0 for r in rows)
tot = statistics.mean(r.get("completion_tokens") or 0 for r in rows)
acc = sum(1 for r in rows if r.get("correct")) / len(rows)
hit = sum(1 for r in rows if (r.get("completion_tokens") or 0) >= $MAXTOK * 0.98) / len(rows)
print(f"  n={len(rows)}  accuracy={acc:.1%}")
print(f"  reasoning/trace={rea:,.0f}  answer/trace={ans:,.0f}  total/trace={tot:,.0f}")
print(f"  lambda = answer/reasoning = {ans / rea if rea else float('nan'):.3f}")
print(f"  traces hitting the cap = {hit:.1%}")
# HOW OFTEN DOES THE MODEL NOT ANSWER AT ALL? This is the uploaded pathology and it must be reported, not
# folded into a mean: a trace whose think block runs to the cap contributes reasoning tokens and zero answer
# tokens, which would otherwise drag lambda toward 0 and look like "no relocation".
noans = sum(1 for r in rows if not (r.get("content_tokens") or 0)) / len(rows)
print(f"  traces with NO answer at all = {noans:.1%}")
PY

kill "$PID" 2>/dev/null
echo
echo "=== done: $WHICH ==="

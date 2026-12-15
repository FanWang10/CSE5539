#!/usr/bin/env bash
# Final-report grid for Qwen3-4B on MATH500, on the local GPU after the R1-7B queue
# (scripts/queue_final_r1.sh) has finished. Same arms as R1-7B: force, cap, unbudgeted reference.
# A 3-question smoke run gates the grid: Qwen3's template leaves <think> to the model, and this
# path has only been smoke-tested on R1-7B, so a broken prompt should stop here, not after 8 hours.
# Every arm uses --resume, so re-running this script after an interruption continues where it stopped.
set -u
cd "$(dirname "$0")/.."
export CSE5539_LOCAL_PORT=${CSE5539_LOCAL_PORT:-8090}
COMMON="--model qwen3-4b --dataset math500 --limit 120 --resume"

until grep -q "unbudgeted exit" results/final-queue-r1.log 2>/dev/null; do
  sleep 60
done
echo "R1-7B queue finished: $(date)"

SMOKE=results/_archive/smoke-force-qwen3-4b
python -u scripts/run_experiment.py --mode fixed --budget-mode force --model qwen3-4b \
  --dataset math500 --limit 3 --budgets 512 --output "$SMOKE" > "$SMOKE.log" 2>&1
if ! python -X utf8 - "$SMOKE/generations.jsonl" <<'EOF'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
bad = [r for r in rows if r.get("error") or r.get("think_end") != "budget"
       or r.get("empty_answer") or "<think>" in (r.get("reasoning") or "")]
for r in rows:
    print(r.get("think_end"), r.get("waits"), r.get("reasoning_tokens"), r.get("content_tokens"),
          r.get("correct"), r.get("error"))
sys.exit(1 if len(rows) < 3 or bad else 0)
EOF
then
  echo "smoke FAILED, grid not started: $(date)"
  exit 1
fi
echo "smoke ok: $(date)"

python -u scripts/run_experiment.py --mode fixed --budget-mode force $COMMON \
  --budgets 512,1024,2048,4096,8192 --output results/final-force-qwen3-4b-math500 \
  > results/final-force-qwen3-4b-math500.log 2>&1
echo "force grid exit $?: $(date)"

python -u scripts/run_experiment.py --mode fixed --budget-mode cap $COMMON \
  --budgets 512,1024,2048,4096,8192 --output results/final-cap-qwen3-4b-math500 \
  > results/final-cap-qwen3-4b-math500.log 2>&1
echo "cap grid exit $?: $(date)"

# Thinking up to 12000 tokens so prompt + thinking + 2048 answer fits the 16k context.
python -u scripts/run_experiment.py --mode greedy --budget-mode cap $COMMON --max-tokens 12000 \
  --output results/final-unbudgeted-qwen3-4b-math500 \
  > results/final-unbudgeted-qwen3-4b-math500.log 2>&1
echo "unbudgeted exit $?: $(date)"

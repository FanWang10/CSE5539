#!/usr/bin/env bash
# Final-report grid for R1-7B on MATH500, run back to back on the local GPU.
# Waits for the force grid (started separately) to finish, then runs cap and the unbudgeted reference.
# Every arm uses --resume, so re-running this script after an interruption continues where it stopped.
set -u
cd "$(dirname "$0")/.."
export CSE5539_LOCAL_PORT=${CSE5539_LOCAL_PORT:-8090}
COMMON="--model r1-distill-7b --dataset math500 --limit 120 --resume"

until [ -f results/final-force-r1-7b-math500/summary.json ] || grep -q "ABORTED" results/final-force-r1-7b-math500.log 2>/dev/null; do
  sleep 60
done
echo "force grid finished: $(date)"

python -u scripts/run_experiment.py --mode fixed --budget-mode cap $COMMON \
  --budgets 512,1024,2048,4096,8192 --output results/final-cap-r1-7b-math500 \
  > results/final-cap-r1-7b-math500.log 2>&1
echo "cap grid exit $?: $(date)"

# Unbudgeted reference: thinking up to 12000 tokens so prompt + thinking + 2048 answer fits the 16k context.
python -u scripts/run_experiment.py --mode greedy --budget-mode cap $COMMON --max-tokens 12000 \
  --output results/final-unbudgeted-r1-7b-math500 \
  > results/final-unbudgeted-r1-7b-math500.log 2>&1
echo "unbudgeted exit $?: $(date)"

#!/usr/bin/env bash
# Mechanism tests for answer-channel relocation, R1-7B on MATH500, cap mode at B=1024 and 2048
# (the budgets where most traces are cut). The control is results/final-cap-r1-7b-math500:
# hard cut, no exit message, 2048-token answer cap. Each arm changes one thing:
#   boundary   H4  cut at the last paragraph break instead of mid-step
#   exit-qwen  H5  Qwen3's documented wrap-up sentence before </think>
#   exit-plain H5  a plain "time is up, answer now, no re-deriving" sentence
#   anscap512  H6  answer capped at 512: does relocated work turn into lost accuracy?
# Runs after the R1-7B queue, then hands over to the Qwen3-4B queue.
set -u
cd "$(dirname "$0")/.."
export CSE5539_LOCAL_PORT=${CSE5539_LOCAL_PORT:-8090}
COMMON="--mode fixed --budget-mode cap --model r1-distill-7b --dataset math500 --limit 120 --budgets 1024,2048 --resume"

until grep -q "unbudgeted exit" results/final-queue-r1.log 2>/dev/null; do
  sleep 60
done
echo "R1-7B queue finished: $(date)"

arm() {  # name, extra args...
  local name=$1; shift
  python -u scripts/run_experiment.py $COMMON "$@" --output "results/mech-$name-r1-7b-math500" \
    > "results/mech-$name-r1-7b-math500.log" 2>&1
  echo "$name exit $?: $(date)"
}

arm boundary --cut-at boundary
arm exit-qwen --exit-text "\n\nConsidering the limited time by the user, I have to give the solution based on the thinking directly now."
arm exit-plain --exit-text "\n\nTime is up. I will not re-check or re-derive anything. I will write the final answer now."
arm anscap512 --answer-tokens 512

echo "interventions done: $(date)"
exec bash scripts/queue_final_qwen3.sh >> results/final-queue-qwen3.log 2>&1

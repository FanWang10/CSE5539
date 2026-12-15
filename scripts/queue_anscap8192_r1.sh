#!/usr/bin/env bash
# H6 inverse: does relocated reasoning recover accuracy when the answer is allowed to finish?
# Same as the cap control (R1-7B, B=1024/2048, hard cut, no message) but answer cap 8192 instead
# of 2048. In the control 22% of cut answers overrun 2048 and fail; this measures what they reach.
# Waits for the Qwen3-4B exit-plain run (another session) to free the GPU.
set -u
cd "$(dirname "$0")/.."
export CSE5539_LOCAL_PORT=${CSE5539_LOCAL_PORT:-8090}
busy() {
  powershell -NoProfile -Command "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | ? { \$_.CommandLine -match 'run_experiment' }).Count"
}
while [ "$(busy | tr -dc '0-9')" != "0" ]; do
  sleep 60
done
echo "GPU free: $(date)"
python -u scripts/run_experiment.py --mode fixed --budget-mode cap --model r1-distill-7b --dataset math500 \
  --limit 120 --budgets 1024,2048 --answer-tokens 8192 --resume \
  --output results/mech-anscap8192-r1-7b-math500 > results/mech-anscap8192-r1-7b-math500.log 2>&1
echo "anscap8192 exit $?: $(date)"

$ErrorActionPreference = "Continue"
# Primary model pilot: DeepSeek-R1-Distill-Qwen-7B, the proposal's main subject.
# Stratified MATH500 sample across all five difficulty levels.
# Greedy + three fixed budgets are single-trace arms; SC@N and adaptive are multi-trace.

Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 5

$common = @(
  "--model", "r1-distill-7b",
  "--dataset", "math500",
  "--limit", "24",
  "--max-tokens", "16384",
  "--answer-cap", "3000",
  "--timeout", "1800"
)

Write-Output "########## greedy (unbudgeted) ##########"
python -u scripts/run_experiment.py --mode greedy @common

Write-Output "`n########## fixed budgets 1024,2048,4096 ##########"
python -u scripts/run_experiment.py --mode fixed @common --budgets 1024,2048,4096

Write-Output "`n########## sc N=4 B=2048 ##########"
python -u scripts/run_experiment.py --mode sc @common --samples 4 --budget 2048

Write-Output "`n########## adaptive (probe 4096, N=4) ##########"
python -u scripts/run_experiment.py --mode adaptive @common --samples 4 --probe-budget 4096

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py --include-smoke

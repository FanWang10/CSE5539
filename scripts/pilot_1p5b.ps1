$ErrorActionPreference = "Continue"
# Pilot sweep on the fast 1.5B model: greedy, two fixed budgets, SC@N, and adaptive.
# Stratified MATH500 sample so every difficulty level is represented.

Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 4

$common = @(
  "--model", "r1-distill-1.5b",
  "--dataset", "math500",
  "--limit", "20",
  "--max-tokens", "8192",
  "--answer-cap", "2500",
  "--timeout", "900"
)

Write-Output "########## greedy (unbudgeted) ##########"
python -u scripts/run_experiment.py --mode greedy @common

Write-Output "`n########## fixed B=1024 ##########"
python -u scripts/run_experiment.py --mode fixed @common --budgets 1024

Write-Output "`n########## fixed B=4096 ##########"
python -u scripts/run_experiment.py --mode fixed @common --budgets 4096

Write-Output "`n########## sc N=4 B=2048 ##########"
python -u scripts/run_experiment.py --mode sc @common --samples 4 --budget 2048

Write-Output "`n########## adaptive (probe 2048, N=4) ##########"
python -u scripts/run_experiment.py --mode adaptive @common --samples 4 --probe-budget 2048

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py --include-smoke

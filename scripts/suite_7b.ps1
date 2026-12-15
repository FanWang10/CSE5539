$ErrorActionPreference = "Continue"
# Full corrected experiment suite on the PRIMARY model: DeepSeek-R1-Distill-Qwen-7B.
# Registry config: ctx=16384, KV=f16 (quantized KV corrupts this model), ~67 tok/s.
# 30 stratified MATH500 questions = 6 per difficulty level.
#
# Arms: greedy, three fixed budgets, fixed-step SC@N, adaptive (full), and the two
# ablations that attribute the adaptive gain either to per-question allocation or to
# trace consensus.

Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 5

$common = @(
  "--model", "r1-distill-7b",
  "--dataset", "math500",
  "--limit", "30",
  "--max-tokens", "16384",
  "--answer-cap", "3000",
  "--timeout", "1800"
)

Write-Output "########## 1/7 greedy (unbudgeted) ##########"
python -u scripts/run_experiment.py --mode greedy @common

Write-Output "`n########## 2/7 fixed budgets 1024,2048,4096 ##########"
python -u scripts/run_experiment.py --mode fixed @common --budgets 1024,2048,4096

Write-Output "`n########## 3/7 fixed-step SC@N=4 at B=2048 ##########"
python -u scripts/run_experiment.py --mode sc @common --samples 4 --budget 2048

Write-Output "`n########## 4/7 adaptive, full ##########"
python -u scripts/run_experiment.py --mode adaptive @common --samples 4 --probe-budget 4096 --ablate full

Write-Output "`n########## 5/7 adaptive, alloc-only (single trace) ##########"
python -u scripts/run_experiment.py --mode adaptive @common --samples 4 --probe-budget 4096 --ablate alloc-only

Write-Output "`n########## 6/7 adaptive, no-early-stop ##########"
python -u scripts/run_experiment.py --mode adaptive @common --samples 4 --probe-budget 4096 --ablate no-early-stop

Write-Output "`n########## 7/7 signal validation + analysis ##########"
python -u scripts/validate_signal.py
python -u scripts/analyze.py --include-smoke

Write-Output "`n########## SUITE COMPLETE ##########"

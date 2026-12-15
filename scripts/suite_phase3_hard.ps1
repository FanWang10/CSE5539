$ErrorActionPreference = "Continue"
# Phase 3: re-run the difficulty signal and the adaptive method on HARD item sets.
#
# Why this exists. The permutation test showed the difficulty signal is not established on
# MATH500, and the reason is structural: the 7B solves ~80-90% of it, leaving 1-3 unsolved
# items per sample to carry the entire contrast. A harder set gives the estimator something
# to learn from, and it is also where the adaptive method should help most, since consensus
# stays low and the uncertainty gate has room to fire.
#
# Item sets, in increasing difficulty:
#   amc23          40 competition problems, integer answers
#   aime2024       30 AIME problems, integer answers
#   aime_validation 90 AIME 2022-2024, integer answers
#
# Runs after the earlier phases; refuses to start while another server holds the GPU.

$busy = Get-Process llama-server -ErrorAction SilentlyContinue
if ($busy) {
  Write-Output "ABORT: llama-server already running (pid $($busy.Id -join ', '))."
  exit 1
}
Start-Sleep -Seconds 3

Write-Output "########## 1/3 AMC23: baselines ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset amc23 `
  --limit 0 --max-tokens 16384 --answer-cap 3000 --timeout 1800
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset amc23 `
  --limit 0 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 3000 --timeout 1800
python -u scripts/run_experiment.py --mode sc --model r1-distill-7b --dataset amc23 `
  --limit 0 --samples 4 --budget 2048 --max-tokens 16384 --answer-cap 3000 --timeout 1800

Write-Output "`n########## 2/3 AMC23: adaptive (online, with the uncertainty gate) ##########"
# The online runner is used here rather than the batched adaptive mode because only it can
# raise a question's budget after seeing low consensus. tau_low=0.5 with one escalation.
python -u scripts/run_adaptive_online.py --model r1-distill-7b --dataset amc23 `
  --limit 0 --samples 4 --probe-budget 4096 --alpha 0.75 `
  --tau 0.75 --tau-low 0.5 --max-escalations 1 --max-tokens 16384 --answer-cap 3000

Write-Output "`n########## 3/3 AIME 2024: baselines + adaptive ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset aime2024 `
  --limit 0 --max-tokens 16384 --answer-cap 3000 --timeout 1800
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset aime2024 `
  --limit 0 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 3000 --timeout 1800
python -u scripts/run_adaptive_online.py --model r1-distill-7b --dataset aime2024 `
  --limit 0 --samples 4 --probe-budget 4096 --alpha 0.75 `
  --tau 0.75 --tau-low 0.5 --max-escalations 1 --max-tokens 16384 --answer-cap 3000

Write-Output "`n########## signal significance on the hard sets ##########"
python -u scripts/test_signal_significance.py
python -u scripts/validate_signal.py

Write-Output "`n########## PHASE 3 COMPLETE ##########"

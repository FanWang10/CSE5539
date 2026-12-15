$ErrorActionPreference = "Continue"
# Remaining experiments, in priority order. Written to run unattended overnight.
#
# PRIORITY 1 - AIME at n=120 (aime_combined = aime2024 30 + aime_validation 90).
#   AIME is the only set whose oracle ceiling exceeds the best fixed budget (+13.3 points), so it
#   is the only place the allocation question is meaningful - and at n=30 its interval is ~33
#   points wide, which cannot resolve the ~7-point effect a thinking budget costs there. The core
#   negative result currently rests on an underpowered benchmark. This fixes that.
#
#   Context is 16,384, NOT 32k. The 32k window was already tested (2026-10-02) and made AIME
#   WORSE - 43.3% vs 50.0% at 16k with 21% more tokens and truncation down from 10/30 to 1/30 -
#   so the ceiling is not the binding constraint. 16k also keeps these arms comparable to every
#   existing AIME measurement.
#
#   Budgets are 1024 and 2048, matching the pair the earlier n=30 grid covered, so the n=120
#   result extends it rather than starting a new grid.
#
# PRIORITY 2 - Qwen3-4B on MATH500 and AIME.
#   Downloaded and fit-measured at the start of the project and never run. Tests whether the flat
#   accuracy-vs-budget curve is a property of the R1-Distill family or general, which is the
#   single biggest generalisation gap in the paper.

function Assert-Idle {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    if ($server -or $python) {
        Write-Output "ABORT: a server or client is already running."
        exit 1
    }
}

Assert-Idle
Write-Output "########## 1/5 AIME combined n=120, B=1024 ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset aime_combined `
  --limit 0 --budgets 1024 --ctx 16384 --answer-cap 40000 --max-tokens 16384 --timeout 2400

Assert-Idle
Write-Output "`n########## 2/5 AIME combined n=120, B=2048 ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset aime_combined `
  --limit 0 --budgets 2048 --ctx 16384 --answer-cap 40000 --max-tokens 16384 --timeout 2400

Assert-Idle
Write-Output "`n########## 3/5 AIME combined n=120, unbudgeted ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset aime_combined `
  --limit 0 --ctx 16384 --answer-cap 40000 --max-tokens 16384 --timeout 2400

Assert-Idle
Write-Output "`n########## 4/5 Qwen3-4B MATH500 n=120, budget grid ##########"
python -u scripts/run_experiment.py --mode fixed --model qwen3-4b --dataset math500 `
  --limit 120 --seed 7781 --budgets 128,256,512 --answer-cap 40000 --max-tokens 16384 --timeout 1800

Assert-Idle
Write-Output "`n########## 4b/5 Qwen3-4B MATH500 n=120, unbudgeted ##########"
python -u scripts/run_experiment.py --mode greedy --model qwen3-4b --dataset math500 `
  --limit 120 --seed 7781 --answer-cap 40000 --max-tokens 16384 --timeout 1800

Assert-Idle
Write-Output "`n########## 5/5 Qwen3-4B AIME combined n=120, B=1024 and 2048 ##########"
python -u scripts/run_experiment.py --mode fixed --model qwen3-4b --dataset aime_combined `
  --limit 0 --budgets 1024,2048 --answer-cap 40000 --max-tokens 16384 --timeout 2400

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/final_summary.py
python -u scripts/full_table.py
python -u scripts/power_check.py
python -u scripts/oracle_budget.py --model r1-distill-7b --dataset aime_combined --cap-regime 40000

Write-Output "`n########## REMAINING SWEEP COMPLETE ##########"

$ErrorActionPreference = "Continue"
# Large-n experiments, chosen by the power analysis and the coupling-binding check.
#
# WHY n=120. The power analysis (scripts/power_check.py) showed that at n=30 a 10-point difference
# is p=0.278 - three questions - so nothing in the low-budget sweep was decidable. MATH500 has 500
# test questions, so n=120 roughly halves the interval to about +/-7 points. Seed 7781 differs from
# the earlier 30-question sample, so this is fresh data rather than a re-read of the same questions.
#
# WHY BOTH PRECISIONS AT THE SAME SEED. scripts/precision_budget_matrix.py suggests the two
# precisions need very different budgets for the same accuracy - Q4_K_M reaches its best 90.0% only
# at B=768, while Q6_K reaches 90.0% at B=128. If that holds at n=120 it is a more useful finding
# than the raw accuracy gap, because it says precision and budget are not independent. Running both
# on the IDENTICAL question set makes the comparison paired and therefore much more sensitive.
#
# WHY AIME AT 32k. The coupling check (scripts/coupling_binding.py) shows the shared output budget
# binds on AIME - unbudgeted averages 10,983 tokens (67% of a 16k ceiling) and 21 of 60 generations
# hit the ceiling outright - but not on MATH500 (8-14% of ceiling, nothing hits it). So AIME is
# where a bigger window can help, and 32,768 is also the published evaluation's own setting for
# this model, which makes our AIME number comparable to the published 55.5 for the first time.
# MATH500 is deliberately not given a split budget: it has nothing to decouple.

function Assert-Idle {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    if ($server -or $python) {
        Write-Output "ABORT: a server or client is already running. Wait for the current job."
        exit 1
    }
}

Assert-Idle
Write-Output "########## 1/5 Q4_K_M MATH500 low budgets, n=120 ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500 `
  --limit 120 --seed 7781 --budgets 128,256,512 --answer-cap 40000

Assert-Idle
Write-Output "`n########## 2/5 Q6_K MATH500 low budgets, n=120 SAME seed ##########"
python -u scripts/budget_floor.py --model r1-distill-7b-q6k --dataset math500 `
  --limit 120 --seed 7781 --budgets 128,256,512 --answer-cap 40000

Assert-Idle
Write-Output "`n########## 3/5 Q4_K_M MATH500 unbudgeted, n=120 ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset math500 `
  --limit 120 --seed 7781 --answer-cap 40000 --max-tokens 16384 --timeout 1800

Assert-Idle
Write-Output "`n########## 4/5 Q6_K MATH500 unbudgeted, n=120 ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b-q6k --dataset math500 `
  --limit 120 --seed 7781 --answer-cap 40000 --max-tokens 16384 --timeout 1800

Assert-Idle
Write-Output "`n########## 5/5 AIME 2024 unbudgeted at 32k context (decoupled window) ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset aime2024 `
  --limit 0 --ctx 32768 --answer-cap 40000 --max-tokens 32768 --timeout 2400

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/full_table.py
python -u scripts/coupling_binding.py
python -u scripts/power_check.py
python -u scripts/precision_budget_matrix.py math500

Write-Output "`n########## LARGE-N SWEEP COMPLETE ##########"

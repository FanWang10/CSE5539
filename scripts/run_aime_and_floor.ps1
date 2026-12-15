$ErrorActionPreference = "Continue"
# The two measurements requested after the negative result:
#   1. AIME 2024 - a genuinely hard set, to test whether MATH500 is simply saturated and
#      whether the published-vs-measured gap points at memorisation or at capability.
#   2. A budget-floor sweep down to 128 tokens, to find where accuracy actually breaks.
#      Every budget tested so far (1024/2048/4096/unbudgeted) scored the same 80%, so the
#      break-even point is unknown and is the practically interesting number.

Write-Output "########## 1/4 AIME 2024: greedy ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset aime2024 `
  --limit 0 --max-tokens 16384 --answer-cap 3000 --timeout 1800

Write-Output "`n########## 2/4 AIME 2024: fixed budget grid ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset aime2024 `
  --limit 0 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 3000 --timeout 1800

Write-Output "`n########## 3/4 AIME 2024: budget floor ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset aime2024 `
  --limit 0 --budgets 256,512,1024,2048

Write-Output "`n########## 4/4 MATH500: budget floor (where does accuracy break?) ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500 `
  --limit 30 --budgets 128,256,384,512,768,1024

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/contamination_check.py

Write-Output "`n########## AIME + FLOOR SWEEP COMPLETE ##########"

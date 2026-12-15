$ErrorActionPreference = "Continue"
# Quantization A/B: the same arms at Q6_K and Q4_K_M, so the only variable is the weights.
#
# Motivation: our Q4_K_M 7B measures 80.4% on MATH500 against a published 92.8%, while matching
# the published AIME score. That rules out a general pipeline fault, leaving two candidates -
# quantization loss, and single-trace versus 64-sample averaging. Running the identical arm at
# higher precision isolates the first.
#
# The budget grid is repeated because if quantization shifts accuracy, it may also shift the
# break-even point: a more precise model might need MORE thinking, not less.

Write-Output "########## Q6_K: MATH500 fixed grid ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 3000 --timeout 1800

Write-Output "`n########## Q6_K: MATH500 unbudgeted ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --max-tokens 16384 --answer-cap 3000 --timeout 1800

Write-Output "`n########## Q4_K_M: MATH500 budget floor ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500 `
  --limit 30 --budgets 128,256,512,768

Write-Output "`n########## Q6_K: MATH500 budget floor ##########"
python -u scripts/budget_floor.py --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --budgets 256,512,1024

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/full_table.py
python -u scripts/why_lower.py --model r1-distill-7b --dataset math500
python -u scripts/gap_significance.py

Write-Output "`n########## QUANTIZATION A/B + FLOOR SWEEP COMPLETE ##########"

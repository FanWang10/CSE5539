$ErrorActionPreference = "Continue"
# Budget-floor sweep, Q4_K_M and Q6_K, with a non-binding answer cap.
#
# The previous attempt inherited budget_floor.py's 3000-character answer-cap default, which fired
# on 43% of generations at B=128 - precisely the smallest budgets the sweep exists to measure. A
# tight thinking budget relocates work into the answer channel (docs/ANSWER_RELOCATION.md), so the
# smaller the budget the harder a small cap bites. Both affected runs are marked SUPERSEDED.
#
# The default is now 40000 and it is passed explicitly here as well, so the setting is visible in
# every invocation rather than inherited.

function Assert-Idle {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    if ($server -or $python) {
        Write-Output "ABORT: a server or client is already running."
        exit 1
    }
}

Assert-Idle
Write-Output "########## Q4_K_M: MATH500 budget floor 128..768 (cap 40000) ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500 `
  --limit 30 --budgets 128,256,384,512,768 --answer-cap 40000

Assert-Idle
Write-Output "`n########## Q6_K: MATH500 budget floor 128..512 (cap 40000) ##########"
python -u scripts/budget_floor.py --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --budgets 128,256,384,512 --answer-cap 40000

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/budget_floor_report.py r1-distill-7b
python -u scripts/budget_floor_report.py r1-distill-7b-q6k
python -u scripts/analyze.py
python -u scripts/full_table.py

Write-Output "`n########## BUDGET FLOOR COMPLETE ##########"

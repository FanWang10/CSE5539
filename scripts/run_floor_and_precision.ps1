$ErrorActionPreference = "Continue"
# Two experiments, chosen because each answers a question the user asked directly.
#
# 1. MATH500 budget floor (128/256/384/512/768/1024).
#    Every budget tested so far scored the same 80%, so the break-even point is unknown. The user
#    specifically asked whether cutting to ~250 tokens preserves accuracy; that is answerable only
#    by measuring below 1024.
#
# 2. Q6_K versus Q4_K_M at the same arms.
#    Our MATH500 80.4% (n=358, se 2.1%) is 12.4 points below the published 92.8%, and the interval
#    excludes the published value - so the gap is real and needs a cause. Two candidates remain:
#    quantization loss, and single-trace versus 64-sample averaging. Holding everything else fixed
#    and raising precision isolates the first.
#    Q6_K is 5.82 GB, which still leaves room for an f16 KV cache at 16k under the 10 GB cap.

function Assert-Idle {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    if ($server -or $python) {
        Write-Output "ABORT: a server or client is already running ($(@($server.Name) + @($python.Name) -join ', '))."
        exit 1
    }
}

Assert-Idle
Write-Output "########## 1/4 Q6_K: MATH500 fixed grid (precision A/B) ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 40000 --timeout 1800

Assert-Idle
Write-Output "`n########## 2/4 Q6_K: MATH500 unbudgeted ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --max-tokens 16384 --answer-cap 40000 --timeout 1800

Assert-Idle
Write-Output "`n########## 3/4 MATH500 budget floor at Q4_K_M (the ~250 question) ##########"
python -u scripts/budget_floor.py --model r1-distill-7b --dataset math500 `
  --limit 30 --budgets 128,256,384,512,768

Assert-Idle
Write-Output "`n########## 4/4 MATH500 budget floor at Q6_K ##########"
python -u scripts/budget_floor.py --model r1-distill-7b-q6k --dataset math500 `
  --limit 30 --budgets 256,512

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/full_table.py
python -u scripts/why_lower.py --model r1-distill-7b --dataset math500
python -u scripts/gap_significance.py

Write-Output "`n########## FLOOR + PRECISION A/B COMPLETE ##########"

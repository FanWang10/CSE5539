$ErrorActionPreference = "Continue"
# AIME re-measurement with a non-binding answer cap, one server at a time.
#
# WHY THE PREVIOUS ATTEMPT FAILED: it chained run_experiment invocations while an orphaned
# llama-server from a killed job still held port 1250. The new server failed to bind, the runner
# proceeded anyway, and two servers plus two python clients ended up resident at once - 3.0 GB
# free RAM, both stalled, no records written. This script refuses to start while anything is
# alive, and re-checks between stages.
#
# WHY 16k CONTEXT RATHER THAN 32k: the 32k configuration needs ~10.9 GB and is slow enough that
# the fixed grid produced no record in 11 minutes. It is also not needed to answer the question.
# The corrupted grid's problem was the ANSWER CAP, not the window, so holding the window at 16k
# and raising only the cap isolates the cap's effect - which is the point of this run.
#
# Budget 1024 plus a generous cap fits 16k comfortably. At higher budgets some long generations
# will still reach the window; that is a real property of the configuration and is reported as
# the length_finish rate rather than hidden.

function Assert-Idle {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    if ($server -or $python) {
        $names = @($server.Name) + @($python.Name)
        Write-Output "ABORT: experiment processes already running ($($names -join ', '))."
        Write-Output "This guard exists because two servers ran at once and stalled the machine."
        exit 1
    }
}

Assert-Idle
Write-Output "########## AIME: fixed grid, non-binding answer cap, 16k ctx ##########"
python -u scripts/run_experiment.py --mode fixed --model r1-distill-7b --dataset aime2024 `
  --limit 0 --budgets 1024,2048,4096 --max-tokens 16384 --answer-cap 40000 --timeout 2400

Assert-Idle
Write-Output "`n########## AIME: unbudgeted, non-binding answer cap, 16k ctx ##########"
python -u scripts/run_experiment.py --mode greedy --model r1-distill-7b --dataset aime2024 `
  --limit 0 --max-tokens 16384 --answer-cap 40000 --timeout 2400

Write-Output "`n########## analysis ##########"
python -u scripts/analyze.py
python -u scripts/full_table.py

Write-Output "`n########## AIME RE-MEASUREMENT COMPLETE ##########"

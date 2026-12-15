$ErrorActionPreference = "Continue"
# Wait for the GPU to go idle, then run the full analysis and write a summary.
#
# The research runner stops its server between arms, so "no llama-server" alone is not a reliable
# finished signal - watchdog_phase2 learned that the hard way. This waits for BOTH no server and no
# python, then adds a quiet period on top, and finally runs the analysis rather than assuming it.

$log = "results/_analysis_after_large_n.log"
function Log($m) { "{0}  {1}" -f (Get-Date -Format "HH:mm:ss"), $m | Tee-Object -FilePath $log -Append }

Log "waiting for the large-n run to finish"
$deadline = (Get-Date).AddHours(10)
while ((Get-Date) -lt $deadline) {
    $busy = (Get-Process llama-server -ErrorAction SilentlyContinue) -or (Get-Process python -ErrorAction SilentlyContinue)
    if (-not $busy) {
        Start-Sleep -Seconds 60
        $still = (Get-Process llama-server -ErrorAction SilentlyContinue) -or (Get-Process python -ErrorAction SilentlyContinue)
        if (-not $still) { Log "idle confirmed"; break }
    }
    Start-Sleep -Seconds 60
}

Log "running analysis"
Set-Location "C:\Users\WANGZ\Documents\GitHub\CSE5539"
& python -u scripts/analyze.py *>> $log
& python -u scripts/full_table.py *>> $log
& python -u scripts/coupling_binding.py *>> $log
& python -u scripts/power_check.py *>> $log
& python -u scripts/precision_budget_matrix.py math500 *>> $log
& python -u scripts/budget_floor_report.py r1-distill-7b *>> $log
& python -u scripts/budget_floor_report.py r1-distill-7b-q6k *>> $log

# Commit whatever the run produced so it cannot be lost.
& git add -A *>> $log
& git commit -q -m "Large-n results: MATH500 budget sweep at n=120 for both precisions, AIME at 32k

Automated analysis after scripts/run_large_n.ps1 completed." *>> $log
& git push -q origin main *>> $log

Log "analysis complete; see results/analysis/ and the log"

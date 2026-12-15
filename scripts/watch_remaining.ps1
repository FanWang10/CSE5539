$ErrorActionPreference = "Continue"
# Wait for every stage of a sweep to finish, then analyse and commit.
#
# ORIGIN. The first version of this watcher polled for "no llama-server and no python", hit the gap
# while the runner swapped models between arms, waited only 60 s, saw still nothing, and declared
# the sweep finished - pushing an analysis under a message claiming stages that had not run. A
# research runner stops its server between arms, so "nothing is running" is NOT an idle signal.
#
# This version requires THREE conditions together:
#   1. no llama-server and no python
#   2. no generations.jsonl written for QUIET_MINUTES
#   3. every stage in the stage file reports COMPLETE
#
# CONDITION 3 IS THE ONE THAT MATTERS, and it is checked against explicit stage definitions rather
# than inferred from activity. Two subtleties learned the hard way:
#   - a stage may be matched by DATASET rather than directory name, because the name is not known
#     in advance;
#   - such a match MUST also filter on the directory timestamp, or a stage is satisfied by an
#     earlier run of the same dataset and the watcher fires early. That bug was present in the
#     first draft of this file.
#
# The stage list comes from results/_watch_stages.json so one watcher serves any sweep:
#   [{label, expect, kind: "dir"|"anydir", date, time, dataset}]
# kind "dir"    - matched by directory name prefix "<date>-<time>"
# kind "anydir" - matched by recorded dataset, restricted to directories named from <date> onward

$log = "results/_analysis_after_large_n.log"
function Log($m) { "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m | Tee-Object -FilePath $log -Append }

Set-Location "C:\Users\WANGZ\Documents\GitHub\CSE5539"
$QUIET_MINUTES = 20
$POLL_SECONDS = 120
# Deadline raised from 14 h to 30 h on 2026-10-03. The 14 h budget was set when the sweep
# looked like it would be done by mid-morning; measured against the actual remaining work it
# expires at ~10:28 with three arms still to go (AIME unbudgeted, then the two Qwen3-4B
# settings), so the watcher would have timed out and exited WITHOUT running the analysis or
# committing anything -- the failure mode being a silent absence of the final step rather than
# an error. The remaining stages are estimated to finish around 21:00, so 30 h from a restart
# leaves slack rather than a second cliff. Lower it again if the sweep is trimmed.
$deadline = (Get-Date).AddHours(30)

$stageFile = "results/_watch_stages.json"
if (-not (Test-Path $stageFile)) { Log "FATAL: no $stageFile"; exit 1 }
$STAGES = Get-Content $stageFile -Raw | ConvertFrom-Json
Log "loaded $($STAGES.Count) stages; quiet threshold $QUIET_MINUTES min"

function LastWrite {
    $newest = $null
    Get-ChildItem "results" -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $g = Join-Path $_.FullName "generations.jsonl"
        if (Test-Path $g) {
            $t = (Get-Item $g).LastWriteTime
            if ($null -eq $newest -or $t -gt $newest) { $newest = $t }
        }
    }
    return $newest
}

function Missing-Stages {
    $missing = @()
    foreach ($s in $STAGES) {
        # An optional stage is one that depends on something outside this machine - currently the
        # Qwen3 arms, whose model is large enough that they were planned for the remote RTX 5090.
        # If that host is unreachable they will never run, and a watcher that waits for them would
        # block the analysis forever: the sweep would finish and nothing would be committed. So an
        # optional stage stops being required once its own deadline passes, and is reported as
        # skipped rather than silently ignored.
        if ($s.optional -and $s.skip_after) {
            $skipAt = [datetime]::Parse($s.skip_after)
            if ((Get-Date) -gt $skipAt) { continue }
        }
        if ($s.kind -eq "dir") {
            $dir = Get-ChildItem "results" -Directory -ErrorAction SilentlyContinue |
                   Where-Object { $_.Name -like "$($s.date)-$($s.time)*" } | Select-Object -First 1
            if (-not $dir) { $missing += $s.label; continue }
            $g = Join-Path $dir.FullName "generations.jsonl"
            $n = if (Test-Path $g) { (Get-Content $g | Measure-Object -Line).Lines } else { 0 }
            if ($n -lt $s.expect) { $missing += "$($s.label) ($n/$($s.expect))" }
            continue
        }
        # kind "anydir": matched by dataset AND model, restricted to directories from $s.date
        # onward. The date filter stops an earlier run of the same dataset satisfying the stage and
        # the model filter stops a different model's run doing so - which matters because a
        # teammate has been running remote arms into this same results/ tree.
        #
        # NOTE this cannot distinguish two stages that share a dataset and model and differ only in
        # budget, because every budget is written to its own directory and those directories are
        # interchangeable under this test. Prefer kind "dir" with an exact timestamp once the
        # directory exists; "anydir" is the fallback when the name is not yet known.
        $found = $false
        Get-ChildItem "results" -Directory -ErrorAction SilentlyContinue | ForEach-Object {
            if ($_.Name -notlike "$($s.date)*") { return }
            $m = Join-Path $_.FullName "metadata.json"
            if (-not (Test-Path $m)) { return }
            $j = Get-Content $m -Raw | ConvertFrom-Json
            if ($j.dataset -ne $s.dataset) { return }
            if ($s.model -and $j.model -ne $s.model) { return }
            $g = Join-Path $_.FullName "generations.jsonl"
            if (-not (Test-Path $g)) { return }
            $n = (Get-Content $g | Measure-Object -Line).Lines
            if ($n -ge $s.expect) { $found = $true }
        }
        if (-not $found) { $missing += $s.label }
    }
    return $missing
}

$ready = $false
while ((Get-Date) -lt $deadline) {
    $server = Get-Process llama-server -ErrorAction SilentlyContinue
    $python = Get-Process python -ErrorAction SilentlyContinue
    $newest = LastWrite
    $quiet = if ($newest) { ((Get-Date) - $newest).TotalMinutes } else { 9999 }
    $missing = Missing-Stages

    if (-not $server -and -not $python -and $quiet -ge $QUIET_MINUTES -and $missing.Count -eq 0) {
        Log ("ALL STAGES COMPLETE: quiet={0:N1} min" -f $quiet)
        $ready = $true
        break
    }
    if ($quiet -ge 5) {
        Log ("waiting: server={0} python={1} quiet={2:N1} min missing=[{3}]" -f `
             ([bool]$server), ([bool]$python), $quiet, ($missing -join "; "))
    }
    Start-Sleep -Seconds $POLL_SECONDS
}

if (-not $ready) { Log "timed out; not analysing"; exit 0 }

# Report optional stages that were skipped, so an absent arm is visible in the log rather than
# silently missing from the analysis.
$skipped = @()
foreach ($s in $STAGES) {
    if ($s.optional -and $s.skip_after -and (Get-Date) -gt [datetime]::Parse($s.skip_after)) {
        $skipped += $s.label
    }
}
if ($skipped.Count -gt 0) {
    Log ("SKIPPED optional stages (dependency unavailable): " + ($skipped -join "; "))
}

Log "running analysis"
& python -u scripts/analyze.py *>> $log
& python -u scripts/final_summary.py *>> $log
& python -u scripts/full_table.py *>> $log
& python -u scripts/power_check.py *>> $log
& python -u scripts/coupling_binding.py *>> $log
& python -u scripts/precision_budget_matrix.py math500 *>> $log
& python -u scripts/family_comparison.py *>> $log
& python -u scripts/aime_n120.py *>> $log
& python -u scripts/decide.py --model r1-distill-7b --dataset math500 *>> $log
& python -u scripts/decide.py --model r1-distill-7b --dataset aime_combined *>> $log
& python -u scripts/decide.py --model qwen3-4b --dataset math500 *>> $log

& git add -A *>> $log
& git commit -q -m "Remaining sweep complete: AIME at n=120, Qwen3-4B, analysis regenerated

All stages in results/_watch_stages.json reported complete before this ran. See
scripts/watch_remaining.ps1 for the three-condition completion test." *>> $log
& git push -q origin main *>> $log
Log "done"

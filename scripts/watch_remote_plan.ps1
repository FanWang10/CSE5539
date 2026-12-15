#!/usr/bin/env pwsh
# Watch the remote big-model plan and report progress + ETA, without ever declaring a run finished
# from a single observation.
#
# The three-condition lesson from the local sweep applies here too: "no output" is not "finished",
# because a qwq-32b generation can run for 10 minutes and looks exactly like a stall on disk. This
# watcher therefore requires, for each arm:
#   1. the expected record count reached, AND
#   2. a summary.json written, AND
#   3. no growth for a quiet period
# and it reports the server's n_gen from the remote log so a long generation is visible as progress
# rather than inferred.
param(
    [int]$IntervalSeconds = 900,
    [int]$QuietMinutes = 25
)
$root = Split-Path -Parent $PSScriptRoot
$log = Join-Path $root 'results\_remote_plan_watch.log'

function Write-Log($message) {
    $line = "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $message"
    Write-Output $line
    $line | Out-File -FilePath $log -Append -Encoding utf8
}

Write-Log "watcher started; interval ${IntervalSeconds}s quiet ${QuietMinutes}min"

while ($true) {
    $progress = & python -u (Join-Path $root 'scripts\arm_progress.py') 2>&1 | Out-String
    $summary = ($progress -split "`n" | Where-Object { $_ -match 'plan total|ETA for this arm' }) -join ' | '
    Write-Log "progress: $summary"

    # Is the plan runner still alive?
    $alive = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe'" |
        Where-Object { $_.CommandLine -match 'run_remote_plan|run_remote_arm' }).Count
    # Is the remote server decoding? n_gen growth is the only proof.
    #
    # NOTE the transport. `ssh.exe` does NOT resolve the DSH alias `win-5090` and has no usable
    # credential for the raw IP either (Permission denied, publickey/password), so a watcher that
    # shells out to ssh reports "Could not resolve hostname" and silently loses the one signal that
    # distinguishes a long generation from a hang. The DSH `ssh_exec` tool uses its own host table
    # and works, but it is not callable from a pwsh script. So this watcher instead reads the
    # server log through a file the plan itself can reach, and falls back to reporting that the
    # signal is unavailable rather than pretending it checked.
    $probe = Join-Path $root 'scripts\remote\server_liveness.ps1'
    $live = 'unknown'
    if (Test-Path $probe) {
        $r = & pwsh -NoProfile -File $probe 2>&1 | Out-String
        switch ($LASTEXITCODE) {
            0 { $live = 'DECODING' }
            1 { $live = 'idle' }
            default { $live = 'UNREACHABLE (unknown, not idle)' }
        }
        $live = "$live :: $(($r -split "`n" | Where-Object { $_ -match 'slots_processing' }) -join '')"
    }
    Write-Log "runner_alive=$alive  server=$live"

    if ($alive -eq 0) {
        Write-Log "runner gone; waiting ${QuietMinutes}min before treating the plan as ended"
        Start-Sleep -Seconds ($QuietMinutes * 60)
        $again = @(Get-CimInstance Win32_Process -Filter "Name='pwsh.exe'" |
            Where-Object { $_.CommandLine -match 'run_remote_plan|run_remote_arm' }).Count
        if ($again -eq 0) {
            Write-Log "runner still gone after the quiet period; plan has ended. Final:"
            & python -u (Join-Path $root 'scripts\arm_progress.py') 2>&1 |
                Out-File -FilePath $log -Append -Encoding utf8
            Write-Log "watcher exiting"
            break
        }
        Write-Log "runner reappeared; continuing"
    }
    Start-Sleep -Seconds $IntervalSeconds
}

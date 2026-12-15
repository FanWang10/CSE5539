$ErrorActionPreference = "Continue"
# Watchdog: when the running experiment suite finishes, launch suite_phase2.ps1 and then
# suite_phase3_hard.ps1, so the GPU does not sit idle.
#
# Idle detection is deliberately conservative. "No llama-server and no python" is NOT
# enough on its own: the runner stops its server between budget groups and between arms, so
# there are real gaps with no server and no python process, and treating one of those as
# "finished" would launch a second suite into a machine that is still busy. The check
# therefore also requires that no generations.jsonl has been written for a sustained quiet
# period, which is the signal that actually distinguishes "between arms" from "done".
#
# Safety net: suite_phase2.ps1 and suite_phase3_hard.ps1 both refuse to start while a
# llama-server is alive, so even a mistaken launch here aborts rather than doubling up.

$logDir = "results"
$log = Join-Path $logDir "_watchdog.log"
function Log($m) { "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m | Tee-Object -FilePath $log -Append }

$quietMinutes = 10      # no new generation for this long means the suite is done
$pollSeconds = 60
$deadline = (Get-Date).AddHours(10)

Log "watchdog started; waits for $quietMinutes min of generation silence, not just an idle port"

function LastGenerationWrite {
  $newest = $null
  Get-ChildItem $logDir -Directory -ErrorAction SilentlyContinue | ForEach-Object {
    $g = Join-Path $_.FullName "generations.jsonl"
    if (Test-Path $g) {
      $t = (Get-Item $g).LastWriteTime
      if ($null -eq $newest -or $t -gt $newest) { $newest = $t }
    }
  }
  return $newest
}

$ready = $false
while ((Get-Date) -lt $deadline) {
  $server = Get-Process llama-server -ErrorAction SilentlyContinue
  $python = Get-Process python -ErrorAction SilentlyContinue
  $newest = LastGenerationWrite
  $quietFor = if ($newest) { ((Get-Date) - $newest).TotalMinutes } else { 999 }

  if (-not $server -and -not $python -and $quietFor -ge $quietMinutes) {
    Log ("idle confirmed: no server, no python, no generation for {0:N1} min" -f $quietFor)
    $ready = $true
    break
  }

  if ($server -or $python) {
    Log ("busy: server={0} python={1} last_generation={2:N1} min ago" -f `
      ([bool]$server), ([bool]$python), $quietFor)
  }
  Start-Sleep -Seconds $pollSeconds
}

if (-not $ready) {
  Log "watchdog timed out after 10 hours; not launching the remaining phases"
  exit 0
}

Log "starting suite_phase2.ps1"
& pwsh -NoProfile -File "scripts/suite_phase2.ps1" *>> (Join-Path $logDir "_phase2_console.log")
Log "suite_phase2.ps1 returned with exit code $LASTEXITCODE"

# Phase 3 re-runs the signal and the adaptive method on hard item sets, where the model
# actually fails often enough for the difficulty signal to be measurable at all. It guards
# itself against a live server, so if phase 2 left one behind this simply aborts and the
# log says so rather than starting a second server and exhausting RAM.
Log "starting suite_phase3_hard.ps1"
& pwsh -NoProfile -File "scripts/suite_phase3_hard.ps1" *>> (Join-Path $logDir "_phase3_console.log")
Log "suite_phase3_hard.ps1 returned with exit code $LASTEXITCODE"

Log "all chained suites finished"

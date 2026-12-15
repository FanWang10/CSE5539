$ErrorActionPreference = "Continue"
# Chain phase 3 (hard item sets) after phase 2 finishes.
#
# Idle detection is deliberately conservative. The runner stops its server between budget
# groups and between arms, so "no llama-server and no python" occurs while work is still in
# progress; treating that as finished would launch a second suite into a busy machine. The
# primary signal is therefore sustained silence in generations.jsonl, and the quiet threshold
# is set well above the longest inter-arm gap observed (a server restart plus a fresh
# generation start, which is under two minutes).
#
# Safety net: suite_phase3_hard.ps1 refuses to start while a llama-server is alive, so even a
# mistaken launch aborts rather than doubling up on the GPU and the 30 GB of RAM.

$logDir = "results"
$log = Join-Path $logDir "_watchdog_phase3.log"
function Log($m) { "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m | Tee-Object -FilePath $log -Append }

$quietMinutes = 20
$pollSeconds = 120
$deadline = (Get-Date).AddHours(14)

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

Log "phase-3 watchdog started; threshold = $quietMinutes min of generation silence"
$ready = $false
while ((Get-Date) -lt $deadline) {
  $server = Get-Process llama-server -ErrorAction SilentlyContinue
  $python = Get-Process python -ErrorAction SilentlyContinue
  $newest = LastGenerationWrite
  $quiet = if ($newest) { ((Get-Date) - $newest).TotalMinutes } else { 9999 }

  if (-not $server -and -not $python -and $quiet -ge $quietMinutes) {
    Log ("idle confirmed: server={0} python={1} quiet={2:N1} min" -f ([bool]$server), ([bool]$python), $quiet)
    $ready = $true
    break
  }
  if ($quiet -ge 5) {
    Log ("waiting: server={0} python={1} quiet={2:N1} min" -f ([bool]$server), ([bool]$python), $quiet)
  }
  Start-Sleep -Seconds $pollSeconds
}

if (-not $ready) {
  Log "timed out after 14 hours without confirming idle; not launching phase 3"
  exit 0
}

Log "starting suite_phase3_hard.ps1"
& pwsh -NoProfile -File "scripts/suite_phase3_hard.ps1" *>> (Join-Path $logDir "_phase3_console.log")
Log "suite_phase3_hard.ps1 returned with exit code $LASTEXITCODE"

Log "analysis after phase 3"
& python -u scripts/analyze.py *>> (Join-Path $logDir "_phase3_console.log")
& python -u scripts/test_signal_significance.py *>> (Join-Path $logDir "_phase3_console.log")
Log "phase-3 chain complete"

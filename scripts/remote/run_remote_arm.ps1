<#
  Run one experiment arm on the RTX 5090 and resume automatically if llama-server dies.

  Why this exists: the remote llama-server has been observed to exit mid-arm with code 1 and
  nothing useful in its own log (2026-10-03, question 16 of a QwQ-32B arm; the box also runs
  Killer network services, MSI Afterburner and reports corrected WHEA errors, none of which
  coincided with the exit). Without this wrapper a crash loses the whole arm, because
  run_experiment.py aborts with exit 3 and deliberately writes no summary.json -- an arm whose
  server died has no valid aggregate. With the wrapper each crash costs only the questions that
  were in flight.

  The same retry also absorbs a *machine*-level outage, because the host was observed to
  reboot mid-arm: sshd stopped answering while RustDesk's listener stayed up, and the box came
  back with only its auto-start services. `server.start()` then fails over SSH, which is also
  exit 3, so the loop below waits and tries again. That is why the attempt budget is generous
  and the interval is 30 s rather than 10 s.

  --resume is only supported for greedy and fixed; sc and adaptive synthesise a per-question
  record from several traces and are refused rather than guessed at. For those modes a crash
  still costs the arm, and this script says so instead of silently producing a short run.

  Two exit codes matter, and they mean opposite things:

    3  transient -- the server died, or the host could not be reached. Wait and resume.
    4  permanent -- the host is missing its llama.cpp runtime, its launcher, or the model.
       run_experiment.py checks all three before starting anything and raises
       RemoteSetupError, which is deliberately NOT converted into the retryable 3. Retrying
       cannot help: on 2026-10-03 the host came back from a reboot without
       C:\Users\taco\llama.cpp and this loop spent its entire 20-attempt budget on an scp
       into a directory that was never coming back, while every message said "llama-server
       died mid-arm".

  Anything that is not 3 is treated as permanent below, which is the safe default.

  Usage:
    .\run_remote_arm.ps1 -Mode greedy -Model qwq-32b -Limit 30 -Extra '--max-tokens 16384 --answer-cap 3000'
    .\run_remote_arm.ps1 -Mode fixed -Model qwq-32b -Extra '--budgets 1024,2048,4096'

  -Extra is ONE string split on whitespace, not a string array. `pwsh -File` cannot bind an
  array parameter from the command line -- it arrives as a single element with the commas and
  quotes still in it, which python then rejects as an unrecognised argument. Splitting on
  whitespace keeps values that legitimately contain commas (`--budgets 1024,2048,4096`) intact.
#>
param(
    [Parameter(Mandatory = $true)][string]$Mode,
    [Parameter(Mandatory = $true)][string]$Model,
    [string]$Dataset = 'math500',
    [int]$Limit = 30,
    [string]$Extra = '',
    [int]$MaxAttempts = 20,
    [int]$RetrySeconds = 30,
    [string]$OutputName = ''
)

$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path

# --resume needs a STABLE output directory across invocations, and a fresh timestamp cannot
# give one. When a name is supplied (a plan does), reuse the directory from an earlier attempt
# at the same arm; otherwise fall back to a timestamp, which is right for a one-off.
#
# The name must keep the results/ convention "<YYYYMMDD-HHMMSS>_<mode>_<model>_<dataset>",
# because scripts/analyze.py parses that with a regex to label a run. A name that does not
# parse is not fatal -- analyze.py falls back to metadata.json -- but the label is lost.
if ($OutputName) {
    # A directory carrying REJECTED.md is an invalidated measurement, and scripts/analyze.py
    # skips any run directory that has one. Adopting such a directory as the home of a new
    # attempt would therefore produce valid data that the analysis silently excludes -- which
    # is what happened on 2026-10-05: the plan reused a run that had been rejected for a missing
    # llama.cpp install, overwrote its metadata, and left the marker in place.
    $existing = Get-ChildItem (Join-Path $repo 'results') -Directory -ErrorAction SilentlyContinue |
                Where-Object { $_.Name -like "*_$OutputName" } |
                Where-Object { -not (Test-Path (Join-Path $_.FullName 'REJECTED.md')) } |
                Sort-Object Name -Descending | Select-Object -First 1
    if ($existing) {
        $out = $existing.FullName
        Write-Output "reusing existing output directory: $($existing.Name)"
    } else {
        $stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmss')
        $out = Join-Path $repo "results\${stamp}_$OutputName"
    }
} else {
    $stamp = (Get-Date).ToUniversalTime().ToString('yyyyMMdd-HHmmss')
    $out = Join-Path $repo "results\${stamp}_${Mode}_${Model}_${Dataset}"
}

$resumable = @('greedy', 'fixed') -contains $Mode
$attempts = if ($resumable) { $MaxAttempts } else { 1 }

# --resume belongs on the FIRST attempt too, whenever this arm is picking up a directory that
# already holds generations. Gating it on `attempt -gt 1` meant that reusing a directory did
# nothing on the first pass: `skipped` stayed empty, every question was pending, and a budget
# that was already 120/120 complete was re-run from scratch.
#
# Measured on 2026-10-06: the fixed qwq-32b arm had B=128 complete and B=256 half done; the
# re-run started B=128 from question 1 again. It was stopped before it wrote anything, so no
# duplicates landed -- but it would have appended 120 duplicate (budget, question) records and
# inflated that budget's n.
#
# Reuse of a populated directory IS the evidence that there is prior state, and --resume is
# precisely "skip what is already there". The two conditions are the same condition.
$hasPrior = Test-Path (Join-Path $out 'generations.jsonl')

$base = @(
    '-u', (Join-Path $repo 'scripts\run_experiment.py'),
    '--remote', '--mode', $Mode, '--model', $Model, '--dataset', $Dataset,
    '--limit', "$Limit", '--output', $out
)
if ($Extra.Trim()) { $base += ($Extra.Trim() -split '\s+') }
if ($resumable -and $hasPrior) {
    $base += '--resume'
    Write-Output "prior generations found: running with --resume from the first attempt"
}

for ($attempt = 1; $attempt -le $attempts; $attempt++) {
    # From the second attempt onward, resume is right whether or not the directory started out
    # populated: the previous attempt in this same loop may have written records of its own.
    $cmd = if ($attempt -gt 1 -and $base -notcontains '--resume') { $base + '--resume' } else { $base }
    Write-Output "===== attempt $attempt/$attempts   output: $out ====="
    & python @cmd
    $code = $LASTEXITCODE
    if ($code -eq 0) {
        Write-Output "ARM COMPLETE: $out"
        exit 0
    }
    if ($code -ne 3) {
        $why = if ($code -eq 4) { "the remote host is not set up (missing runtime/launcher/model)" }
               else { "not a server death" }
        Write-Output "ARM FAILED permanently (exit $code): $why"
        Write-Output "  output: $out"
        Write-Output "  Fix the host, then re-run -- --resume makes that free."
        exit $code
    }
    Write-Output "llama-server died mid-arm (exit 3); resuming in $RetrySeconds s"
    Start-Sleep -Seconds $RetrySeconds
}

Write-Output "GAVE UP after $attempts attempts. Partial data in $out (no summary.json)."
exit 3

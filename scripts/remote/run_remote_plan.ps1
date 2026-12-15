<#
  Run a list of remote arms in sequence on the RTX 5090, each through the retry wrapper.

  This is the "when the host comes back, get on with it" entry point. A plan is a JSON array
  of arms; each is handed to run_remote_arm.ps1, which supplies the retry-and-resume loop.
  Because every arm has a stable output name, re-running this script at any time continues
  from what already exists instead of starting over -- which matters on a host that has been
  observed to drop mid-arm three times and to reboot once.

  Plans live in scripts/remote/plans/. The default is big-models.json.

  A plan entry:
    { "label":  human-readable, printed as a header
      "name":   stable output suffix, "<mode>_<model>_<dataset>" so results/ still parses
      "mode":   greedy | fixed | sc | adaptive
      "model":  a key in scripts/models.py
      "dataset":a key in run_experiment.DATASETS
      "limit":  questions
      "extra":  ONE whitespace-split string of further run_experiment.py flags }

  Usage:
    .\run_remote_plan.ps1 -DryRun                       # show the commands, run nothing
    .\run_remote_plan.ps1                               # the default plan
    .\run_remote_plan.ps1 -Plan .\plans\my-plan.json
#>
param(
    [string]$Plan = (Join-Path $PSScriptRoot 'plans\big-models.json'),
    [int]$MaxAttempts = 20,
    [int]$RetrySeconds = 30,
    [switch]$DryRun
)

$runner = Join-Path $PSScriptRoot 'run_remote_arm.ps1'
if (-not (Test-Path $Plan)) { Write-Output "no such plan: $Plan"; exit 2 }
if (-not (Test-Path $runner)) { Write-Output "missing runner: $runner"; exit 2 }

$entries = @(Get-Content $Plan -Raw | ConvertFrom-Json)
if ($entries.Count -eq 0) { Write-Output "plan is empty: $Plan"; exit 2 }

Write-Output "plan  : $Plan"
Write-Output "arms  : $($entries.Count)"
Write-Output "runner: $runner"
if ($DryRun) { Write-Output "DRY RUN -- nothing will be launched" }

$outcomes = @()

foreach ($entry in $entries) {
    Write-Output ""
    Write-Output ("#" * 78)
    Write-Output "# $($entry.label)"
    Write-Output ("#" * 78)

    $cmd = @(
        '-NoProfile', '-File', $runner,
        '-Mode', $entry.mode, '-Model', $entry.model, '-Dataset', $entry.dataset,
        '-Limit', "$($entry.limit)",
        '-MaxAttempts', "$MaxAttempts", '-RetrySeconds', "$RetrySeconds"
    )
    if ($entry.name) { $cmd += @('-OutputName', $entry.name) }
    if ($entry.extra) { $cmd += @('-Extra', $entry.extra) }

    if ($DryRun) {
        Write-Output ("pwsh " + ($cmd -join ' '))
        continue
    }

    & pwsh @cmd
    $code = $LASTEXITCODE
    $outcomes += [pscustomobject]@{ Label = $entry.label; Exit = $code }

    if ($code -eq 0) { continue }
    if ($code -eq 3) {
        # The retry loop already spent its whole budget on this arm, so the host is not
        # reachable or not staying up. Starting the next arm would repeat the same wait.
        Write-Output ""
        Write-Output "PLAN ABORTED after '$($entry.label)'."
        Write-Output "Exit 3 means the retry loop exhausted $MaxAttempts attempts, each waiting"
        Write-Output "$RetrySeconds s -- so the host is down rather than merely flaky. Check it"
        Write-Output "before re-running; this script resumes, so nothing already done is repeated."
        break
    }
    Write-Output "arm exited $code (not a server death); moving to the next arm"
}

if (-not $DryRun) {
    Write-Output ""
    Write-Output "=== plan summary ==="
    if ($outcomes.Count -eq 0) { Write-Output "  (nothing ran)" }
    foreach ($o in $outcomes) { Write-Output ("  {0,-50} exit={1}" -f $o.Label, $o.Exit) }
    Write-Output ""
    Write-Output "Re-run the same command at any time: each arm reuses its own output directory,"
    Write-Output "and --resume skips every (budget, question) pair that already produced a real"
    Write-Output "generation. Questions the runner failed to ask are asked again."
}

# Run the temperature arms BEFORE the third seed.
#
# WHY REORDER. The original queue was: seed9109-fixed, seed9109-greedy, seed1123-fixed, seed1123-greedy,
# tempT03, tempT09. Two deliverables sit at the END of that order, and one sits at the start:
#
#   item 3 (replicate seeds) completes when seed9109-greedy finishes -- that gives a SECOND complete seed
#   (fixed + unbudgeted), enough to compute a within-seed saving.
#   item 4 (a temperature point) is entirely in arms 5 and 6.
#
# A third seed (1123) is upside, not a requirement: two complete seeds is what "replicate" needs. So if the
# run is interrupted, the loss should fall on the optional arm rather than on a deliverable. This script
# runs the temperature arms first and the third seed last.
#
# Each arm is skipped when its output directory already exists with a summary, so this is safe to run after
# the earlier queue has produced arm 2.

$ErrorActionPreference = "Stop"

# ONE level up from scripts\, which is the repository root. The first version wrote
#   Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
# and climbed to the PARENT OF THE REPOSITORY, so every arm died with
#   can't open file 'C:\Users\WANGZ\Documents\GitHub\scripts\run_experiment.py'
# The relative paths in this script all assume the repo root, so a wrong cwd is fatal but not obvious --
# it looks like a missing file rather than a wrong directory. Hence the assertion below.
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path "scripts\run_experiment.py")) {
    throw "not in the repository root: cwd is '$((Get-Location).Path)' and scripts\run_experiment.py is absent"
}
Write-Output "working directory: $((Get-Location).Path)"

function Have-Arm([string]$pattern) {
    $d = Get-ChildItem results -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match $pattern }
    foreach ($x in $d) { if (Test-Path (Join-Path $x.FullName "summary.json")) { return $true } }
    return $false
}

function Run-Arm([string]$name, [string[]]$runArgs) {
    Write-Output ""
    Write-Output "===== $name ====="
    $common = @("scripts/run_experiment.py") + $runArgs
    & python -u @common 2>&1 | ForEach-Object { "  $_" }
    Write-Output "===== $name finished (exit $LASTEXITCODE) ====="
}

# Do not start until the previous arm has actually finished; the server is single-GPU.
$running = Get-Process llama-server -ErrorAction SilentlyContinue
if ($running) {
    Write-Output "an arm is still running (llama-server pid $($running.Id)); waiting for it to exit"
    while (Get-Process llama-server -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 30 }
    Write-Output "previous arm finished"
}

$base = @("--model", "r1-distill-7b", "--dataset", "math500", "--limit", "120",
          "--answer-cap", "40000", "--max-tokens", "16384")

# ---- item 4 first: the temperature point, at the operating point the paper recommends ----
if (-not (Have-Arm "tempT03")) {
    Run-Arm "tempT03 (B=256, T=0.3)" ($base + @("--mode", "fixed", "--budgets", "256",
        "--seed", "7781", "--temperature", "0.3", "--output", "results/tempT03-b256"))
}
if (-not (Have-Arm "tempT09")) {
    Run-Arm "tempT09 (B=256, T=0.9)" ($base + @("--mode", "fixed", "--budgets", "256",
        "--seed", "7781", "--temperature", "0.9", "--output", "results/tempT09-b256"))
}

# ---- then the optional third seed ----
if (-not (Have-Arm "seed1123.*fixed")) {
    Run-Arm "seed1123 fixed" ($base + @("--mode", "fixed", "--budgets", "128,256,512",
        "--seed", "1123", "--temperature", "0.6", "--output", "results/seed1123-fixed"))
}
if (-not (Have-Arm "seed1123.*greedy")) {
    Run-Arm "seed1123 greedy (unbudgeted)" ($base + @("--mode", "greedy", "--budgets", "1024,2048,4096",
        "--seed", "1123", "--temperature", "0.6", "--output", "results/seed1123-greedy"))
}

Write-Output ""
Write-Output "follow-up queue complete"

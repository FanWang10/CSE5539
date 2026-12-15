#!/usr/bin/env pwsh
# Run the follow-up noise-floor arms sequentially, waiting for the GPU between them.
#
# WHY THE TIMEOUT IS LONG. N1 (qwen3-4b, B=256) produces ~3,800 tokens per trace - reasoning 256
# plus an answer channel of ~3,500, because the thinking cap binds only the thinking channel - at
# ~100 s per trace. 480 traces is therefore many hours, not the ~3 h a token-rate estimate
# suggested. The first version of this script waited 300/400 minutes, which would have expired
# mid-N1 and SILENTLY SKIPPED both follow-ups: the same failure shape as a watcher that declares a
# running sweep finished. The wait is now effectively unbounded (24 h), because the cost of waiting
# is a sleeping process and the cost of expiring early is a missing measurement.
#
# Arms, in order, each claiming the port only when the previous has released it:
#   N2  qwen3-4b      B=2048 - same family, loose budget: separates the family effect from the
#                             budget effect
#   N3  r1-distill-7b B=256  - the same budget as N1, for a like-for-like cross-family comparison

$ErrorActionPreference = "Continue"
$root = "C:\Users\WANGZ\Documents\GitHub\CSE5539"
Set-Location $root

function Wait-GpuFree {
    param([int]$MaxMinutes = 1440)
    $deadline = (Get-Date).AddMinutes($MaxMinutes)
    while ((Get-Date) -lt $deadline) {
        if (-not (Get-Process llama-server -ErrorAction SilentlyContinue)) {
            # Give the previous runner time to exit and release the port as well.
            Start-Sleep -Seconds 30
            if (-not (Get-Process llama-server -ErrorAction SilentlyContinue)) { return $true }
        }
        Start-Sleep -Seconds 60
    }
    return $false
}

Write-Output "[$(Get-Date -Format 'HH:mm:ss')] queue started; waiting for N1 to release the GPU"

# --- N2 ---------------------------------------------------------------------------------------
if (Wait-GpuFree) {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] === N2: qwen3-4b SC at B=2048 (loose regime) ==="
    python -u scripts/run_experiment.py --mode sc --model qwen3-4b --dataset math500 `
        --budget 2048 --samples 4 --limit 120 --seed 7781 --temperature 0.6 `
        --answer-cap 40000 --max-tokens 16384 2>&1 | Select-Object -Last 25
}
else {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] N2 SKIPPED: GPU never freed within 24h"
}

# --- N3 ---------------------------------------------------------------------------------------
if (Wait-GpuFree) {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] === N3: r1-distill-7b SC at B=256 (tight regime) ==="
    python -u scripts/run_experiment.py --mode sc --model r1-distill-7b --dataset math500 `
        --budget 256 --samples 4 --limit 120 --seed 7781 --temperature 0.6 `
        --answer-cap 40000 --max-tokens 16384 2>&1 | Select-Object -Last 25
}
else {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] N3 SKIPPED: GPU never freed within 24h"
}

# --- F1: the fine budget grid, which decides whether the diagnostic is usable -------------------
#
# The budget-binding diagnostic (docs/WHAT_TO_BUILD.md) proposes reading the answer-channel share at
# the deployment budget and comparing it against the loose-regime value. Whether that is a STOPPING
# criterion or only an after-the-fact explanation depends on one unmeasured thing: does rho approach
# rho_loose monotonically as the budget rises, or jump? At the existing grid we cannot tell, because
# the distance ratio between adjacent budgets is 2x.
#
# This runs a FINE grid, 64 to 768 in eight steps, which brackets the region where the cap stops
# binding. Only the budgets below ~768 matter: at B=512 the measured answer share is still 78-85%, so
# rho_loose is far away and nothing above 768 can add information. Running the full range at 2x steps
# would cost three times as much and answer nothing extra.
#
# The 4B is chosen over the 7B because the 4B's trace is longer at a given budget (answer channel
# 3,538 against 1,779 at comparable points), so its rho is further from rho_loose and the approach is
# easier to resolve.
if (Wait-GpuFree) {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] === F1: qwen3-4b fine budget grid 64..768 ==="
    python -u scripts/run_experiment.py --mode fixed --model qwen3-4b --dataset math500 `
        --budgets 64,96,128,192,256,384,512,768 --limit 120 --seed 7781 --temperature 0.6 `
        --answer-cap 40000 --max-tokens 16384 2>&1 | Select-Object -Last 30
}
else {
    Write-Output "[$(Get-Date -Format 'HH:mm:ss')] F1 SKIPPED: GPU never freed within 24h"
}

Write-Output "[$(Get-Date -Format 'HH:mm:ss')] === the floor across all arms ==="
python -u scripts/noise_floor.py 2>&1 | Select-Object -Last 18
Write-Output "[$(Get-Date -Format 'HH:mm:ss')] queue finished"

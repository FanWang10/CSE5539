# Sequential local replications: extra seeds for the headline arms, then a temperature sweep.
#
# WHY LOCAL AND NOT OSC. These are REPLICATIONS of arms that were produced by llama.cpp with a
# server-side --reasoning-budget. Running them on OSC's vLLM would swap the engine at the same time as
# the seed, so a difference could not be attributed to the seed -- it would be the cross-engine hazard
# this project already documents (a remote arm differed from its local twin by three questions). A
# replication has to hold the engine fixed, so it runs where the original ran.
#
# WHAT IS REPLICATED. The paper's headline operating point is R1-Distill-7B at B=256: 85.8% accuracy at
# 1,914 tokens against 85.8% unbudgeted at 3,378, i.e. 43% of tokens for no measurable accuracy cost.
# That rests on seed 7781 alone. Two more seeds are added here, plus the unbudgeted reference each time
# so the saving is computed within a seed rather than across seeds.
#
# TEMPERATURE. B=256 at T=0.3 and T=0.9 against the existing T=0.6, to show the operating point is not an
# artifact of one sampling temperature.
#
# ORDER: the arms needed for the seed claim first, so if this is interrupted the headline result is the
# part that got strengthened.

$ErrorActionPreference = "Continue"
Set-Location "C:\Users\WANGZ\Documents\GitHub\CSE5539"

$runs = @(
    @{ name = "seed9109-fixed";   seed = 9109; mode = "fixed";  budgets = "128,256,512"; temp = 0.6 },
    @{ name = "seed9109-greedy";  seed = 9109; mode = "greedy"; budgets = "1024,2048,4096"; temp = 0.6 },
    @{ name = "seed1123-fixed";   seed = 1123; mode = "fixed";  budgets = "128,256,512"; temp = 0.6 },
    @{ name = "seed1123-greedy";  seed = 1123; mode = "greedy"; budgets = "1024,2048,4096"; temp = 0.6 },
    @{ name = "tempT03-fixed";    seed = 7781; mode = "fixed";  budgets = "256"; temp = 0.3 },
    @{ name = "tempT09-fixed";    seed = 7781; mode = "fixed";  budgets = "256"; temp = 0.9 }
)

$log = "results\_local_replication.log"
"replication run started $(Get-Date -Format o)" | Out-File -FilePath $log -Encoding utf8

$i = 0
foreach ($r in $runs) {
    $i++
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    $out = "results/${stamp}_$($r.mode)_r1-distill-7b_math500_$($r.name)"
    $line = "`n[$i/$($runs.Count)] $($r.name): mode=$($r.mode) budgets=$($r.budgets) seed=$($r.seed) T=$($r.temp)"
    Write-Output $line
    $line | Out-File -FilePath $log -Encoding utf8 -Append

    $runArgs = @(
        "-u", "scripts/run_experiment.py",
        "--mode", $r.mode,
        "--model", "r1-distill-7b",
        "--dataset", "math500",
        "--budgets", $r.budgets,
        "--limit", "120",
        "--seed", "$($r.seed)",
        "--temperature", "$($r.temp)",
        "--answer-cap", "40000",
        "--output", $out
    )
    # Each invocation spawns its own llama-server, so these must stay sequential -- the card is 12 GB and
    # one server already occupies ~10 of it.
    & python @runArgs 2>&1 | Tee-Object -FilePath $log -Append
    $code = $LASTEXITCODE
    "  exit=$code" | Out-File -FilePath $log -Encoding utf8 -Append
    Write-Output "  exit=$code"
}
"`nreplication run finished $(Get-Date -Format o)" | Out-File -FilePath $log -Encoding utf8 -Append

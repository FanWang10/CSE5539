$ErrorActionPreference = "Continue"
# Phase 2. Run this AFTER suite_7b.ps1 finishes -- it refuses to start while another
# llama-server is alive, because two servers exhaust system RAM on this machine.
#
# Contents:
#   1. adaptive with the PLAIN allocator direction, alpha 0.75. --invert-length is
#      deliberately NOT passed here: the permutation test showed the feature direction is
#      not statistically established (p>0.13 for every feature), and inverting a noisy
#      feature spends budget on the easiest questions while looking principled.
#   2. that same allocator with --ablate alloc-only, to isolate allocation from consensus
#   3. a step-level stopping arm (consensus AND stabilised step entropy)
#   4. a matched SC@N control at B=1024, the budget the allocator mostly picks
#   5. the second model family (Qwen3-4B): greedy, fixed grid, SC@N, adaptive

$busy = Get-Process llama-server -ErrorAction SilentlyContinue
if ($busy) {
  Write-Output "ABORT: llama-server already running (pid $($busy.Id -join ', '))."
  Write-Output "Another experiment is in flight; wait for it to finish, then re-run this script."
  exit 1
}
Start-Sleep -Seconds 3

$common = @(
  "--model", "r1-distill-7b",
  "--dataset", "math500",
  "--limit", "30",
  "--max-tokens", "16384",
  "--answer-cap", "3000",
  "--timeout", "1800"
)

Write-Output "########## 1/5 adaptive, PLAIN direction (invert-length is NOT established) ##########"
python -u scripts/run_experiment.py --mode adaptive @common `
  --samples 4 --probe-budget 4096 --ablate full `
  --alpha 0.75

Write-Output "`n########## 2/5 adaptive, ALLOC-ONLY ablation (single trace, no consensus) ##########"
# The attribution test. One trace per question, budget chosen by the allocator from that same
# rollout, no probe overhead and no early stopping. Compared against fixed-B it isolates what
# per-question allocation contributes; compared against stage 1 it isolates what the probe and
# trace consensus contribute.
python -u scripts/run_experiment.py --mode adaptive @common `
  --samples 4 --probe-budget 4096 --ablate alloc-only `
  --alpha 0.75

Write-Output "`n########## 2b/5 alloc-only with a CHEAP probe ##########"
# The probe budget interacts with the ablation in a way worth measuring rather than assuming.
# With --probe-budget 4096 the probe is a 4k rollout, but 17 of 30 questions allocate BELOW
# that, so those questions pay for a second trace and the 'allocation only' arm silently
# includes probe overhead it was meant to avoid. With a cheap probe most questions are
# allocated at or below it and the rollout is reused, so the arm measures allocation almost
# purely. Comparing 2 against 2b says how much the arm's cost is probe overhead rather than
# allocation, and whether a cheap probe still yields a usable difficulty signal.
python -u scripts/run_experiment.py --mode adaptive @common `
  --samples 4 --probe-budget 1024 --ablate alloc-only `
  --alpha 0.75

Write-Output "`n########## 3/5 adaptive, step-level stopping (consensus AND stable entropy) ##########"
# Requires BOTH answer-vote consensus and stabilised step entropy, which is the
# step-level criterion the proposal describes rather than answer agreement alone.
python -u scripts/run_experiment.py --mode adaptive @common `
  --samples 4 --probe-budget 4096 --ablate full `
  --alpha 0.75 `
  --stop-signal consensus+entropy --entropy-max 0.5

Write-Output "`n########## 3b/5 SC@N=4 at B=1024 - the MATCHED control ##########"
# Necessary for a fair read of the adaptive arm. The calibrated allocator mostly picks
# B=1024, but the only completed SC@N control used B=2048, so the adaptive arm cannot yet
# be separated from plain self-consistency at its own budget. This closes that gap.
python -u scripts/run_experiment.py --mode sc @common --samples 4 --budget 1024

# ---- second family ----
$qwen = @(
  "--model", "qwen3-4b",
  "--dataset", "math500",
  "--limit", "30",
  "--max-tokens", "16384",
  "--answer-cap", "3000",
  "--timeout", "1800"
)

Write-Output "`n########## 4/5 Qwen3-4B: greedy + fixed grid ##########"
python -u scripts/run_experiment.py --mode greedy @qwen
python -u scripts/run_experiment.py --mode fixed @qwen --budgets 1024,2048,4096

Write-Output "`n########## 5/5 Qwen3-4B: SC@N and adaptive ##########"
python -u scripts/run_experiment.py --mode sc @qwen --samples 4 --budget 2048
python -u scripts/run_experiment.py --mode adaptive @qwen --samples 4 --probe-budget 4096 `
  --alpha 0.75

Write-Output "`n########## signal validation + calibration + analysis ##########"
python -u scripts/validate_signal.py
python -u scripts/calibrate.py
python -u scripts/clean_results.py
python -u scripts/analyze.py
python -u scripts/plot_pareto.py

Write-Output "`n########## PHASE 2 COMPLETE ##########"

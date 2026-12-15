# Remote llama-server launcher for the RTX 5090 box (192.168.3.68, "win-5090").
#
# This script is what the Windows scheduled task `llama-dsr1-8b` actually runs. The task
# exists because a process started over an SSH session is killed when that session ends:
# `Start-Process` looks like it worked (the process is alive, /health answers) and then the
# port is gone a few seconds later. A scheduled task is not in sshd's job object.
#
# All configuration lives in remote_config.json beside this script, so the controlling
# machine rewrites one small file and restarts the task instead of re-registering it.
# `serve_budget.cmd` is a one-line shim that calls this script, kept so the task's action
# never has to change.
#
# The planning budget is a SERVER-LEVEL flag in llama.cpp, so one process serves exactly
# one budget. Anything that changes (budget, ctx, kv type, model, alias) requires a restart.

$ErrorActionPreference = 'Continue'
$root = $PSScriptRoot
$cfgPath = Join-Path $root 'remote_config.json'
$log = Join-Path $root 'srv.log'

function Note($message) {
    "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] $message" | Out-File -FilePath $log -Append -Encoding ascii
}

if (-not (Test-Path $cfgPath)) {
    Note "FATAL: missing $cfgPath"
    exit 1
}

try {
    $cfg = Get-Content $cfgPath -Raw | ConvertFrom-Json
} catch {
    Note "FATAL: cannot parse $cfgPath : $_"
    exit 1
}

if (-not (Test-Path $cfg.model)) {
    Note "FATAL: model not found: $($cfg.model)"
    exit 1
}

# Defaults mirror scripts/reasoning_client.py's LlamaServer.command() so a run moved to this
# box is parameter-for-parameter the same as a local one.
$budget = if ($null -ne $cfg.budget) { $cfg.budget } else { -1 }
$ctx    = if ($null -ne $cfg.ctx)    { $cfg.ctx }    else { 16384 }
$kv     = if ($cfg.kv)               { $cfg.kv }     else { 'f16' }
$port   = if ($null -ne $cfg.port)   { $cfg.port }   else { 1236 }
$alias  = if ($cfg.alias)            { $cfg.alias }  else { 'remote' }

# A quantized KV cache is NOT safe for this model family: q4_0 produced token salad and
# non-terminating runs on R1-Distill-7B (see HANDOFF.md 2.1). On a 32 GB card there is no
# reason to risk it, so f16 is the default and q4_0 is called out loudly.
if ($kv -ne 'f16') {
    Note "WARNING: kv=$kv is not f16. Quantized KV was measured to corrupt R1-distill output."
}

Note "starting budget=$budget ctx=$ctx kv=$kv port=$port alias=$alias"
Note "model=$($cfg.model)"

# Optional extra argv, e.g. --chat-template-kwargs '{"enable_thinking":true}' for models
# whose template defaults to non-thinking.
$extra = @()
if ($cfg.extra_args) { $extra = @($cfg.extra_args) }
if ($extra.Count -gt 0) { Note "extra=$($extra -join ' ')" }

# Environment for the server process. This exists because of a measured crash, not in case
# someone needs it later:
#
#   2026-10-06 06:38:53  llama-server exited with code -1073740791
#     CUDA error: invalid argument
#       current device: 0, in function ggml_cuda_graph_evaluate_and_capture
#       cudaGraphInstantiate(&graph->instance, graph->graph, 0, 0, 0)
#
# 0xC0000409 is STATUS_STACK_BUFFER_OVERRUN, i.e. a fast-fail, and it is the mechanism behind
# every "llama-server just vanished" that this project has spent hours chasing. Throughput had
# already collapsed to 0.5 tok/s before it fired, which is why the deaths looked like load.
#
# GGML_CUDA_DISABLE_GRAPHS is the supported way out and this build knows it: the string is
# present in ggml-cuda.dll. --no-cuda-graph, the obvious flag, does NOT exist in build 11368
# (it is rejected with "invalid argument"), so the environment variable is the only lever.
#
# CUDA graphs buy launch-overhead reduction, which matters least exactly where it is used here:
# one request at a time on a fast card. A few percent of throughput against a crash that costs
# an entire arm is not a close call.
$envMap = @{}
if ($cfg.env) { $cfg.env.PSObject.Properties | ForEach-Object { $envMap[$_.Name] = "$($_.Value)" } }
foreach ($k in $envMap.Keys) {
    Set-Item -Path "Env:$k" -Value $envMap[$k]
    Note "env: $k=$($envMap[$k])"
}

& (Join-Path $root 'llama-server.exe') `
    --model $cfg.model `
    --host 0.0.0.0 --port $port `
    --ctx-size $ctx --n-gpu-layers 99 --threads 8 `
    --cache-type-k $kv --cache-type-v $kv `
    --flash-attn on --jinja --reasoning-format deepseek `
    --parallel 1 --no-warmup --alias $alias `
    --reasoning-budget $budget @extra 2>&1 |
    Out-File -FilePath $log -Append -Encoding ascii

Note "llama-server exited with code $LASTEXITCODE"

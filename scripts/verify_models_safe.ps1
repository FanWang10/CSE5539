$ErrorActionPreference = "Continue"
# Re-verify the two Qwen3 subjects with an f16 KV cache, since quantized KV corrupted the
# R1-Distill 7B. Prints a short sample so degenerate output is visible, not just a number.

Get-Process llama-server -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 4

$be = "$env:USERPROFILE\.lmstudio\extensions\backends\llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
$exe = Join-Path $be "llama-server.exe"

$cases = @(
  @{ label = "qwen3-4b";  file = "qwen\qwen3-4b-gguf\Qwen3-4B-Q4_K_M.gguf";                          ctx = 16384 },
  @{ label = "qwen3-8b";  file = "lmstudio-community\Qwen3-8B-GGUF\Qwen3-8B-Q4_K_M.gguf";            ctx = 12288 },
  @{ label = "r1-distill-1.5b"; file = "unsloth\deepseek-r1-distill-qwen-1.5b-gguf\DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf"; ctx = 32768 }
)

foreach ($c in $cases) {
  $model = Join-Path "$env:USERPROFILE\.lmstudio\models" $c.file
  if (-not (Test-Path $model)) { Write-Output "SKIP $($c.label): missing"; continue }
  Write-Output "`n=== $($c.label)  ctx=$($c.ctx)  kv=f16 ==="

  $p = Start-Process -FilePath $exe -PassThru -WindowStyle Hidden -ArgumentList @(
    "--model", $model, "--host", "127.0.0.1", "--port", "1260",
    "--ctx-size", "$($c.ctx)", "--n-gpu-layers", "99", "--threads", "8",
    "--cache-type-k", "f16", "--cache-type-v", "f16",
    "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
    "--parallel", "1", "--no-warmup", "--alias", "probe"
  )

  $ready = $false
  for ($i = 0; $i -lt 300; $i++) {
    try { $r = Invoke-RestMethod "http://127.0.0.1:1260/health" -TimeoutSec 3; if ($r.status -eq "ok") { $ready = $true; break } } catch { Start-Sleep -Seconds 2 }
  }
  if (-not $ready) { Write-Output "  failed to load"; Stop-Process -Id $p.Id -Force; continue }

  Start-Sleep -Seconds 3
  $vram = (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples |
          Where-Object { $_.CookedValue -gt 100MB } | Sort-Object CookedValue -Descending | Select-Object -First 1
  $ram = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory / 1MB
  "  VRAM={0:N0} MB  freeRAM={1:N1} GB" -f ($vram.CookedValue / 1MB), $ram

  if ($ram -lt 1.5) { Write-Output "  free RAM too low, skipping generation"; Stop-Process -Id $p.Id -Force; Start-Sleep -Seconds 6; continue }

  $body = @{ model = "probe"; messages = @(@{ role = "user"; content = "What is 12 + 7? Answer with just the number." }); max_tokens = 200; temperature = 0.0 } | ConvertTo-Json -Depth 5
  $sw = [Diagnostics.Stopwatch]::StartNew()
  try {
    $resp = Invoke-RestMethod "http://127.0.0.1:1260/v1/chat/completions" -Method Post -ContentType "application/json" -Body $body -TimeoutSec 600
    $sw.Stop()
    $tokens = $resp.usage.completion_tokens
    "  {0:N1}s  tokens={1}  finish={2}  decode={3:N1} tok/s" -f $sw.Elapsed.TotalSeconds, $tokens, $resp.choices[0].finish_reason, ($tokens / $sw.Elapsed.TotalSeconds)
    $text = $resp.choices[0].message.content
    if (-not $text) { $text = $resp.choices[0].message.reasoning_content }
    Write-Output "  sample: $($text.Substring(0, [Math]::Min(120, $text.Length)))"
  } catch {
    Write-Output "  generation ERROR: $($_.Exception.Message)"
  }
  Stop-Process -Id $p.Id -Force
  Start-Sleep -Seconds 8
}

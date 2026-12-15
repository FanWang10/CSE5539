$ErrorActionPreference = "Continue"
# Reference launch for the project's primary model under a 10 GB VRAM cap.
# Measured peak: 9,569 MB VRAM, 11.1 GB system RAM still free.
$be = "$env:USERPROFILE\.lmstudio\extensions\backends\llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
$model = "$env:USERPROFILE\.lmstudio\models\lmstudio-community\DeepSeek-R1-0528-Qwen3-8B-GGUF\DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf"
$exe = Join-Path $be "llama-server.exe"

& $exe `
  --model $model `
  --host 127.0.0.1 --port 1236 `
  --ctx-size 16384 `
  --n-gpu-layers 99 `
  --threads 8 `
  --cache-type-k q4_0 --cache-type-v q4_0 `
  --flash-attn on `
  --jinja `
  --reasoning-format deepseek `
  --parallel 1 `
  --alias dsr1-8b 2>&1

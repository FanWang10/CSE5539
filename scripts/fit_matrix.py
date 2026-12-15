"""Measure peak VRAM / RAM for candidate llama.cpp server configurations.

Launches llama-server with each configuration, waits for the model to load, samples
GPU dedicated memory and process commit, then tears it down. Read-only w.r.t. the
models directory.

    python -u scripts/fit_matrix.py
"""

import json
import statistics
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER = BACKEND / "llama-server.exe"
MODELS = Path.home() / ".lmstudio/models"

CONFIGS = [
    # label, model, ctx, kv_cache_type_k, kv_cache_type_v, n_gpu_layers
    ("8B Q3_K_L 8k fp16", "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 8192, "f16", "f16", 99),
    ("8B Q3_K_L 16k fp16", "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 16384, "f16", "f16", 99),
    ("8B Q3_K_L 16k q8_0", "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 16384, "q8_0", "q8_0", 99),
    ("8B Q3_K_L 32k q8_0", "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 32768, "q8_0", "q8_0", 99),
    ("8B Q3_K_L 32k q4_0", "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 32768, "q4_0", "q4_0", 99),
    ("QwQ32B Q4 16k q4_0 L30", "lmstudio-community/QwQ-32B-GGUF/QwQ-32B-Q4_K_M.gguf", 16384, "q4_0", "q4_0", 30),
]

PORT = 1240


def gpu_mb():
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples | "
             "Where-Object { $_.CookedValue -gt 100MB } | Sort-Object CookedValue -Descending | "
             "Select-Object -First 1 -ExpandProperty CookedValue"],
            capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip()) / 1e6
    except Exception:
        return float("nan")


def free_ram_gb():
    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip()) / 1024 / 1024
    except Exception:
        return float("nan")


def wait_ready(timeout=420):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(2)
    return False


def main():
    results = []
    for label, rel, ctx, ktype, vtype, layers in CONFIGS:
        model = MODELS / rel
        if not model.exists():
            print(f"SKIP  {label}: model missing")
            continue
        cmd = [str(SERVER), "--model", str(model), "--host", "127.0.0.1", "--port", str(PORT),
               "--ctx-size", str(ctx), "--n-gpu-layers", str(layers), "--threads", "8",
               "--cache-type-k", ktype, "--cache-type-v", vtype,
               "--flash-attn", "on", "--no-warmup", "--parallel", "1"]
        print(f"\n=== {label} ===", flush=True)
        print(f"  ctx={ctx} kv={ktype}/{vtype} gpu_layers={layers}", flush=True)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        samples = []
        try:
            if not wait_ready(420):
                print("  FAILED to become ready", flush=True)
                continue
            time.sleep(3)
            for _ in range(5):
                samples.append(gpu_mb())
                time.sleep(2)
            vram = statistics.median(samples)
            ram = free_ram_gb()
            verdict = "OK <=10GB" if vram <= 10240 else "OVER 10GB"
            print(f"  peak VRAM (median of 5) = {vram:,.0f} MB   [{verdict}]", flush=True)
            print(f"  free RAM after load     = {ram:.1f} GB", flush=True)
            results.append({"label": label, "ctx": ctx, "kv": f"{ktype}/{vtype}",
                            "gpu_layers": layers, "vram_mb": round(vram), "free_ram_gb": round(ram, 1)})
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(6)

    out = Path(__file__).resolve().parents[1] / "results" / "fit_matrix.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== summary ===")
    for r in results:
        print(f"  {r['label']:<26} VRAM={r['vram_mb']:>6,} MB  freeRAM={r['free_ram_gb']:>5} GB")


if __name__ == "__main__":
    main()

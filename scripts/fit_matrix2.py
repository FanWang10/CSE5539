"""Second fit pass: find the largest context that stays under a 10 GB VRAM cap.

    python -u scripts/fit_matrix2.py
"""

import json
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER = BACKEND / "llama-server.exe"
MODELS = Path.home() / ".lmstudio/models"
DS = "lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf"
QWEN3 = "lmstudio-community/Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf"
QWQ = "lmstudio-community/QwQ-32B-GGUF/QwQ-32B-Q4_K_M.gguf"

CONFIGS = [
    ("8B Q3 4k fp16", DS, 4096, "f16", "f16", 99),
    ("8B Q3 8k q8_0", DS, 8192, "q8_0", "q8_0", 99),
    ("8B Q3 12k q8_0", DS, 12288, "q8_0", "q8_0", 99),
    ("8B Q3 16k q4_0", DS, 16384, "q4_0", "q4_0", 99),
    ("Qwen3-8B Q4 8k fp16", QWEN3, 8192, "f16", "f16", 99),
    ("Qwen3-8B Q4 16k q8_0", QWEN3, 16384, "q8_0", "q8_0", 99),
    ("QwQ Q4 8k q4_0 L24", QWQ, 8192, "q4_0", "q4_0", 24),
]

PORT = 1241


def gpu_mb():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
            "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples | "
            "Where-Object { $_.CookedValue -gt 100MB } | Sort-Object CookedValue -Descending | "
            "Select-Object -First 1 -ExpandProperty CookedValue"],
            capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip()) / 1e6
    except Exception:
        return float("nan")


def free_ram_gb():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
            "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=30)
        return float(out.stdout.strip()) / 1024 / 1024
    except Exception:
        return float("nan")


def wait_ready(timeout=480):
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
    for label, rel, ctx, kt, vt, layers in CONFIGS:
        model = MODELS / rel
        if not model.exists():
            print(f"SKIP  {label}: missing")
            continue
        cmd = [str(SERVER), "--model", str(model), "--host", "127.0.0.1", "--port", str(PORT),
               "--ctx-size", str(ctx), "--n-gpu-layers", str(layers), "--threads", "8",
               "--cache-type-k", kt, "--cache-type-v", vt,
               "--flash-attn", "on", "--no-warmup", "--parallel", "1"]
        print(f"\n=== {label} ===  ctx={ctx} kv={kt}/{vt} layers={layers}", flush=True)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not wait_ready(480):
                print("  FAILED to load", flush=True)
                continue
            time.sleep(3)
            vram = statistics.median([gpu_mb() for _ in range(5)])
            ram = free_ram_gb()
            print(f"  VRAM = {vram:,.0f} MB  [{'OK' if vram <= 10240 else 'OVER 10GB'}]   free RAM = {ram:.1f} GB", flush=True)
            results.append({"label": label, "ctx": ctx, "kv": f"{kt}/{vt}", "gpu_layers": layers,
                            "vram_mb": round(vram), "free_ram_gb": round(ram, 1)})
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(6)

    out = Path(__file__).resolve().parents[1] / "results" / "fit_matrix2.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== summary ===")
    for r in results:
        flag = "OK  " if r["vram_mb"] <= 10240 else "OVER"
        print(f"  [{flag}] {r['label']:<24} VRAM={r['vram_mb']:>6,} MB  freeRAM={r['free_ram_gb']:>5} GB")


if __name__ == "__main__":
    main()

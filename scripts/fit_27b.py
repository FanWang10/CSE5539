"""Feasibility probe: can a 27B model be served on 12GB VRAM / 30GB RAM?

QwQ-32B at 30/64 GPU layers already bottomed out system RAM (1.1 GB free). This checks
whether Qwen3.8-27B is any better, and how it scales with the number of GPU layers.
Weights stay partly in system RAM, so the question is whether the result is usable
rather than merely loadable.

    python -u scripts/fit_27b.py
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

CONFIGS = [
    ("Qwen3.8-27B Q4 8k q4_0 L16", "lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf", 8192, 16),
    ("Qwen3.8-27B Q4 8k q4_0 L24", "lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf", 8192, 24),
    ("Qwen3.8-27B Q4 8k q4_0 L32", "lmstudio-community/Qwen3.8-27B-GGUF/Qwen3.8-27B-Q4_K_M.gguf", 8192, 32),
    ("27B-abliterated Q2_K 8k q4_0 L32", "huihui-ai/Huihui-Qwen3.8-27B-abliterated-GGUF/Huihui-Qwen3.8-27B-abliterated-Q2_K.gguf", 8192, 32),
]

PORT = 1242
PROMPT = "A train travels 240 km in 3 hours, then 150 km in 2 hours. What is its average speed? Give just the number."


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


def wait_ready(timeout=900):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(3)
    return False


def generate():
    payload = json.dumps({"model": "probe", "messages": [{"role": "user", "content": PROMPT}],
                          "max_tokens": 200, "temperature": 0.3, "stream": False}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=1200) as response:
        data = json.load(response)
    elapsed = time.perf_counter() - start
    tokens = data.get("usage", {}).get("completion_tokens", 0)
    text = data["choices"][0]["message"].get("content") or ""
    return round(tokens / elapsed, 1) if elapsed else None, tokens, text.strip()[:80]


def main():
    results = []
    for label, rel, ctx, layers in CONFIGS:
        model = MODELS / rel
        if not model.exists():
            print(f"SKIP {label}: missing")
            continue
        cmd = [str(SERVER), "--model", str(model), "--host", "127.0.0.1", "--port", str(PORT),
               "--ctx-size", str(ctx), "--n-gpu-layers", str(layers), "--threads", "8",
               "--cache-type-k", "q4_0", "--cache-type-v", "q4_0",
               "--flash-attn", "on", "--jinja", "--parallel", "1", "--no-warmup", "--alias", "probe"]
        print(f"\n=== {label} ===", flush=True)
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not wait_ready(900):
                print("  FAILED to load within 15 min", flush=True)
                continue
            time.sleep(3)
            vram = statistics.median([gpu_mb() for _ in range(3)])
            ram = free_ram_gb()
            print(f"  VRAM={vram:,.0f} MB  freeRAM={ram:.1f} GB", flush=True)
            if ram < 1.5:
                print("  ABORT: insufficient free RAM to generate safely", flush=True)
                results.append({"label": label, "gpu_layers": layers, "vram_mb": round(vram),
                                "free_ram_gb": round(ram, 1), "tok_per_s": None, "note": "aborted low RAM"})
                continue
            try:
                rate, tokens, text = generate()
                print(f"  decode={rate} tok/s  tokens={tokens}  out={text!r}", flush=True)
                results.append({"label": label, "gpu_layers": layers, "vram_mb": round(vram),
                                "free_ram_gb": round(ram, 1), "tok_per_s": rate, "sample": text})
            except Exception as exc:
                print(f"  generation FAILED: {type(exc).__name__}: {exc}", flush=True)
                results.append({"label": label, "gpu_layers": layers, "vram_mb": round(vram),
                                "free_ram_gb": round(ram, 1), "tok_per_s": None, "note": str(exc)[:120]})
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(8)

    out = Path(__file__).resolve().parents[1] / "results" / "fit_27b.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== summary ===")
    for r in results:
        print(f"  {r['label']:<36} L={r['gpu_layers']:<3} VRAM={r['vram_mb']:>6,}MB "
              f"freeRAM={r['free_ram_gb']:>5}GB tok/s={r['tok_per_s']}")


if __name__ == "__main__":
    main()

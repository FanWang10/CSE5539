#!/usr/bin/env python3
"""Fit the R1-Distill 7B with a SAFE KV cache type.

q4_0 KV quantization was measured to corrupt this model (token salad, no termination).
q8_0 failed to load outright on this build. That leaves f16, which costs more memory, so
the context has to shrink to stay inside the 10 GB cap. This finds the largest context
that fits and reports decode speed at each.

    python -u scripts/fit_7b_safe.py
"""

import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import models as model_registry  # noqa: E402

BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER = BACKEND / "llama-server.exe"
PORT = 1259
CAP_MB = 10240

CONFIGS = [
    ("7B f16 kv 8k", 8192),
    ("7B f16 kv 12k", 12288),
    ("7B f16 kv 16k", 16384),
    ("7B f16 kv 20k", 20480),
    ("7B f16 kv 32k", 32768),
]

PROMPT = "What is 12 + 7? Answer with just the number."


def gpu_mb():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
        "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples | "
        "Where-Object { $_.CookedValue -gt 100MB } | Sort-Object CookedValue -Descending | "
        "Select-Object -First 1 -ExpandProperty CookedValue"],
        capture_output=True, text=True, timeout=40)
    return float(out.stdout.strip()) / 1e6


def free_ram_gb():
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
        "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
        capture_output=True, text=True, timeout=40)
    return float(out.stdout.strip()) / 1024 / 1024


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


def probe():
    payload = json.dumps({"model": "probe", "messages": [{"role": "user", "content": PROMPT}],
                          "max_tokens": 256, "temperature": 0.0, "stream": False}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=600) as response:
        data = json.load(response)
    elapsed = time.perf_counter() - start
    message = data["choices"][0]["message"]
    tokens = data.get("usage", {}).get("completion_tokens", 0)
    return {
        "tok_per_s": round(tokens / elapsed, 1) if elapsed else None,
        "tokens": tokens,
        "finish": data["choices"][0].get("finish_reason"),
        "head": ((message.get("content") or "")[:70]).replace("\n", " "),
    }


def main():
    model = model_registry.spec("r1-distill-7b")
    results = []
    for label, ctx in CONFIGS:
        print(f"\n=== {label} (ctx={ctx}, kv=f16) ===", flush=True)
        cmd = [str(SERVER), "--model", str(model["path"]), "--host", "127.0.0.1",
               "--port", str(PORT), "--ctx-size", str(ctx), "--n-gpu-layers", "99",
               "--threads", "8", "--cache-type-k", "f16", "--cache-type-v", "f16",
               "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
               "--parallel", "1", "--no-warmup", "--alias", "probe"]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        record = {"label": label, "ctx": ctx, "kv": "f16"}
        try:
            if not wait_ready():
                print("  failed to load", flush=True)
                record["error"] = "load timeout"
                results.append(record)
                continue
            time.sleep(3)
            vram = statistics.median([gpu_mb() for _ in range(3)])
            ram = free_ram_gb()
            record.update(vram_mb=round(vram), free_ram_gb=round(ram, 1))
            verdict = "OK" if vram <= CAP_MB else "OVER 10GB"
            print(f"  VRAM={vram:,.0f} MB [{verdict}]  freeRAM={ram:.1f} GB", flush=True)
            if ram < 1.5:
                print("  skipping generation: free RAM too low", flush=True)
                record["error"] = "low ram"
                results.append(record)
                continue
            outcome = probe()
            record.update(outcome)
            print(f"  decode={outcome['tok_per_s']} tok/s  tokens={outcome['tokens']}  "
                  f"finish={outcome['finish']}", flush=True)
            print(f"  head: {outcome['head']!r}", flush=True)
        except Exception as exc:
            print(f"  ERROR {type(exc).__name__}: {exc}", flush=True)
            record["error"] = str(exc)[:120]
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(6)
        results.append(record)

    out = ROOT / "results" / "fit_7b_safe.json"
    out.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== summary ===")
    for r in results:
        vram = f"{r.get('vram_mb', 0):,}" if r.get("vram_mb") else "-"
        rate = r.get("tok_per_s", "-")
        note = r.get("error") or ("OK" if r.get("vram_mb", 0) <= CAP_MB else "OVER")
        print(f"  {r['label']:<16} VRAM={vram:>8}  freeRAM={r.get('free_ram_gb', '-')}  "
              f"tok/s={rate:<6} {note}")
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

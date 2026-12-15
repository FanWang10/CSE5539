#!/usr/bin/env python3
"""Measure VRAM / RAM / decode speed for every proposal model under the 10 GB cap.

Lives in the experiment pipeline because the model-to-config mapping it produces
(scripts/serve_model.ps1, configs/models.json) is what every later stage reads.

For each model it launches llama-server, waits for /health, samples GPU dedicated
memory, runs one short generation to get decode speed, then tears the server down.
One server at a time, always: two would exhaust RAM.

    python -u scripts/fit_models.py
    python -u scripts/fit_models.py --only r1-distill-1.5b
"""

import argparse
import json
import statistics
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER = BACKEND / "llama-server.exe"
MODELS_DIR = Path.home() / ".lmstudio/models"
PORT = 1245

# label -> (relative gguf path, context, kv cache type)
CANDIDATES = {
    "r1-distill-1.5b": ("unsloth/deepseek-r1-distill-qwen-1.5b-gguf/DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf", 32768, "q8_0"),
    "r1-distill-7b": ("unsloth/deepseek-r1-distill-qwen-7b-gguf/DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf", 16384, "q4_0"),
    "qwen3-4b": ("qwen/qwen3-4b-gguf/Qwen3-4B-Q4_K_M.gguf", 32768, "q8_0"),
    "qwen3-8b": ("lmstudio-community/Qwen3-8B-GGUF/Qwen3-8B-Q4_K_M.gguf", 16384, "q4_0"),
    "r1-0528-qwen3-8b": ("lmstudio-community/DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf", 16384, "q4_0"),
}

PROBE = "What is 17 * 23? Think briefly, then give the final answer."


def gpu_mb():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
            "(Get-Counter '\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples | "
            "Where-Object { $_.CookedValue -gt 100MB } | Sort-Object CookedValue -Descending | "
            "Select-Object -First 1 -ExpandProperty CookedValue"],
            capture_output=True, text=True, timeout=40)
        return float(out.stdout.strip()) / 1e6
    except Exception:
        return float("nan")


def free_ram_gb():
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
            "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
            capture_output=True, text=True, timeout=40)
        return float(out.stdout.strip()) / 1024 / 1024
    except Exception:
        return float("nan")


def wait_ready(timeout=600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(2)
    return False


def decode_speed(alias, budget):
    """Return (tokens, seconds, tokens_per_second, finish, reasoning_chars, content_chars)."""
    payload = json.dumps({
        "model": alias,
        "messages": [{"role": "user", "content": PROBE}],
        "max_tokens": 1024, "temperature": 0.6, "stream": True,
        "stream_options": {"include_usage": True},
    }).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    reasoning_chars = content_chars = 0
    usage, finish = {}, None
    with urllib.request.urlopen(request, timeout=900) as response:
        for line in response:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                break
            chunk = json.loads(data)
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk.get("choices", []):
                delta = choice.get("delta", {})
                reasoning_chars += len(delta.get("reasoning_content") or delta.get("reasoning") or "")
                content_chars += len(delta.get("content") or "")
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    elapsed = time.perf_counter() - start
    tokens = usage.get("completion_tokens", 0)
    return tokens, round(elapsed, 1), round(tokens / elapsed, 1) if elapsed else None, finish, reasoning_chars, content_chars


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="comma-separated labels to measure")
    parser.add_argument("--budget", type=int, default=512, help="thinking budget for the probe")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "model_fit.json")
    args = parser.parse_args()

    labels = list(CANDIDATES)
    if args.only:
        labels = [l.strip() for l in args.only.split(",")]

    results = []
    for label in labels:
        rel, ctx, kv = CANDIDATES[label]
        model = MODELS_DIR / rel
        if not model.exists():
            print(f"SKIP {label}: missing {model}", flush=True)
            continue
        print(f"\n=== {label} ===  ctx={ctx}  kv={kv}  {model.stat().st_size / 1e9:.2f} GB", flush=True)
        cmd = [str(SERVER), "--model", str(model), "--host", "127.0.0.1", "--port", str(PORT),
               "--ctx-size", str(ctx), "--n-gpu-layers", "99", "--threads", "8",
               "--cache-type-k", kv, "--cache-type-v", kv,
               "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
               "--parallel", "1", "--no-warmup", "--alias", label,
               "--reasoning-budget", str(args.budget)]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        record = {"label": label, "ctx": ctx, "kv": kv, "gguf_gb": round(model.stat().st_size / 1e9, 2)}
        try:
            if not wait_ready(600):
                print("  FAILED to load", flush=True)
                record["error"] = "load timeout"
                results.append(record)
                continue
            time.sleep(3)
            vram = statistics.median([gpu_mb() for _ in range(3)])
            ram = free_ram_gb()
            record.update(vram_mb=round(vram), free_ram_gb=round(ram, 1))
            print(f"  VRAM={vram:,.0f} MB   freeRAM={ram:.1f} GB   "
                  f"[{'OK' if vram <= 10240 else 'OVER 10GB'}]", flush=True)
            if ram < 1.5:
                print("  refusing to generate: free RAM below 1.5 GB", flush=True)
                record["error"] = "low ram"
                results.append(record)
                continue
            tokens, secs, rate, finish, rc, cc = decode_speed(label, args.budget)
            record.update(tokens=tokens, seconds=secs, tok_per_s=rate, finish=finish,
                          reasoning_chars=rc, content_chars=cc)
            print(f"  decode={rate} tok/s  tokens={tokens}  finish={finish}  "
                  f"reasoning={rc}c  content={cc}c", flush=True)
        except Exception as exc:
            print(f"  ERROR {type(exc).__name__}: {exc}", flush=True)
            record["error"] = f"{type(exc).__name__}: {exc}"[:160]
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(8)
        results.append(record)

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n")
    print("\n=== summary ===")
    print(f"{'model':<20}{'VRAM':>9}{'freeRAM':>10}{'tok/s':>8}  status")
    for r in results:
        vram = f"{r.get('vram_mb', 0):,}" if r.get("vram_mb") else "-"
        ram = f"{r.get('free_ram_gb', 0)}" if r.get("free_ram_gb") else "-"
        rate = f"{r.get('tok_per_s')}" if r.get("tok_per_s") else "-"
        note = r.get("error") or ("OK" if r.get("vram_mb", 0) <= 10240 else "OVER 10GB")
        print(f"{r['label']:<20}{vram:>9}{ram:>10}{rate:>8}  {note}")
    print(f"\nwrote {args.output}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Isolate the cause of garbled output from the R1-Distill 7B model.

The 7B produced token salad ('222222222222<think> Okay, so so...') and never
terminated, while the 1.5B was clean. Suspects: the q4_0 KV cache, flash attention,
or the forced deepseek reasoning format. This runs a small matrix and prints the head
of each output so the setting can be identified by inspection.

    python -u scripts/debug_quality.py
"""

import json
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
PORT = 1258

QUESTION = "What is 12 + 7? Answer with just the number."

CONFIGS = [
    ("q4_0 kv + flash + deepseek", ["--cache-type-k", "q4_0", "--cache-type-v", "q4_0",
                                    "--flash-attn", "on", "--reasoning-format", "deepseek"]),
    ("q4_0 kv + flash + NONE", ["--cache-type-k", "q4_0", "--cache-type-v", "q4_0",
                                "--flash-attn", "on"]),
    ("f16 kv + flash + deepseek", ["--cache-type-k", "f16", "--cache-type-v", "f16",
                                   "--flash-attn", "on", "--reasoning-format", "deepseek"]),
    ("q8_0 kv no flash + deepseek", ["--cache-type-k", "q8_0", "--cache-type-v", "q8_0",
                                     "--flash-attn", "off", "--reasoning-format", "deepseek"]),
    ("f16 kv no flash + NONE", ["--cache-type-k", "f16", "--cache-type-v", "f16",
                                "--flash-attn", "off"]),
]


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


def run_once(alias):
    payload = json.dumps({"model": alias, "messages": [{"role": "user", "content": QUESTION}],
                          "max_tokens": 200, "temperature": 0.0, "stream": False}).encode()
    request = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions",
                                     data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    with urllib.request.urlopen(request, timeout=300) as response:
        data = json.load(response)
    message = data["choices"][0]["message"]
    return {
        "seconds": round(time.perf_counter() - start, 1),
        "finish": data["choices"][0].get("finish_reason"),
        "reasoning": (message.get("reasoning_content") or "")[:150],
        "content": (message.get("content") or "")[:150],
        "tokens": data.get("usage", {}).get("completion_tokens"),
    }


def main():
    for only in (None,):
        pass
    model = model_registry.spec("r1-distill-7b")
    for label, flags in CONFIGS:
        print(f"\n=== {label} ===", flush=True)
        cmd = [str(SERVER), "--model", str(model["path"]), "--host", "127.0.0.1",
               "--port", str(PORT), "--ctx-size", "8192", "--n-gpu-layers", "99",
               "--threads", "8", "--jinja", "--parallel", "1", "--no-warmup",
               "--alias", "probe", *flags]
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            if not wait_ready():
                print("  server failed to load", flush=True)
                continue
            try:
                result = run_once("probe")
                print(f"  {result['seconds']}s  tokens={result['tokens']}  finish={result['finish']}")
                print(f"  reasoning: {result['reasoning']!r}")
                print(f"  content  : {result['content']!r}")
            except Exception as exc:
                print(f"  generation ERROR {type(exc).__name__}: {exc}", flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(6)


if __name__ == "__main__":
    main()

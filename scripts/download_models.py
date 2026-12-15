"""Download the proposal's GGUF models straight from Hugging Face, resumably.

Writes into the LM Studio models tree under a lmstudio-community-style layout so the
files sit where the server expects. Resumable: an interrupted run continues from the
partial file instead of restarting the multi-GB transfer.

    python -u scripts/download_models.py
"""

import json
import os
import time
import urllib.request
from pathlib import Path

MODELS_ROOT = Path.home() / ".lmstudio/models"
TARGETS = [
    ("unsloth/DeepSeek-R1-Distill-Qwen-7B-GGUF",
     "DeepSeek-R1-Distill-Qwen-7B-Q4_K_M.gguf", 4_680_000_000),
    ("unsloth/DeepSeek-R1-Distill-Qwen-1.5B-GGUF",
     "DeepSeek-R1-Distill-Qwen-1.5B-Q4_K_M.gguf", 1_120_000_000),
    ("Qwen/Qwen3-4B-GGUF",
     "Qwen3-4B-Q4_K_M.gguf", 2_500_000_000),
]


def human(n):
    return f"{n / 1e9:.2f} GB"


def fetch(repo, name, expected):
    folder = MODELS_ROOT / repo.lower()
    folder.mkdir(parents=True, exist_ok=True)
    # Keep the original casing in the filename.
    dest = folder / name
    url = f"https://huggingface.co/{repo}/resolve/main/{name}"

    if dest.exists() and dest.stat().st_size >= expected * 0.99:
        print(f"  already present: {dest} ({human(dest.stat().st_size)})", flush=True)
        return True

    partial = dest.with_suffix(dest.suffix + ".part")
    have = partial.stat().st_size if partial.exists() else 0
    headers = {"User-Agent": "curl/8"}
    if have:
        headers["Range"] = f"bytes={have}-"
        print(f"  resuming from {human(have)}", flush=True)

    request = urllib.request.Request(url, headers=headers)
    start = time.time()
    mode = "ab" if have else "wb"
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            if have and response.status != 206:
                print("  server ignored Range; restarting download", flush=True)
                have, mode = 0, "wb"
            total = int(response.headers.get("Content-Length", 0)) + have
            last = time.time()
            with open(partial, mode) as handle:
                while True:
                    block = response.read(1 << 20)
                    if not block:
                        break
                    handle.write(block)
                    have += len(block)
                    if time.time() - last > 20:
                        elapsed = time.time() - start
                        rate = (have - (0 if not have else 0)) / max(elapsed, 1e-9)
                        pct = 100 * have / total if total else 0
                        print(f"    {human(have)} / {human(total)} ({pct:.0f}%) "
                              f"{have / 1e6 / max(elapsed, 1e-9):.1f} MB/s", flush=True)
                        last = time.time()
        if total and partial.stat().st_size < total * 0.99:
            print(f"  INCOMPLETE: {human(partial.stat().st_size)} of {human(total)}", flush=True)
            return False
        partial.replace(dest)
        print(f"  done: {dest} ({human(dest.stat().st_size)})", flush=True)
        return True
    except Exception as exc:
        size = partial.stat().st_size if partial.exists() else 0
        print(f"  FAILED at {human(size)}: {type(exc).__name__}: {exc}", flush=True)
        return False


def main():
    results = {}
    for repo, name, expected in TARGETS:
        print(f"\n=== {repo}/{name} ===", flush=True)
        results[f"{repo}/{name}"] = fetch(repo, name, expected)

    print("\n=== summary ===")
    for key, ok in results.items():
        print(f"  {'OK  ' if ok else 'FAIL'} {key}")

    print("\n=== models on disk ===")
    for gguf in sorted(MODELS_ROOT.rglob("*.gguf")):
        print(f"  {human(gguf.stat().st_size):>9}  {gguf.relative_to(MODELS_ROOT)}")


if __name__ == "__main__":
    main()

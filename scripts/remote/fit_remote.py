#!/usr/bin/env python3
"""Re-measure the model registry against the RTX 5090's 32 GB envelope.

``scripts/fit_models.py`` measures the same thing for the local 12 GB card under a
self-imposed 10 GB cap. That cap - not the models - is what set every context size in
``scripts/models.py`` and what got QwQ-32B rejected outright in
``HARDWARE_MODEL_ASSESSMENT.md`` 3 ("12,200 MB over the 12 GB card's practical ceiling,
1.1 GB free RAM, aborted"). On 32 GB those ceilings move, so the numbers must be re-taken
rather than assumed.

Method matches ``fit_models.py`` so the columns are comparable:

* VRAM is the **delta** in total GPU memory across load, not the absolute figure. This box
  is a daily-driver desktop, so 2-3 GB is already resident before any model loads and an
  absolute reading would overstate every model by roughly that much.
* ``tok_per_s`` is ``completion_tokens / elapsed`` including prefill, same as
  ``fit_models.py``'s ``decode_speed``.

    python -u scripts/remote/fit_remote.py
    python -u scripts/remote/fit_remote.py --only qwq-32b
    python -u scripts/remote/fit_remote.py --ctx 16384
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import models as model_registry  # noqa: E402
from reasoning_client import RemoteLlamaServer  # noqa: E402

PROBE = "What is 17 * 23? Think briefly, then give the final answer."

# (model key, context) pairs to measure. Contexts extend past what the local card allowed
# so the registry can be updated with the real ceiling rather than the 10 GB one.
DEFAULT_CONFIGS = [
    ("r1-distill-7b", 16384),
    ("r1-distill-7b", 32768),
    ("r1-0528-qwen3-8b", 16384),
    ("r1-0528-qwen3-8b", 32768),
    ("qwen3-8b", 16384),
    ("qwen3-8b", 32768),
    ("qwen3.8-27b", 16384),
    ("qwen3.8-27b", 32768),
    ("qwq-32b", 16384),
    ("qwq-32b", 32768),
    ("qwq-32b", 65536),
]


def gpu_used_mb(server: RemoteLlamaServer) -> float:
    out = server._ssh(
        "nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits", timeout=60)
    try:
        return float(out.strip().splitlines()[-1])
    except Exception:
        return float("nan")


def free_ram_gb(server: RemoteLlamaServer) -> float:
    out = server._ssh(
        'powershell -NoProfile -Command "'
        "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory\"", timeout=60)
    try:
        return float(out.strip().splitlines()[-1]) / 1024 / 1024
    except Exception:
        return float("nan")


def decode_speed(server: RemoteLlamaServer, budget: int, max_tokens: int = 1024):
    payload = json.dumps({
        "model": server.alias,
        "messages": [{"role": "user", "content": PROBE}],
        "max_tokens": max_tokens, "temperature": 0.6, "stream": True,
        "stream_options": {"include_usage": True},
    }).encode()
    request = urllib.request.Request(server.base_url + "/v1/chat/completions",
                                     data=payload, headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    usage, finish = {}, None
    reasoning_chars = content_chars = 0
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
    return {
        "tokens": tokens, "seconds": round(elapsed, 1),
        "tok_per_s": round(tokens / elapsed, 1) if elapsed else None,
        "finish": finish, "reasoning_chars": reasoning_chars, "content_chars": content_chars,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", help="comma-separated model keys to measure")
    parser.add_argument("--ctx", type=int, help="measure only this context size")
    parser.add_argument("--budget", type=int, default=512)
    parser.add_argument("--max-tokens", type=int, default=1024)
    parser.add_argument("--output", type=Path,
                        default=ROOT / "results" / "model_fit_remote.json")
    args = parser.parse_args()

    configs = list(DEFAULT_CONFIGS)
    if args.only:
        wanted = {k.strip() for k in args.only.split(",")}
        configs = [c for c in configs if c[0] in wanted]
    if args.ctx:
        configs = [c for c in configs if c[1] == args.ctx]
    if not configs:
        print("nothing to measure")
        return 1

    # One server object reused across configs: only ctx changes per config, and
    # RemoteLlamaServer.start() rewrites remote_config.json each time.
    #
    # Results accumulate into --output across invocations, keyed by (label, ctx), so a
    # follow-up run measuring one more context does not discard the earlier measurements.
    results = []
    if args.output.exists():
        try:
            results = json.loads(args.output.read_text())
        except Exception:
            results = []
    pending = {(key, ctx) for key, ctx in configs}
    results = [r for r in results if (r.get("label"), r.get("ctx")) not in pending]

    for key, ctx in configs:
        spec = model_registry.spec(key)
        server = RemoteLlamaServer(spec, budget=args.budget, ctx=ctx)
        record = {"label": key, "ctx": ctx, "kv": server.kv,
                  "gguf_gb": round(Path(spec["path"]).stat().st_size / 1e9, 2)}
        print(f"\n=== {key}  ctx={ctx}  kv={server.kv}  {record['gguf_gb']} GB ===", flush=True)
        baseline = float("nan")
        try:
            server.stop()
            time.sleep(2)
            baseline = statistics.median([gpu_used_mb(server) for _ in range(3)])
            server.start()
            time.sleep(4)
            loaded = statistics.median([gpu_used_mb(server) for _ in range(3)])
            delta = loaded - baseline
            ram = free_ram_gb(server)
            record.update(baseline_vram_mb=round(baseline), loaded_vram_mb=round(loaded),
                          vram_mb=round(delta), free_ram_gb=round(ram, 1),
                          budget=args.budget)
            print(f"  VRAM delta={delta:,.0f} MB  (baseline {baseline:,.0f} -> {loaded:,.0f})  "
                  f"freeRAM={ram:.1f} GB", flush=True)
            speed = decode_speed(server, args.budget, args.max_tokens)
            record.update(speed)
            print(f"  decode={speed['tok_per_s']} tok/s  tokens={speed['tokens']}  "
                  f"finish={speed['finish']}  reasoning={speed['reasoning_chars']}c  "
                  f"content={speed['content_chars']}c", flush=True)
        except Exception as exc:
            print(f"  ERROR {type(exc).__name__}: {exc}", flush=True)
            record["error"] = f"{type(exc).__name__}: {exc}"[:200]
        finally:
            try:
                server.stop()
            except Exception:
                pass
            time.sleep(4)
        results.append(record)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n")

    print("\n=== summary ===")
    print(f"{'model':<20}{'ctx':>7}{'VRAM MB':>10}{'freeRAM':>9}{'tok/s':>9}  status")
    for r in results:
        vram = f"{r.get('vram_mb', 0):,}" if r.get("vram_mb") else "-"
        ram = f"{r.get('free_ram_gb', 0)}" if r.get("free_ram_gb") else "-"
        rate = f"{r.get('tok_per_s')}" if r.get("tok_per_s") else "-"
        print(f"{r['label']:<20}{r['ctx']:>7}{vram:>10}{ram:>9}{rate:>9}  {r.get('error') or 'OK'}")
    print(f"\nwrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

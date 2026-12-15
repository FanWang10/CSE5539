#!/usr/bin/env python3
"""Budget-forcing sweep with one llama-server launch per thinking budget.

llama.cpp exposes the thinking budget only as a server-level flag
(`--reasoning-budget`, env `LLAMA_ARG_THINK_BUDGET`). Unknown request fields are
silently ignored by the server — verified — so each budget needs its own process.
This script manages that lifecycle, runs the question set, records one JSONL row per
generation, and tears the server down.

    python -u scripts/budget_sweep.py --budgets 256,512,1024,2048 --per-level 2 --levels 1,3,5
"""

import argparse
import collections
import json
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark import extract_answer, grade  # noqa: E402

BACKEND = Path.home() / ".lmstudio/extensions/backends/llama.cpp-win-x86_64-vulkan-avx2-2.46.0"
SERVER = BACKEND / "llama-server.exe"
MODEL = (Path.home() / ".lmstudio/models/lmstudio-community/"
         "DeepSeek-R1-0528-Qwen3-8B-GGUF/DeepSeek-R1-0528-Qwen3-8B-Q3_K_L.gguf")
PORT = 1237
BASE = f"http://127.0.0.1:{PORT}/v1"


def wait_ready(timeout=300):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            time.sleep(2)
    return False


def start_server(budget):
    cmd = [str(SERVER), "--model", str(MODEL), "--host", "127.0.0.1", "--port", str(PORT),
           "--ctx-size", "16384", "--n-gpu-layers", "99", "--threads", "8",
           "--cache-type-k", "q4_0", "--cache-type-v", "q4_0",
           "--flash-attn", "on", "--jinja", "--reasoning-format", "deepseek",
           "--parallel", "1", "--alias", "dsr1-8b",
           "--reasoning-budget", str(budget)]
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if not wait_ready():
        proc.terminate()
        return None
    return proc


def call(question, cap, timeout, temperature):
    payload = {"model": "dsr1-8b", "messages": [{"role": "user", "content": question}],
               "max_tokens": cap, "temperature": temperature, "stream": True,
               "stream_options": {"include_usage": True}}
    request = urllib.request.Request(
        BASE + "/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    start = time.perf_counter()
    first = None
    reasoning, content, usage, finish = "", "", {}, None
    with urllib.request.urlopen(request, timeout=timeout) as response:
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
                r = delta.get("reasoning_content") or delta.get("reasoning") or ""
                c = delta.get("content") or ""
                if (r or c) and first is None:
                    first = time.perf_counter() - start
                reasoning += r
                content += c
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    return {"reasoning": reasoning, "content": content, "usage": usage, "finish": finish,
            "seconds": round(time.perf_counter() - start, 1),
            "ttft": round(first, 2) if first else None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budgets", default="256,512,1024,2048")
    parser.add_argument("--per-level", type=int, default=2)
    parser.add_argument("--levels", default="1,3,5")
    parser.add_argument("--cap", type=int, default=14336)
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "budget_sweep.jsonl")
    args = parser.parse_args()

    rows = [json.loads(l) for l in (ROOT / "data/math500_test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by_level = collections.defaultdict(list)
    for row in rows:
        by_level[row["level"]].append(row)

    budgets = [int(b) for b in args.budgets.split(",")]
    levels = [int(l) for l in args.levels.split(",")]
    questions = []
    for level in levels:
        pool = by_level[level]
        step = max(1, len(pool) // args.per_level)
        for i in range(args.per_level):
            questions.append((level, pool[i * step]))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        args.output.unlink()

    records = []
    for budget in budgets:
        print(f"\n##### launching llama-server with --reasoning-budget {budget} #####", flush=True)
        proc = start_server(budget)
        if proc is None:
            print("  server failed to start; skipping this budget", flush=True)
            continue
        try:
            for level, row in questions:
                try:
                    result = call(row["problem"], args.cap, args.timeout, args.temperature)
                except Exception as exc:
                    print(f"  L{level} b={budget}: ERROR {type(exc).__name__}: {exc}", flush=True)
                    continue
                full = result["reasoning"] + result["content"]
                predicted = extract_answer(result["content"]) or extract_answer(full)
                correct = grade(predicted, row["answer"], "math500")
                rec = {"unique_id": row["unique_id"], "level": level, "subject": row["subject"],
                       "budget": budget,
                       "completion_tokens": result["usage"].get("completion_tokens"),
                       "reasoning_chars": len(result["reasoning"]),
                       "content_chars": len(result["content"]),
                       "finish": result["finish"], "seconds": result["seconds"],
                       "gold": row["answer"], "prediction": predicted, "correct": correct}
                records.append(rec)
                with args.output.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print(f"  L{level} b={budget:<5} tok={rec['completion_tokens']:<6} "
                      f"reason={rec['reasoning_chars']:>6}c content={rec['content_chars']:>5}c "
                      f"fin={str(result['finish']):<7} ok={str(correct):<5} {rec['seconds']}s", flush=True)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
            time.sleep(8)

    print("\n=== summary by budget ===", flush=True)
    for budget in budgets:
        subset = [r for r in records if r["budget"] == budget and r["completion_tokens"]]
        if subset:
            toks = [r["completion_tokens"] for r in subset]
            acc = statistics.mean(r["correct"] for r in subset)
            answered = statistics.mean(1 if r["content_chars"] > 0 else 0 for r in subset)
            print(f"  B={budget:<6} n={len(subset):<3} mean_tok={statistics.mean(toks):7.0f} "
                  f"median={statistics.median(toks):7.0f} acc={acc:.0%} answered={answered:.0%}", flush=True)


if __name__ == "__main__":
    main()

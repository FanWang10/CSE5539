#!/usr/bin/env python3
"""Pilot: reasoning length vs. MATH500 difficulty level, with per-request token cap.

Writes one JSONL record per question as soon as it finishes, so a long run can be
inspected or resumed. Intended as proposal evidence, not a full benchmark.

    python -u scripts/pilot_difficulty.py --per-level 2 --levels 1,5 --max-tokens 12288
"""

import argparse
import collections
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark import extract_answer, grade  # noqa: E402


def stream_chat(base_url, payload, timeout):
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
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
            "ttft": first, "total": time.perf_counter() - start}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--model", default="deepseek/deepseek-r1-0528-qwen3-8b")
    parser.add_argument("--per-level", type=int, default=2)
    parser.add_argument("--levels", default="1,5")
    parser.add_argument("--max-tokens", type=int, default=12288)
    parser.add_argument("--temperature", type=float, default=0.6)
    parser.add_argument("--timeout", type=int, default=3600)
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "pilot_difficulty.jsonl")
    args = parser.parse_args()

    rows = [json.loads(l) for l in (ROOT / "data/math500_test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    by_level = collections.defaultdict(list)
    for row in rows:
        by_level[row["level"]].append(row)

    wanted = [int(x) for x in args.levels.split(",")]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    if args.output.exists():
        args.output.unlink()

    records = []
    for level in wanted:
        pool = by_level[level]
        step = max(1, len(pool) // args.per_level)
        picks = [pool[i * step] for i in range(args.per_level)]
        for row in picks:
            payload = {
                "model": args.model,
                "messages": [{"role": "user", "content": row["problem"]}],
                "max_tokens": args.max_tokens,
                "temperature": args.temperature,
                "stream": True,
                "stream_options": {"include_usage": True},
            }
            result = stream_chat(args.base_url, payload, args.timeout)
            full = result["reasoning"] + result["content"]
            predicted = extract_answer(full)
            correct = grade(predicted, row["answer"], "math500")
            record = {
                "unique_id": row["unique_id"], "level": level, "subject": row["subject"],
                "completion_tokens": result["usage"].get("completion_tokens"),
                "reasoning_chars": len(result["reasoning"]),
                "content_chars": len(result["content"]),
                "finish": result["finish"], "total_seconds": round(result["total"], 1),
                "ttft": round(result["ttft"], 2) if result["ttft"] else None,
                "gold": row["answer"], "prediction": predicted, "correct": correct,
            }
            records.append(record)
            with args.output.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            rate = record["completion_tokens"] / max(record["total_seconds"], 1e-9)
            print(f"L{level} {row['unique_id'][:22]:<22} tokens={record['completion_tokens']:>6} "
                  f"finish={result['finish']:<7} correct={str(correct):<5} "
                  f"{record['total_seconds']:>6.1f}s ({rate:4.1f} tok/s)", flush=True)

    print("\n=== tokens by level ===", flush=True)
    for level in wanted:
        subset = [r for r in records if r["level"] == level and r["completion_tokens"]]
        if subset:
            vals = [r["completion_tokens"] for r in subset]
            acc = statistics.mean(r["correct"] for r in records if r["level"] == level)
            print(f"L{level}: n={len(vals)} mean={statistics.mean(vals):.0f} median={statistics.median(vals):.0f} "
                  f"min={min(vals)} max={max(vals)} acc={acc:.0%}", flush=True)


if __name__ == "__main__":
    main()

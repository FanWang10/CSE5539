#!/usr/bin/env python3
"""Diagnose why an R1-distill never emits </think>.

Tests the same trivial question under several conditions to separate three causes:
  1. missing chat template (model needs the R1 prompt scaffold)
  2. no pre-filled  thinking tag (distills expect generation to start inside  thinking)
  3. a broken / too-aggressive quantization

    python -u scripts/diagnose_termination.py
"""

import argparse
import json
import time
import urllib.request

EASY = "What is 2+2? Answer with just the number."


def call(base_url, model, messages, cap, timeout=900, extra=None):
    payload = {"model": model, "messages": messages, "max_tokens": cap,
               "temperature": 0.6, "stream": True, "stream_options": {"include_usage": True}}
    if extra:
        payload.update(extra)
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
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
                reasoning += delta.get("reasoning_content") or delta.get("reasoning") or ""
                content += delta.get("content") or ""
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    return {"tokens": usage.get("completion_tokens"), "finish": finish,
            "seconds": round(time.perf_counter() - start, 1),
            "reasoning_chars": len(reasoning), "content_chars": len(content),
            "content": content, "reasoning_head": reasoning[:200], "reasoning_tail": reasoning[-200:]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--model", default="deepseek/deepseek-r1-0528-qwen3-8b")
    parser.add_argument("--cap", type=int, default=1024)
    args = parser.parse_args()

    cases = {
        "A_user_only": ([{"role": "user", "content": EASY}], None),
        "B_prefill_think": ([{"role": "user", "content": EASY},
                             {"role": "assistant", "content": " thinking\n"}], None),
        "C_prefill_think_plus_nothink_sys": (
            [{"role": "system", "content": "Do not think. Answer immediately and briefly."},
             {"role": "user", "content": EASY}], None),
        "D_plain_answer_sys": (
            [{"role": "system", "content": "You are a calculator. Reply with only the numeric answer."},
             {"role": "user", "content": EASY}], None),
    }

    for name, (messages, extra) in cases.items():
        try:
            result = call(args.base_url, args.model, messages, args.cap, extra=extra)
        except Exception as exc:
            print(f"--- {name} ---\n  ERROR {type(exc).__name__}: {exc}\n", flush=True)
            continue
        print(f"--- {name} ---")
        print(f"  tokens={result['tokens']} finish={result['finish']} {result['seconds']}s")
        print(f"  reasoning={result['reasoning_chars']} chars  content={result['content_chars']} chars")
        print(f"  content={result['content'][:200]!r}")
        print(f"  reasoning_tail=...{result['reasoning_tail'][:150]!r}")
        print(flush=True)


if __name__ == "__main__":
    main()

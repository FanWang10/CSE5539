#!/usr/bin/env python3
"""Quick LM Studio probe: load a reasoning model and measure TTFT, throughput, and
how many tokens it spends thinking before committing to an answer.

Usage:
    python scripts/probe_model.py --model deepseek/deepseek-r1-0528-qwen3-8b --max-tokens 4096
"""

import argparse
import json
import time
import urllib.request

PROBE_PROMPT = (
    "A train travels 240 km in 3 hours, then 150 km in 2 hours. "
    "What is its average speed for the whole journey? "
    "Reason step by step and put your final answer in \\boxed{}."
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--model", required=True)
    parser.add_argument("--max-tokens", type=int, default=4096)
    parser.add_argument("--timeout", type=int, default=1800)
    parser.add_argument("--prompt", default=PROBE_PROMPT)
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    payload = {
        "model": args.model,
        "messages": [{"role": "user", "content": args.prompt}],
        "max_tokens": args.max_tokens,
        "temperature": 0.6,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    request = urllib.request.Request(
        base + "/chat/completions",
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    start = time.perf_counter()
    first_token = None
    reasoning_chars = 0
    content_chars = 0
    usage = {}
    finish = None
    with urllib.request.urlopen(request, timeout=args.timeout) as response:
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
                reasoning = delta.get("reasoning_content") or delta.get("reasoning") or ""
                content = delta.get("content") or ""
                if (reasoning or content) and first_token is None:
                    first_token = time.perf_counter() - start
                reasoning_chars += len(reasoning)
                content_chars += len(content)
                if choice.get("finish_reason"):
                    finish = choice["finish_reason"]
    total = time.perf_counter() - start
    completion = usage.get("completion_tokens", 0)
    print(json.dumps({
        "model": args.model,
        "max_tokens_requested": args.max_tokens,
        "completion_tokens": completion,
        "prompt_tokens": usage.get("prompt_tokens"),
        "reasoning_chars": reasoning_chars,
        "content_chars": content_chars,
        "ttft_seconds": round(first_token, 2) if first_token else None,
        "total_seconds": round(total, 2),
        "decode_tokens_per_second": round(completion / (total - first_token), 2) if first_token and total > first_token else None,
        "end_to_end_tokens_per_second": round(completion / total, 2) if total else None,
        "finish_reason": finish,
    }, indent=2))


if __name__ == "__main__":
    main()

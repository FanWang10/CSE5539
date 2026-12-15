#!/usr/bin/env python3
"""Compare system prompts for R1-distill style reasoning models.

The DeepSeek-R1 model card does not use a CoT system prompt, but in practice these
distills often fail to emit </think> and close their answer without one. This script
measures, on the same question, how prompt choice changes:
  - whether the model terminates on its own
  - how many tokens it spends thinking
  - whether an extractable final answer appears

    python -u scripts/prompt_ablation.py --cap 4096
"""

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from benchmark import extract_answer, grade  # noqa: E402

PROMPTS = {
    "raw": None,
    "cot_boxed": "Please reason step by step, and put your final answer within \\boxed{}.",
    "r1_cot": (
        "You are a helpful and harmless assistant. You are Qwen developed by Alibaba. "
        "You should think step-by-step."
    ),
    "commit": "Please reason step by step and then give your final answer within \\boxed{}.",
}


def run(base_url, model, question, system, cap, timeout=1800):
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": question}
    ]
    payload = {
        "model": model, "messages": messages, "max_tokens": cap, "temperature": 0.6,
        "stream": True, "stream_options": {"include_usage": True},
    }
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
    full = reasoning + content
    return {
        "tokens": usage.get("completion_tokens"), "reasoning_chars": len(reasoning),
        "content_chars": len(content), "finish": finish,
        "seconds": round(time.perf_counter() - start, 1),
        "prediction": extract_answer(full), "content_tail": content[-160:].replace("\n", " "),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://localhost:1234/v1")
    parser.add_argument("--model", default="deepseek/deepseek-r1-0528-qwen3-8b")
    parser.add_argument("--cap", type=int, default=4096)
    parser.add_argument("--level", type=int, default=1)
    args = parser.parse_args()

    rows = [json.loads(l) for l in (ROOT / "data/math500_test.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    row = next(r for r in rows if r["level"] == args.level)
    print(f"Question (L{row['level']}, {row['subject']}, {row['unique_id']}):\n{row['problem'][:300]}\n")
    print(f"Gold: {row['answer']}\n")
    print(f"cap = {args.cap} tokens\n")

    results = {}
    for name, system in PROMPTS.items():
        result = run(args.base_url, args.model, row["problem"], system, args.cap)
        result["correct"] = grade(result["prediction"], row["answer"], "math500")
        results[name] = result
        print(f"--- {name} ---")
        print(f"  system      : {str(system)[:70]}")
        print(f"  tokens      : {result['tokens']}   finish={result['finish']}   {result['seconds']}s")
        print(f"  reasoning   : {result['reasoning_chars']} chars   content: {result['content_chars']} chars")
        print(f"  prediction  : {result['prediction']!r}   correct={result['correct']}")
        print(f"  content tail: ...{result['content_tail']!r}")
        print(flush=True)

    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "prompt_ablation.json").write_text(json.dumps(results, indent=2) + "\n")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Verify what the local llama.cpp server actually returns for confidence signals.

The proposal's difficulty estimator wants token-level confidence. Two candidate
sources: the OpenAI `logprobs` / `top_logprobs` fields, and the server's native
`/completion` endpoint. This checks which of them really work rather than assuming.

    python -u scripts/check_logprobs.py
"""

import json
import urllib.request

BASE = "http://127.0.0.1:1236"
PROMPT = "What is 17 * 23? Think briefly, then give the answer."


def post(path, payload, timeout=300):
    request = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def main():
    print("=== 1. /v1/chat/completions with logprobs ===", flush=True)
    try:
        data = post("/v1/chat/completions", {
            "model": "dsr1-8b",
            "messages": [{"role": "user", "content": PROMPT}],
            "max_tokens": 120, "temperature": 0.6,
            "logprobs": True, "top_logprobs": 5,
        })
        choice = data["choices"][0]
        content = choice.get("message", {}).get("content") or ""
        lp = choice.get("logprobs")
        print(f"  content: {content[:80]!r}")
        if lp:
            tokens = lp.get("content") or []
            print(f"  logprobs PRESENT: {len(tokens)} token entries")
            for entry in tokens[:5]:
                tops = entry.get("top_logprobs") or []
                print(f"    {entry.get('token')!r:>12}  logprob={entry.get('logprob')}  "
                      f"top={[(t.get('token'), round(t.get('logprob', 0), 2)) for t in tops[:3]]}")
        else:
            print("  logprobs MISSING from response (field absent or null)")
        print(f"  reasoning_content present: {'reasoning_content' in choice.get('message', {})}")
    except Exception as exc:
        print(f"  ERROR {type(exc).__name__}: {exc}")

    print("\n=== 2. native /completion with n_probs ===", flush=True)
    try:
        data = post("/completion", {
            "prompt": PROMPT, "n_predict": 120, "temperature": 0.6,
            "n_probs": 5, "return_tokens": True,
        })
        print(f"  completion_probabilities present: {'completion_probabilities' in data}")
        probs = data.get("completion_probabilities") or []
        print(f"  entries: {len(probs)}")
        for entry in probs[:5]:
            tops = entry.get("top_probs") or []
            print(f"    {entry.get('token')!r:>12}  prob={entry.get('prob')}  "
                  f"top={[(t.get('token'), t.get('prob')) for t in tops[:3]]}")
    except Exception as exc:
        print(f"  ERROR {type(exc).__name__}: {exc}")

    print("\n=== 3. /props (server capabilities) ===", flush=True)
    try:
        data = post("/props", {})
        keys = sorted(data.keys())
        print(f"  keys: {keys}")
        for key in ("chat_template", "default_generation_settings", "total_slots"):
            if key in data:
                value = data[key]
                print(f"  {key}: {str(value)[:200]}")
    except Exception as exc:
        print(f"  ERROR {type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()

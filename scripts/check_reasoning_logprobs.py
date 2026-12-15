#!/usr/bin/env python3
"""Do streamed logprobs cover reasoning tokens, or only the visible answer?

The difficulty estimator needs confidence over the *thinking* tokens. With
`--reasoning-format deepseek` the server splits thinking into `reasoning_content`,
so `logprobs.content` may correspond only to the answer. This determines whether we
can read thinking confidence from the stream at all.

    python -u scripts/check_reasoning_logprobs.py
"""

import json
import urllib.request

BASE = "http://127.0.0.1:1236"
PROMPT = "What is 17 * 23? Think step by step, then give the final answer."

payload = {
    "model": "dsr1-8b",
    "messages": [{"role": "user", "content": PROMPT}],
    "max_tokens": 400,
    "temperature": 0.6,
    "stream": True,
    "logprobs": True,
    "top_logprobs": 3,
    "stream_options": {"include_usage": True},
}

request = urllib.request.Request(BASE + "/v1/chat/completions",
                                 data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json"})

reasoning_tokens, content_tokens = [], []
n_reasoning_chars, n_content_chars = 0, 0
usage = {}

with urllib.request.urlopen(request, timeout=600) as response:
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
            n_reasoning_chars += len(reasoning)
            n_content_chars += len(content)
            lp = choice.get("logprobs") or {}
            for entry in (lp.get("content") or []):
                # Attribute each logprob entry to whichever channel produced text.
                if content:
                    content_tokens.append(entry)
                else:
                    reasoning_tokens.append(entry)

print(f"reasoning chars: {n_reasoning_chars}")
print(f"content chars:   {n_content_chars}")
print(f"logprob entries attributed to REASONING: {len(reasoning_tokens)}")
print(f"logprob entries attributed to CONTENT:   {len(content_tokens)}")
print(f"usage: {usage}")

if reasoning_tokens:
    print("\nfirst reasoning logprob entries:")
    for entry in reasoning_tokens[:6]:
        tops = entry.get("top_logprobs") or []
        print(f"  {entry.get('token')!r:>14}  lp={entry.get('logprob')}  "
              f"top={[(t.get('token'), round(t.get('logprob', 0), 2)) for t in tops[:3]]}")
    print("\nlast reasoning logprob entries:")
    for entry in reasoning_tokens[-4:]:
        print(f"  {entry.get('token')!r:>14}  lp={entry.get('logprob')}")
else:
    print("\nNO logprobs for reasoning tokens -> thinking confidence is NOT observable "
          "via /v1/chat/completions.")

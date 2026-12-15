#!/usr/bin/env python3
"""Offline tests for forced_budget.py against a fake server.

The fake model "thinks" one token per word, wants to close its thinking after ``natural`` words,
and answers with a boxed result. Both the llama-server and the vLLM endpoint shapes are exercised.

    python scripts/test_forced_budget.py
"""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from forced_budget import generate_budgeted  # noqa: E402
from reasoning_client import ExternalServer, LlamaServer  # noqa: E402

NATURAL = 50          # words the fake model thinks before trying to close
ANSWER = "The answer is \\boxed{42}."
CALLS = []


def fake_completion(prompt: str, max_tokens: int, stop):
    """Continue the prompt. Thinking: up to NATURAL words since the last 'Wait', then </think>."""
    if "</think>" in prompt:
        words = ANSWER.split()
        text = " ".join(words[:max_tokens])
        return text, min(len(words), max_tokens), "length" if max_tokens < len(words) else "stop"
    tail = prompt.rsplit("<think>", 1)[1].rsplit("Wait", 1)[-1]
    already = len(tail.split())
    want = max(1, NATURAL - already)
    n = min(want, max_tokens)
    # a paragraph break every 10 words, so the boundary cut has somewhere to go
    text = "".join(" step" if (already + i) % 10 or not already + i else "\n\nstep"
                   for i in range(n))
    if n == want:
        # vLLM strips the stop string; emulate it
        return text, n, "stop"
    return text, n, "length"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, obj):
        body = json.dumps(obj).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        CALLS.append((self.path, data))
        if self.path == "/apply-template":
            q = data["messages"][-1]["content"]
            return self._send({"prompt": f"<|User|>{q}<|Assistant|><think>\n"})
        if self.path == "/tokenize":
            if "messages" in data:
                return self._send({"tokens": [1, 2, 3]})
            text = data.get("content", data.get("prompt", ""))
            return self._send({"tokens": list(range(max(1, len(text.split()))))})
        if self.path == "/detokenize":
            return self._send({"prompt": "<|im_start|>user\nQ<|im_end|>\n<|im_start|>assistant\n"})
        if self.path == "/v1/completions":
            text, n, finish = fake_completion(data["prompt"], data["max_tokens"], data.get("stop"))
            return self._send({"choices": [{"text": text, "finish_reason": finish}],
                               "usage": {"completion_tokens": n, "prompt_tokens": 10}})
        self.send_response(404)
        self.end_headers()

    def do_GET(self):
        self._send({"status": "ok"})


def main():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}"

    llama = LlamaServer(".", "fake", port=httpd.server_address[1])
    vllm = ExternalServer(url, alias="fake")
    failures = []

    def check(name, cond, detail=""):
        print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))
        if not cond:
            failures.append(name)

    for label, server in (("llama", llama), ("vllm", vllm)):
        # cap above natural length: thinking stops naturally, budget irrelevant
        g = generate_budgeted(server, "Q", 512, mode="cap")
        check(f"{label} cap 512 ends naturally", g.think_end == "natural" and g.reasoning_tokens == NATURAL,
              f"{g.think_end}, {g.reasoning_tokens}")
        check(f"{label} cap answers", "\\boxed{42}" in g.content and not g.error, g.error or g.content)

        # cap below natural length: truncated at the budget
        g = generate_budgeted(server, "Q", 20, mode="cap")
        check(f"{label} cap 20 binds", g.think_end == "budget" and g.reasoning_tokens == 20,
              f"{g.think_end}, {g.reasoning_tokens}")

        # force above natural length: thinking runs to the budget via Waits
        g = generate_budgeted(server, "Q", 200, mode="force")
        check(f"{label} force 200 reaches budget",
              g.think_end == "budget" and g.reasoning_tokens == 200 and g.waits >= 3,
              f"{g.think_end}, {g.reasoning_tokens}, waits={g.waits}")
        check(f"{label} force inserts Wait", g.reasoning.count("Wait") == g.waits)
        check(f"{label} force never leaks </think> into thinking", "</think>" not in g.reasoning)
        d = g.to_dict()
        check(f"{label} record fields", d["hit_budget"] and d["budget_mode"] == "force"
              and d["completion_tokens"] == d["reasoning_tokens"] + d["content_tokens"]
              and d["empty_answer"] is False)

        # wait limit
        g = generate_budgeted(server, "Q", 10_000, mode="force", max_waits=2)
        check(f"{label} wait limit", g.think_end == "wait_limit" and g.waits == 2,
              f"{g.think_end}, waits={g.waits}")

        # answer cap
        g = generate_budgeted(server, "Q", 512, mode="cap", answer_tokens=2)
        check(f"{label} answer cap", g.answer_truncated and g.content_tokens == 2)

        # boundary cut: backs off from 20 to the break before word 11
        g = generate_budgeted(server, "Q", 20, mode="cap", cut_at="boundary")
        check(f"{label} boundary cut backs off", g.think_end == "budget" and g.reasoning_tokens == 10
              and g.backoff_tokens == 10 and not g.reasoning.endswith("\n\n"),
              f"{g.reasoning_tokens}, backoff={g.backoff_tokens}")
        g = generate_budgeted(server, "Q", 20, mode="cap", cut_at="boundary", max_backoff=5)
        check(f"{label} boundary cut bounded", g.reasoning_tokens == 20 and g.backoff_tokens == 0)

        # exit text: inserted before </think> only when the budget cut the thinking
        before = len(CALLS)
        g = generate_budgeted(server, "Q", 20, mode="cap", exit_text="\nTIME UP.")
        answer_prompt = [d["prompt"] for p, d in CALLS[before:] if p == "/v1/completions"][-1]
        check(f"{label} exit text before </think>", answer_prompt.endswith("TIME UP.\n</think>\n\n")
              and "TIME UP" not in g.reasoning and g.reasoning_tokens == 20 and g.to_dict()["exit_text"])
        before = len(CALLS)
        g = generate_budgeted(server, "Q", 512, mode="cap", exit_text="\nTIME UP.")
        answer_prompt = [d["prompt"] for p, d in CALLS[before:] if p == "/v1/completions"][-1]
        check(f"{label} exit text skipped on natural end", "TIME UP" not in answer_prompt
              and g.exit_text is None)

        # unbudgeted
        g = generate_budgeted(server, "Q", -1, mode="cap")
        check(f"{label} unbudgeted", g.think_end == "natural" and g.thinking_budget is None)

    # vLLM path must open the think block itself (Qwen3-style template)
    prompts = [d["prompt"] for p, d in CALLS if p == "/v1/completions" and "im_start" in d["prompt"]]
    check("qwen template gets <think> appended",
          prompts and all(p.count("<think>") == 1 for p in prompts))
    prompts = [d["prompt"] for p, d in CALLS if p == "/v1/completions" and "<|User|>" in d["prompt"]]
    check("r1 template not double-opened", prompts and all(p.count("<think>") == 1 for p in prompts))

    try:
        generate_budgeted(llama, "Q", -1, mode="force")
        check("force without budget rejected", False)
    except ValueError:
        check("force without budget rejected", True)

    httpd.shutdown()
    print(f"\n{'ALL PASS' if not failures else f'{len(failures)} FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

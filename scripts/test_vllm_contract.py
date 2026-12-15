#!/usr/bin/env python3
"""Verify the exact vLLM contract our OSC arms depend on, against a stub. No GPU, no network.

Everything here was learned by losing queue time on Cardinal, so each assertion corresponds to a real
failure from that sequence:

  A  base URL must be the ROOT. `generate()` appends "/v1/chat/completions", so a base ending in /v1
     requests /v1/v1/chat/completions and gets a 404. That 404 is invisible: generate() stores it in
     result.error and returns an empty Generation, which reads as "the reasoning parser is wrong".
     Measured: three OSC jobs, and every arm would have failed the same way.

  B  vLLM streams reasoning in `delta.reasoning`, NOT `reasoning_content`. Our client already tries
     both, and this pins that so a future refactor cannot drop the fallback.

  C  `thinking_token_budget` is a real per-request field and it binds (measured 176 -> 76 completion
     tokens at budget 64). The arms need it because the local MATH500 baselines used llama.cpp's
     --reasoning-budget 2048; without it the OSC arms measure a different thing.

  D  the served model id must be sent, not our registry key. vLLM serves "Qwen/Qwen3-4B" and rejects
     "qwen3-4b".

    python -u scripts/test_vllm_contract.py
"""

from __future__ import annotations

import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reasoning_client as rc  # noqa: E402

PASS, FAIL = [], []
SEEN = {"paths": [], "bodies": []}


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  [{'ok  ' if cond else 'FAIL'}] {name}" + (f"   {detail}" if detail else ""))


class VllmStub(http.server.BaseHTTPRequestHandler):
    """Mimics vLLM 0.23: /v1/chat/completions, delta.reasoning, thinking_token_budget honoured."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        return

    def do_GET(self):  # noqa: N802
        if self.path.rstrip("/") in ("", "/health", "/v1/models"):
            body = json.dumps({"object": "list", "data": [{"id": "Qwen/Qwen3-4B"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    def do_POST(self):  # noqa: N802
        n = int(self.headers.get("Content-Length") or 0)
        payload = json.loads(self.rfile.read(n) or b"{}")
        SEEN["paths"].append(self.path)
        SEEN["bodies"].append(payload)

        if self.path != "/v1/chat/completions":
            self.send_response(404)          # exactly what the double-/v1 base produced
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if (payload.get("model") or "") != "Qwen/Qwen3-4B":
            self.send_response(400)          # wrong model id
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        # A thinking budget SHORTENS the reasoning, which is the behaviour the probe measured.
        # The divisor matters: an earlier version used budget//8, and with budget=64 that is 8 -- the
        # same count as unbudgeted, so the assertion "budgeted emits fewer" failed on a correct client.
        # The bug was in this stub, not in the code under test.
        budget = payload.get("thinking_token_budget")
        n_reason = 8 if budget is None else max(1, min(8, int(budget) // 32))

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        def send(obj):
            self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
            self.wfile.flush()

        send({"choices": [{"delta": {"role": "assistant", "content": ""}}]})
        for i in range(n_reason):
            send({"choices": [{"delta": {"reasoning": f"step{i} "}}]})
        send({"choices": [{"delta": {"content": "The answer is 4."}}]})
        send({"choices": [{"delta": {}, "finish_reason": "stop"}],
              "usage": {"completion_tokens": n_reason + 5, "prompt_tokens": 10}})
        self.wfile.write(b"data: [DONE]\n\n")
        self.wfile.flush()


httpd = socketserver.ThreadingTCPServer(("127.0.0.1", 0), VllmStub)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()

SPEC = {"key": "qwen3-4b", "path": Path("/nonexistent"), "port": 1252, "ctx": 16384, "kv": "f16"}

print("=" * 78)
print("THE vLLM CONTRACT THE OSC ARMS DEPEND ON")
print("=" * 78)

print("\n=== A: the base URL must be the ROOT ===")
SEEN["paths"].clear()
r_bad = rc.generate(f"http://127.0.0.1:{port}/v1", "q?", max_tokens=64,
                    want_logprobs=False, timeout=10, model_alias="Qwen/Qwen3-4B")
check("a /v1 base produces the double-path 404",
      "/v1/v1/" in (SEEN["paths"][0] if SEEN["paths"] else ""),
      f"path={SEEN['paths'][:1]}")
check("and the client reports it in result.error rather than raising",
      "404" in str(r_bad.to_dict().get("error")),
      str(r_bad.to_dict().get("error")))

SEEN["paths"].clear()
r_ok = rc.generate(f"http://127.0.0.1:{port}", "q?", max_tokens=64,
                   want_logprobs=False, timeout=10, model_alias="Qwen/Qwen3-4B")
check("the ROOT base produces the correct path",
      (SEEN["paths"][0] if SEEN["paths"] else "") == "/v1/chat/completions",
      f"path={SEEN['paths'][:1]}")
check("and the call succeeds", r_ok.to_dict().get("error") is None,
      str(r_ok.to_dict().get("error")))

print("\n=== B: reasoning arrives in delta.reasoning ===")
d_ok = r_ok.to_dict()
check("reasoning channel is non-empty", (d_ok.get("reasoning_tokens") or 0) > 0,
      f"reasoning_tokens={d_ok.get('reasoning_tokens')}")
check("reasoning text was captured", bool(d_ok.get("reasoning")),
      repr((d_ok.get("reasoning") or "")[:30]))
check("answer channel is non-empty", (d_ok.get("content_tokens") or 0) > 0,
      f"content_tokens={d_ok.get('content_tokens')}")

print("\n=== C: thinking_token_budget is sent, and it binds ===")
SEEN["bodies"].clear()
srv_budget = rc.make_server_for(SPEC, budget=64)
# make_server_for only returns an ExternalServer when the env var is set; set it for this check.
import os
os.environ["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}"
os.environ["CSE5539_SERVER_MODEL"] = "Qwen/Qwen3-4B"
srv_budget = rc.make_server_for(SPEC, budget=64)
check("make_server_for returns an ExternalServer with the requested budget",
      isinstance(srv_budget, rc.ExternalServer) and srv_budget.budget == 64,
      f"{type(srv_budget).__name__} budget={getattr(srv_budget, 'budget', None)}")
r_b = rc.generate(srv_budget, "q?", max_tokens=256, want_logprobs=False, timeout=10)
body = SEEN["bodies"][-1] if SEEN["bodies"] else {}
check("the request carries thinking_token_budget=64",
      body.get("thinking_token_budget") == 64, str(body.get("thinking_token_budget")))
check("the model field is the SERVED id, not the registry key",
      body.get("model") == "Qwen/Qwen3-4B", repr(body.get("model")))
r_unb = rc.generate(f"http://127.0.0.1:{port}", "q?", max_tokens=256,
                    want_logprobs=False, timeout=10, model_alias="Qwen/Qwen3-4B")
check("a budgeted call emits fewer reasoning tokens than an unbudgeted one",
      (r_b.to_dict().get("reasoning_tokens") or 0) < (r_unb.to_dict().get("reasoning_tokens") or 0),
      f"budgeted={r_b.to_dict().get('reasoning_tokens')} "
      f"unbudgeted={r_unb.to_dict().get('reasoning_tokens')}")

print("\n=== D: a wrong model id is rejected, and says so ===")
os.environ.pop("CSE5539_SERVER_MODEL", None)
srv_wrong = rc.make_server_for(SPEC, budget=64)      # falls back to the registry key
check("without the override the alias is the registry key",
      srv_wrong.alias == "qwen3-4b", srv_wrong.alias)
r_w = rc.generate(srv_wrong, "q?", max_tokens=64, want_logprobs=False, timeout=10)
check("the stub rejects it", r_w.to_dict().get("error") is not None,
      str(r_w.to_dict().get("error")))
check("and the error names 400, not merely 'empty'",
      "400" in str(r_w.to_dict().get("error")), str(r_w.to_dict().get("error")))

for k in ("CSE5539_SERVER_URL", "CSE5539_SERVER_MODEL"):
    os.environ.pop(k, None)
httpd.shutdown()

print(f"\n{'=' * 78}")
print(f"passed {len(PASS)}   failed {len(FAIL)}")
if FAIL:
    for f in FAIL:
        print(f"  FAILED: {f}")
    raise SystemExit(1)
print("vLLM contract verified: root base url, delta.reasoning, working budget, served model id")
print("=" * 78)

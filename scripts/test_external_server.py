#!/usr/bin/env python3
"""Tests for the EXTERNAL-server path, which exists so arms can run on OSC.

No GPU, no network. What is under test is the seam that decides where generations come from, and the
one property that would silently corrupt a comparison if it were wrong.

Each case is a real hazard rather than a hypothetical:

  A  an unreachable external URL   must raise immediately and name the URL, not fail question by
                                   question. A runner that produced N zero-token records instead
                                   would read as N model failures -- the 2026-10-03 defect.
  B  a reachable external URL      must produce a working server object with the right base_url, so
                                   generate() and every arm work unchanged.
  C  the budget is NOT enforced    the external path must SAY so. llama.cpp takes --reasoning-budget
                                   as a server flag; an OpenAI-style endpoint has none, and the
                                   per-request substitutes are the fields this project measured to be
                                   silently ignored. A comparison that believed otherwise would
                                   contrast bounded thinking with unbounded thinking -- the same class
                                   of error as the answer-cap artifact that cost three measurements.
  D  stop() is a genuine no-op     stopping a server we did not start would break the next arm in the
                                   same batch job.
  E  the choice is one seam        --server-url must win over --remote, because on OSC both could be
                                   set and the external URL is the specific, local truth.

    python -u scripts/test_external_server.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import reasoning_client as rc  # noqa: E402

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  [{'ok  ' if cond else 'FAIL'}] {name}" + (f"   {detail}" if detail else ""))


SPEC = {"key": "qwen3-4b", "path": Path("/nonexistent/model.gguf"), "port": 1252,
        "ctx": 16384, "kv": "f16"}


def clear_env():
    for k in ("CSE5539_SERVER_URL", "CSE5539_REMOTE"):
        os.environ.pop(k, None)


print("=== A: an unreachable external URL fails immediately and names the URL ===")
clear_env()
os.environ["CSE5539_SERVER_URL"] = "http://127.0.0.1:9/v1"   # port 9 is discard; nothing listens
srv = rc.make_server_for(SPEC, budget=256)
check("make_server_for returns an ExternalServer", isinstance(srv, rc.ExternalServer),
      type(srv).__name__)
raised = None
try:
    srv.start()
except Exception as exc:          # noqa: BLE001 -- the point is that it raises at all
    raised = exc
check("start() raises rather than passing silently", raised is not None,
      f"{type(raised).__name__}" if raised else "no exception")
check("the error names the URL", raised is not None and "127.0.0.1:9" in str(raised),
      str(raised)[:70] if raised else "")
check("is_alive() is False for a dead endpoint", srv.is_alive() is False)

print("\n=== B: a reachable endpoint yields a working server object ===")
clear_env()
# A URL that does answer: this repository's own root is not HTTP, so use a real local echo via
# http.server in a thread -- no network access, no GPU.
import http.server
import socketserver
import threading


class _Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):                      # noqa: N802
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b'{"ok": true}')

    def log_message(self, *a):
        return


httpd = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()

os.environ["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}/v1"
srv2 = rc.make_server_for(SPEC, budget=256)
check("base_url is the external URL", srv2.base_url == f"http://127.0.0.1:{port}/v1",
      srv2.base_url)
check("alias comes from the spec", srv2.alias == "qwen3-4b", srv2.alias)
check("start() succeeds against a live endpoint", srv2.start() is srv2)
check("is_alive() is True", srv2.is_alive() is True)

print("\n=== C: the budget is not enforced, and the path says so ===")
check("external_server_ignores_budget() is True", rc.external_server_ignores_budget() is True)
check("the object still RECORDS the requested budget", srv2.budget == 256, str(srv2.budget))
clear_env()
os.environ["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}/v1"
check("...and the helper is False once the env var is cleared",
      (clear_env() or rc.external_server_ignores_budget()) is False)

print("\n=== D: stop() is a genuine no-op, so the next arm still works ===")
os.environ["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}/v1"
srv3 = rc.make_server_for(SPEC, budget=256)
srv3.start()
check("stop() returns without raising", srv3.stop() is None)
check("the server still answers after stop()", srv3.is_alive() is True,
      "stopping a server we did not start must not kill it")
with srv3 as s:
    check("context manager yields the same object", s is srv3)

print("\n=== E: one seam, and --server-url wins over --remote ===")
clear_env()
os.environ["CSE5539_REMOTE"] = "1"
os.environ["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}/v1"
chosen = rc.make_server_for(SPEC, budget=256)
check("external beats remote", isinstance(chosen, rc.ExternalServer), type(chosen).__name__)
clear_env()
os.environ["CSE5539_REMOTE"] = "1"
os.environ.pop("CSE5539_SERVER_URL", None)
check("with no external URL, the remote path is still reachable",
      rc.server_url_override() is None and rc.remote_enabled() is True)
clear_env()

httpd.shutdown()

print(f"\n{'=' * 70}")
print(f"passed {len(PASS)}   failed {len(FAIL)}")
if FAIL:
    for f in FAIL:
        print(f"  FAILED: {f}")
    raise SystemExit(1)
print("external-server path verified")
print("=" * 70)

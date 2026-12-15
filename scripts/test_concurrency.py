#!/usr/bin/env python3
"""Prove the concurrent path works end to end, against a stub server. No GPU, no network.

WHAT IS UNDER TEST. `--concurrency N` asks every (question, sample) pair through a thread pool so a
batching server has something to batch. The risk in that change is NOT speed -- it is that several
threads now append to one jsonl file and build one consensus record per question. So the properties
that matter are:

  A  every requested trace is written, and the file still PARSES line by line (a torn line would
     silently lose a trace, and the arm would look shorter than it is)
  B  the concurrency is real -- the stub records how many requests overlap, and it must exceed 1,
     otherwise the flag is a no-op that just looks like it worked
  C  the result is IDENTICAL to the sequential run: same trace count, same consensus, same accuracy.
     Concurrency must change wall clock and nothing else.
  D  a batch server's answers are attributed to the right question. The stub replies with a number
     derived from the QUESTION, so a mis-keyed gather shows up as wrong consensus rather than
     passing quietly.
  E  a dead server still aborts the arm instead of being recorded as N model failures -- the defect
     that once wrote 14 zero-token records reading as ~43% accuracy.

    python -u scripts/test_concurrency.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 6
SAMPLES = 2

PASS, FAIL = [], []


def check(name, cond, detail=""):
    (PASS if cond else FAIL).append(name)
    print(f"  [{'ok  ' if cond else 'FAIL'}] {name}" + (f"   {detail}" if detail else ""))


class Stub:
    """A batching OpenAI-style server. Tracks overlap so concurrency can be PROVEN, not assumed."""

    def __init__(self):
        self.inflight = 0
        self.max_inflight = 0
        self.requests = 0
        self.lock = threading.Lock()
        self.fail_after = None       # set to an int to simulate the server dying mid-arm

    def note_start(self):
        with self.lock:
            self.inflight += 1
            self.requests += 1
            self.max_inflight = max(self.max_inflight, self.inflight)
            return self.requests

    def note_end(self):
        with self.lock:
            self.inflight -= 1


STUB = Stub()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        return

    def do_GET(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        n = STUB.note_start()
        try:
            # A small delay so concurrent requests genuinely OVERLAP. Without it the stub answers in
            # well under a millisecond, requests finish before their peers even start, and
            # max_inflight never rises above 1 -- the concurrency assertion would then fail on a
            # correct implementation, or worse, pass while proving nothing.
            time.sleep(0.15)
            if STUB.fail_after is not None and n > STUB.fail_after:
                # Simulate a dead server: an unreachable endpoint during a generation.
                self.send_response(500)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return

            question = ""
            for msg in body.get("messages") or []:
                if msg.get("role") == "user":
                    question = msg.get("content") or ""
                    break
            # The answer is DERIVED FROM THE QUESTION, so a mis-attributed reply is visible.
            number = abs(hash(question)) % 900 + 100
            reasoning = "Let me work it out. " * 3
            answer = f"The answer is \\boxed{{{number}}}."

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()

            def send(obj):
                self.wfile.write(b"data: " + json.dumps(obj).encode() + b"\n\n")
                self.wfile.flush()

            for piece in (reasoning[:20], reasoning[20:]):
                send({"choices": [{"delta": {"reasoning_content": piece}}]})
            for piece in (answer[:12], answer[12:]):
                send({"choices": [{"delta": {"content": piece}}]})
            send({"choices": [{"delta": {}, "finish_reason": "stop"}],
                  "usage": {"completion_tokens": 40, "prompt_tokens": 20}})
            self.wfile.write(b"data: [DONE]\n\n")
            self.wfile.flush()
        finally:
            STUB.note_end()


def run_arm(port, out_dir, concurrency, fail_after=None, mode="sc", samples=SAMPLES):
    STUB.__init__()
    STUB.fail_after = fail_after
    env = dict(os.environ)
    env["CSE5539_SERVER_URL"] = f"http://127.0.0.1:{port}/v1"
    cmd = [sys.executable, "-u", str(ROOT / "scripts" / "run_experiment.py"),
           "--mode", mode, "--model", "qwen3-4b", "--dataset", "math500",
           "--limit", str(LIMIT), "--samples", str(samples),
           "--budget", "256", "--budgets", "256",
           "--seed", "7781", "--temperature", "0.6", "--answer-cap", "40000",
           "--concurrency", str(concurrency), "--output", str(out_dir)]
    proc = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    return proc


def read_records(out_dir):
    gp = out_dir / "generations.jsonl"
    if not gp.exists():
        return []
    rows = []
    for line in gp.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))     # raises if any line is torn -- that is test A
    return rows


print("=" * 78)
print("CONCURRENCY: does it work, and does it change anything besides wall clock?")
print("=" * 78)

httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
port = httpd.server_address[1]
threading.Thread(target=httpd.serve_forever, daemon=True).start()

with tempfile.TemporaryDirectory() as td:
    td = Path(td)

    print("\n=== sequential baseline (--concurrency 1) ===")
    seq = run_arm(port, td / "seq", 1)
    seq_rows = read_records(td / "seq")
    seq_overlap = STUB.max_inflight
    seq_summary = json.loads((td / "seq" / "summary.json").read_text()) \
        if (td / "seq" / "summary.json").exists() else {}
    print(f"  exit={seq.returncode}  traces={len(seq_rows)}  max overlap={seq_overlap}")
    # The question count comes from the SUMMARY, not from --limit: math500 is STRATIFIED, so
    # `--limit 6` yields 5 questions (one per level) and asserting 6 x samples made a correct run
    # look broken. summary["overall"]["n"] is what the runner itself counted.
    seq_n = (seq_summary.get("overall") or {}).get("n", 0)
    check("A sequential run writes every trace and the file parses",
          seq_n > 0 and len(seq_rows) == seq_n * SAMPLES,
          f"{len(seq_rows)} traces for {seq_n} questions x {SAMPLES}")
    check("B sequential overlap is 1 (the control for the next test)", seq_overlap == 1,
          f"max_inflight={seq_overlap}")

    print("\n=== concurrent (--concurrency 6) ===")
    run_arm(port, td / "par", 6)
    par_rows = read_records(td / "par")
    par_overlap = STUB.max_inflight
    par_summary = json.loads((td / "par" / "summary.json").read_text()) \
        if (td / "par" / "summary.json").exists() else {}
    print(f"  traces={len(par_rows)}  max overlap={par_overlap}")
    par_n = (par_summary.get("overall") or {}).get("n", 0)
    check("A concurrent run writes every trace and every line parses",
          par_n > 0 and len(par_rows) == par_n * SAMPLES,
          f"{len(par_rows)} traces for {par_n} questions x {SAMPLES}")
    check("B concurrency actually overlaps requests (>1 in flight)", par_overlap > 1,
          f"max_inflight={par_overlap}")

    seq_answers = sorted((str(r["id"]), r.get("prediction") or "") for r in seq_rows)
    par_answers = sorted((str(r["id"]), r.get("prediction") or "") for r in par_rows)
    check("C the same (question, reply) pairs came out, so answers are attributed correctly",
          seq_answers == par_answers,
          "identical" if seq_answers == par_answers else "MISMATCH")
    seq_acc = (seq_summary.get("overall") or {}).get("accuracy")
    par_acc = (par_summary.get("overall") or {}).get("accuracy")
    check("C consensus and accuracy are unchanged by concurrency",
          seq_acc is not None and seq_acc == par_acc,
          f"seq={seq_acc} par={par_acc}")

    print("\n=== F: a FIXED arm behind --concurrency must still take ONE trace per question ===")
    # This is the regression test for a real bug. The runner computes
    #     samples = 1 if args.mode != "sc" else args.samples
    # but ask_concurrently() built its work list from args.samples, which DEFAULTS TO 4. So every fixed
    # or greedy arm run with --concurrency > 1 took four traces per question: 480 where 120 were
    # intended, four times the GPU time, and it was only visible because the progress counter read
    # "20/480" while the arm reported "questions: 120".
    fixed = run_arm(port, td / "fixed", 4, mode="fixed", samples=4)
    fixed_rows = read_records(td / "fixed")
    fixed_summary = json.loads((td / "fixed" / "summary.json").read_text()) \
        if (td / "fixed" / "summary.json").exists() else {}
    fixed_n = (fixed_summary.get("overall") or {}).get("n", 0)
    fixed_ids = len({str(r.get("id")) for r in fixed_rows})
    print(f"  exit={fixed.returncode}  records={len(fixed_rows)}  distinct questions={fixed_ids}  "
          f"summary n={fixed_n}")
    check("F a fixed arm writes ONE record per question, not one per sample",
          len(fixed_rows) == fixed_ids == fixed_n,
          f"records={len(fixed_rows)} ids={fixed_ids} n={fixed_n}")
    # NOT compared against LIMIT. math500 is stratified, so --limit 6 selects five questions; asserting
    # six made a correct run look broken here once already, and the count that matters is the summary's.
    check("F it did not silently run 4 samples per question",
          len(fixed_rows) != fixed_n * 4,
          f"records={len(fixed_rows)} (would be {fixed_n * 4} if buggy)")

    print("\n=== dead server mid-arm ===")
    died = run_arm(port, td / "dead", 4, fail_after=3)
    died_rows = read_records(td / "dead")
    wrote_summary = (td / "dead" / "summary.json").exists()
    print(f"  exit={died.returncode}  traces={len(died_rows)}  summary={wrote_summary}")
    check("E a dead server aborts the arm (non-zero exit)", died.returncode != 0,
          f"exit={died.returncode}")
    check("E no summary is written for a failed arm", not wrote_summary,
          "no summary.json" if not wrote_summary else "SUMMARY EXISTS")

httpd.shutdown()

print(f"\n{'=' * 78}")
print(f"passed {len(PASS)}   failed {len(FAIL)}")
if FAIL:
    for f in FAIL:
        print(f"  FAILED: {f}")
    raise SystemExit(1)
print("concurrency verified: same result, more overlap")
print("=" * 78)

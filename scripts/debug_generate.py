#!/usr/bin/env python3
"""Minimal single-generation debug for one model. Prints each stage so a hang is locatable.

    python -u scripts/debug_generate.py --model r1-distill-7b --budget -1 --max-tokens 2048
"""

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import models as model_registry  # noqa: E402
from reasoning_client import LlamaServer, generate  # noqa: E402

QUESTION = ("Convert the point $(0,3)$ in rectangular coordinates to polar coordinates, "
            "in the form $(r,\\theta)$ with $r > 0$ and $0 \\le \\theta < 2 \\pi.$")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--budget", type=int, default=-1)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()

    spec = model_registry.spec(args.model)
    print(f"model     : {args.model}")
    print(f"path      : {spec['path']}")
    print(f"exists    : {spec['path'].exists()}")
    print(f"ctx       : {spec['ctx']}  kv: {spec['kv']}  port: {spec['port']}")
    print(f"budget    : {args.budget}   max_tokens: {args.max_tokens}", flush=True)

    server = LlamaServer(spec["path"], spec["key"], port=spec["port"], ctx=spec["ctx"],
                         kv=spec["kv"], budget=args.budget, threads=8)
    print("\ncommand:")
    print("  " + " ".join(server.command()), flush=True)

    print("\n[1/3] starting server ...", flush=True)
    t0 = time.perf_counter()
    server.start(timeout=600)
    print(f"      ready in {time.perf_counter() - t0:.1f}s", flush=True)

    try:
        print(f"\n[2/3] generating (client timeout {args.timeout}s) ...", flush=True)
        t0 = time.perf_counter()
        result = generate(server, QUESTION, max_tokens=args.max_tokens,
                          answer_cap=0, want_logprobs=True, timeout=args.timeout)
        print(f"      returned in {time.perf_counter() - t0:.1f}s", flush=True)
        print(f"      error          : {result.error}")
        print(f"      finish_reason  : {result.finish_reason}")
        print(f"      completion_tok : {result.completion_tokens}")
        print(f"      reasoning_tok  : {result.reasoning_tokens}")
        print(f"      content_tok    : {result.content_tokens}")
        print(f"      ttft           : {result.ttft_seconds}")
        print(f"      mean_logprob   : {result.mean_logprob}")
        print(f"      reasoning head : {result.reasoning[:200]!r}")
        print(f"      content        : {result.content[:200]!r}")
    except Exception as exc:
        print(f"      EXCEPTION {type(exc).__name__}: {exc}", flush=True)
    finally:
        print("\n[3/3] stopping server", flush=True)
        server.stop()


if __name__ == "__main__":
    main()

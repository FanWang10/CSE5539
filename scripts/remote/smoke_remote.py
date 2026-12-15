#!/usr/bin/env python3
"""Pre-flight check for the remote (RTX 5090) execution path.

Starts a real server on the remote box through the same code path the experiments use,
runs one generation, prints what came back, and tears it down. Run this before trusting a
long suite to the remote machine - a silent misconfiguration there costs hours, and the
failure mode is not obvious from a stack trace.

    python scripts/remote/smoke_remote.py                       # default model, budget 1024
    python scripts/remote/smoke_remote.py --model qwq-32b --budget 4096 --ctx 32768
    python scripts/remote/smoke_remote.py --model r1-distill-7b --keep-server

Exit status is non-zero if the server did not start or the generation came back empty in
both channels.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

import models as model_registry  # noqa: E402
from reasoning_client import RemoteLlamaServer, generate  # noqa: E402

PROMPT = "What is 2 + 2? Answer with just the number."


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default="r1-distill-7b")
    parser.add_argument("--budget", type=int, default=1024,
                        help="thinking budget; -1 is unrestricted")
    parser.add_argument("--ctx", type=int, default=None)
    parser.add_argument("--max-tokens", type=int, default=2048)
    parser.add_argument("--keep-server", action="store_true",
                        help="leave the server running instead of stopping it")
    args = parser.parse_args()

    os.environ["CSE5539_REMOTE"] = "1"

    if args.model not in model_registry.REGISTRY:
        print(f"unknown model {args.model}; known: {sorted(model_registry.REGISTRY)}")
        return 2
    spec = model_registry.spec(args.model)

    server = RemoteLlamaServer(spec, budget=args.budget, ctx=args.ctx)
    print(f"host        : {server.host}:{server.port}")
    print(f"alias       : {server.alias}")
    print(f"remote model: {server.remote_model}")
    print(f"ctx / kv    : {server.ctx} / {server.kv}")
    print(f"budget      : {server.budget}")
    print("-" * 72, flush=True)

    try:
        server.start()
    except Exception as exc:
        print(f"START FAILED: {exc}")
        return 1
    print("server started", flush=True)

    try:
        result = generate(server, PROMPT, max_tokens=args.max_tokens,
                          temperature=0.6, answer_cap=4000)
        if result.error:
            print(f"GENERATION ERROR: {result.error}")
            return 1
        print(f"finish_reason      : {result.finish_reason}")
        print(f"completion_tokens  : {result.completion_tokens}")
        print(f"reasoning_tokens   : {result.reasoning_tokens}  ({len(result.reasoning)} chars)")
        print(f"content_tokens     : {result.content_tokens}  ({len(result.content)} chars)")
        print(f"reasoning logprobs : {len(result.reasoning_logprobs)}")
        print(f"content logprobs   : {len(result.content_logprobs)}")
        print(f"step_entropies     : {result.step_entropies()}")
        print(f"seconds            : {result.seconds}")
        print(f"reasoning (head)   : {result.reasoning[:160].replace(chr(10), ' ')}")
        print(f"content            : {result.content[:200].replace(chr(10), ' ')}")
        if not result.reasoning and not result.content:
            print("EMPTY in both channels - the remote path is not usable as configured.")
            return 1
    finally:
        if args.keep_server:
            print("\nleaving the server running (--keep-server)")
        else:
            server.stop()
            print("\nserver stopped")

    print("\nREMOTE PATH OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

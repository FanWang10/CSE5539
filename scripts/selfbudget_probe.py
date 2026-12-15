#!/usr/bin/env python3
"""Show what the model actually returns for the selfbudget prompt.

The smoke run produced a 0% parse rate with generation lengths of 300-1,700 tokens against the
2,100-3,800 the same questions take normally. That is not a parsing failure - the model is not
reasoning at all. The records store only derived counts, so the raw text has to be fetched
directly before any fix is guessed at.

Sends one question to the local server with exactly the phase-1 prompt and prints the whole
response.

    python -u scripts/selfbudget_probe.py
    python -u scripts/selfbudget_probe.py --placement prepend
    python -u scripts/selfbudget_probe.py --placement system
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import models  # noqa: E402
from run_experiment import SELFBUDGET_VERBATIM_TEMPLATE, question_of, load_dataset  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="r1-distill-7b")
    ap.add_argument("--dataset", default="math500")
    ap.add_argument("--id", default=None, help="question id to probe; default the first")
    ap.add_argument("--placement", choices=["prepend", "system"], default="prepend")
    ap.add_argument("--max-tokens", type=int, default=8192)
    args = ap.parse_args()

    spec = models.spec(args.model)
    rows = load_dataset(args.dataset)
    row = next((r for r in rows if str(r.get("id")) == str(args.id)), rows[0])
    question = question_of(row)

    print(f"model={args.model} port={spec['port']} question id={row.get('id')}")
    print(f"placement={args.placement}\n")

    if args.placement == "prepend":
        prompt = SELFBUDGET_VERBATIM_TEMPLATE + question
        system = None
    else:
        prompt, system = question, SELFBUDGET_VERBATIM_TEMPLATE

    print("--- the USER turn the model receives (first 700 chars) ---")
    print(prompt[:700])
    print("...")
    print(f"\n(len {len(prompt)} chars)\n")

    # Talk to the server directly so the full text comes back, including the thinking channel.
    import urllib.request

    url = f"http://127.0.0.1:{spec['port']}/v1/chat/completions"
    messages = ([{"role": "system", "content": system}] if system else []) + [
        {"role": "user", "content": prompt}]
    payload = json.dumps({
        "model": args.model, "messages": messages,
        "max_tokens": args.max_tokens, "temperature": 0.6,
    }).encode()
    request = urllib.request.Request(url, data=payload,
                                     headers={"Content-Type": "application/json"})
    print(f"POST {url} ...")
    try:
        with urllib.request.urlopen(request, timeout=1800) as response:
            body = json.loads(response.read().decode())
    except Exception as exc:
        print(f"  request failed: {exc}")
        print("  (is the server running? scripts/reasoning_client.py starts it per budget)")
        return 1

    choice = body["choices"][0]
    message = choice.get("message") or {}
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or message.get("reasoning") or ""
    usage = body.get("usage") or {}
    print(f"\nfinish_reason={choice.get('finish_reason')} usage={usage}")
    print(f"reasoning chars={len(reasoning)}  content chars={len(content)}")

    print("\n--- REASONING channel (first 900 chars) ---")
    print(reasoning[:900] or "(empty)")
    print("\n--- CONTENT channel (first 900 chars) ---")
    print(content[:900] or "(empty)")

    from grading import parse_budget_prediction
    value, how = parse_budget_prediction(reasoning + "\n" + content)
    print(f"\nparse_budget_prediction -> {value!r} ({how})")

    print("\n--- what the model needs to produce, from the template ---")
    print('  it must emit  <budget>NNNN</budget>  somewhere in its output')
    if value is None:
        print("  IT DID NOT. Compare the text above against the template's instruction:")
        print("  the template asks for the budget AND the solution inside <budget></budget> and")
        print("  <solution> </solution> tags - so a model that answers directly may be treating the")
        print("  tags as part of the question rather than as an output format.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

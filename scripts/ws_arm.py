#!/usr/bin/env python3
"""Run one weight-space arm through the code path that is known to work.

WHY THIS EXISTS RATHER THAN run_experiment.py. Nine submissions of scripts/osc/job_wsrun.sh failed. The
generations that landed carried `HTTPError: 404` and `HTTPError: 400`, while the probe in the same job -- which
calls reasoning_client.generate() directly -- succeeded against the same server, URL and alias. So the fault is
in how run_experiment builds its request for this model, not in the model, the server, or the network: three
different layers were already exonerated by the probe. Rather than keep debugging that path under a job time
limit, this script uses generate() directly, which is the path the probe proves works.

TWO DELIBERATE DIFFERENCES FROM THE FAILING ARM:
  - max_tokens is 8192, not 32768. A request for 32768 tokens against a server started with
    --max-model-len 32768 cannot fit a single prompt token and is rejected with HTTP 400; 8192 is inside the
    window and still long enough to observe the loop, which is what this arm is for.
  - the alias is passed explicitly to every call, because the server registers the Hugging Face id while our
    registry key is "qwen3.5-0.8b".

WHAT IT MEASURES: both channels per question, so lambda is computable, plus how often the model never emits an
answer at all -- the failure mode Takehi et al. describe and the one that makes the base arm interesting.

    python -u scripts/ws_arm.py --which base --limit 120 --max-tokens 8192 --concurrency 8
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import reasoning_client as rc  # noqa: E402
from run_experiment import load_dataset  # noqa: E402

MODELS = {
    "base": "Qwen/Qwen3.5-0.8B",
    "edited": "RikiyaT/Qwen3.5-0.8B-weight-space-programming",
}

_lock = threading.Lock()


def post(url, body, timeout=1800):
    import urllib.request
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def count_tokens(server_url, text, alias):
    """Exact token count for a string, via vLLM's /tokenize.

    THE REASON THIS EXISTS. reasoning_client.generate() streams, and under streaming the reasoner's `reasoning`
    field came back EMPTY on every trace of the first successful arm -- 120/120 gave reasoning_tokens=0 while a
    non-streaming request to the same server on the same question returned 1353 characters of reasoning. So the
    channel split is lost in the streaming path, not absent from the model. This arm therefore requests
    NON-STREAMING and counts each channel's tokens explicitly, which is also the only way to be sure the two
    numbers describe the two channels rather than a framing decision.
    """
    if not text:
        return 0
    d = post(server_url.rstrip("/") + "/tokenize",
             {"model": alias, "prompt": text, "add_special_tokens": False})
    return int(d.get("count") or 0)


def raw_generate(server_url, alias, question, max_tokens):
    """One non-streaming completion. Returns the two channels as token counts plus the text of each."""
    body = {"model": alias,
            "messages": [{"role": "user", "content": question}],
            "max_tokens": max_tokens, "temperature": 0.6}
    d = post(server_url.rstrip("/") + "/v1/chat/completions", body)
    msg = d["choices"][0]["message"]
    reasoning = msg.get("reasoning") or msg.get("reasoning_content") or ""
    content = msg.get("content") or ""
    return {
        "reasoning_text": reasoning,
        "content_text": content,
        "reasoning_tokens": count_tokens(server_url, reasoning, alias),
        "content_tokens": count_tokens(server_url, content, alias),
        "completion_tokens": (d.get("usage") or {}).get("completion_tokens") or 0,
        "prompt_tokens": (d.get("usage") or {}).get("prompt_tokens") or 0,
        "finish_reason": d["choices"][0].get("finish_reason"),
        "error": None,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", required=True, choices=sorted(MODELS))
    ap.add_argument("--server-url", required=True)
    ap.add_argument("--limit", type=int, default=120)
    ap.add_argument("--max-tokens", type=int, default=8192)
    ap.add_argument("--concurrency", type=int, default=8)
    ap.add_argument("--out", default=None)
    a = ap.parse_args()

    model = MODELS[a.which]
    out = Path(a.out or f"results/ws-{a.which}")
    out.mkdir(parents=True, exist_ok=True)
    gp = out / "generations.jsonl"
    gp.write_text("", encoding="utf-8")

    ds = load_dataset("math500")[: a.limit]
    print(f"  arm={a.which}  model={model}  questions={len(ds)}  max_tokens={a.max_tokens}", flush=True)

    done = [0]

    def one(item):
        i, q = item
        started = time.time()
        try:
            d = raw_generate(a.server_url, model, q["problem"], a.max_tokens)
        except Exception as e:                                   # noqa: BLE001
            d = {"error": f"{type(e).__name__}: {e}", "reasoning_tokens": 0, "content_tokens": 0,
                 "completion_tokens": 0, "content_text": ""}
        pred = (d.get("content_text") or "").strip()
        rec = {
            "id": q["id"], "level": q.get("level"), "subject": q.get("subject"),
            "dataset": "math500", "model": "qwen3.5-0.8b", "arm": a.which, "budget": -1,
            "prompt_tokens": d.get("prompt_tokens") or 0,
            "reasoning_tokens": d.get("reasoning_tokens") or 0,
            "content_tokens": d.get("content_tokens") or 0,
            "completion_tokens": d.get("completion_tokens") or 0,
            "finish_reason": d.get("finish_reason"),
            "gold": q.get("answer"), "prediction": pred,
            # NAIVE EXACT MATCH, KEPT ONLY SO THE RECORD IS SELF-CONTAINED. It read 0.0% on the first arm, which
            # is a grading artefact and not a model result: answers arrive in prose and LaTeX, so exact string
            # equality rejects nearly everything. Any quoted accuracy must come from the project's own grader.
            "correct_exact_match_only": pred == (q.get("answer") or "").strip(),
            "seconds": round(time.time() - started, 2),
            "error": d.get("error"),
        }
        with _lock:
            with gp.open("a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            done[0] += 1
            if done[0] % 20 == 0 or done[0] == len(ds):
                print(f"    {done[0]}/{len(ds)}", flush=True)
        return rec

    with ThreadPoolExecutor(max_workers=a.concurrency) as pool:
        recs = [r for r in pool.map(one, list(enumerate(ds))) if r]

    errs = [r for r in recs if r["error"]]
    ok = [r for r in recs if not r["error"]]
    print(f"\n  {'=' * 76}")
    print(f"  {a.which}: {len(ok)} usable, {len(errs)} failed")
    if errs:
        kinds = {}
        for r in errs:
            k = (r["error"] or "")[:60]
            kinds[k] = kinds.get(k, 0) + 1
        for k, v in sorted(kinds.items(), key=lambda x: -x[1])[:3]:
            print(f"    {v:>4}x {k}")
    if ok:
        rea = statistics.mean(r["reasoning_tokens"] for r in ok)
        ans = statistics.mean(r["content_tokens"] for r in ok)
        tot = statistics.mean(r["completion_tokens"] for r in ok)
        noans = sum(1 for r in ok if not r["content_tokens"]) / len(ok)
        nothink = sum(1 for r in ok if not r["reasoning_tokens"]) / len(ok)
        print(f"  reasoning/trace   {rea:,.0f}")
        print(f"  answer/trace      {ans:,.0f}")
        print(f"  total/trace       {tot:,.0f}")
        print(f"  lambda (ans/reas) {ans / rea if rea else float('nan'):.3f}")
        print(f"  traces with NO thinking  {nothink:.1%}")
        print(f"  traces with NO answer    {noans:.1%}")
        print("\n  ACCURACY IS NOT REPORTED HERE. Exact string match is meaningless for prose LaTeX answers;")
        print("  the project's grader (scripts/grading.py) must score these records before any number is quoted.")
    print(f"  {'=' * 76}")
    (out / "summary.json").write_text(json.dumps(
        {"arm": a.which, "model": model, "n": len(recs), "usable": len(ok), "failed": len(errs)},
        indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Test whether qwq-32b's long generations are genuine or degenerate repetition.

The first three MATH500 questions produced 2,493 / 3,669 / 20,675 completion tokens. A 20k-token
answer to a MATH500 problem is legitimate for a 32B long-thinking model, but it is also what a
repetition loop looks like from the token count alone, and the two have opposite implications:

  genuine  -> the arm is measuring what we want; it is just slow, and the plan's ETA is what it is
  degenerate -> the arm is producing garbage and any accuracy figure from it is meaningless

The test distinguishes them without waiting for the run: a repetition loop produces text with
extremely low distinct-n and long repeated n-grams, while genuine reasoning keeps introducing new
mathematical content. This checks the finished records' stored text if available, and otherwise
reports that the test needs the raw text.

It also measures the long-trace rate, which is the quantity that sets the ETA: if 20k-token
generations are 30% of questions rather than 3%, the plan is days long rather than hours.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def newest(fragment: str) -> Path | None:
    cands = [d for d in (ROOT / "results").iterdir()
             if d.is_dir() and fragment in d.name and not (d / "REJECTED.md").exists()]
    return max(cands, key=lambda d: d.stat().st_mtime) if cands else None


def repetition_score(text: str, n: int = 12) -> float:
    """Fraction of word n-grams that are duplicates. High = repetitive."""
    words = re.findall(r"\S+", text)
    if len(words) < n * 2:
        return 0.0
    grams = [tuple(words[i:i + n]) for i in range(len(words) - n)]
    counts = Counter(grams)
    dup = sum(c - 1 for c in counts.values() if c > 1)
    return dup / len(grams)


def distinct_ratio(text: str) -> float:
    words = re.findall(r"\S+", text)
    return len(set(words)) / len(words) if words else 0.0


def main():
    d = newest("greedy_qwq-32b_math500")
    if d is None:
        print("no qwq-32b greedy run found")
        return
    print(f"run: {d.name}\n")
    rows = [json.loads(l) for l in (d / "generations.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    print(f"{len(rows)} finished records\n")

    # Which text field does a record carry?
    keys = set()
    for r in rows:
        keys |= set(r.keys())
    text_fields = [k for k in ("output", "text", "completion", "response", "raw")
                   if k in keys]
    print(f"text-bearing fields available: {text_fields or 'NONE (only derived counts are stored)'}")

    print(f"\n  {'id':>6}{'tokens':>9}{'seconds':>9}{'tok/s':>8}")
    for r in rows:
        t = r.get("completion_tokens") or 0
        s = r.get("seconds") or 0
        print(f"  {str(r.get('id')):>6}{t:>9,}{s:>9.0f}{t / s if s else 0:>8.1f}")

    if text_fields:
        field = text_fields[0]
        print(f"\n=== repetition analysis on '{field}' ===")
        print(f"  {'id':>6}{'tokens':>9}{'distinct-word ratio':>22}{'dup 12-gram rate':>20}")
        for r in rows:
            txt = r.get(field) or ""
            if not txt:
                continue
            print(f"  {str(r.get('id')):>6}{r.get('completion_tokens') or 0:>9,}"
                  f"{distinct_ratio(txt):>22.3f}{repetition_score(txt):>20.3f}")
        print("\n  reading: a degenerate loop shows distinct-word ratio near 0 and a duplicate")
        print("  12-gram rate above ~0.3. Genuine reasoning stays above ~0.25 and below ~0.05.")
    else:
        print("\n  The records store only derived counts, so repetition cannot be tested from the")
        print("  log. To test it, capture one long generation's text directly:")
        print("    curl http://192.168.3.70:1236/v1/completions -d '{...}'  (with the same prompt)")
        print("  Or wait for the arm to finish and re-run one question with the text retained.")

    # The long-trace rate is what sets the ETA.
    toks = [r.get("completion_tokens") or 0 for r in rows]
    if toks:
        print(f"\n=== long-trace rate (this sets the ETA) ===")
        for threshold in (5000, 10000, 20000, 30000):
            k = sum(1 for t in toks if t > threshold)
            print(f"  over {threshold:>6,} tokens: {k}/{len(toks)} = {k / len(toks):.0%}")
        print(f"\n  the server's max_tokens is 32768, so a generation can run for ~10 minutes at")
        print(f"  the measured ~55 tok/s and then be cut off by the cap rather than by the model.")


if __name__ == "__main__":
    main()

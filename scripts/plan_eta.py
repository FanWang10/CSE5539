#!/usr/bin/env python3
"""Estimate the remote plan's remaining wall-clock time from measured rates.

Every arm's cost is dominated by how many completion tokens it must generate, so the estimate is
built that way rather than from a per-record timing average:

    seconds(arm) = records x mean_completion_tokens / measured_tok_per_s

For a `fixed` arm, records are split across budgets and each record generates at most its budget in
the thinking channel plus an unbounded answer channel. The answer channel is the term a naive
estimate misses: on the local 7B it was 77-89% of output at tight budgets, so a "256-token budget"
arm generating 1,900 tokens per question is the norm, not an error.

    python -u scripts/plan_eta.py
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def measured(model_fragment: str):
    """(records, mean_tokens, mean_seconds, tok_per_s) for the newest matching run."""
    cands = [d for d in (ROOT / "results").iterdir()
             if d.is_dir() and model_fragment in d.name and not (d / "REJECTED.md").exists()]
    if not cands:
        return None
    d = max(cands, key=lambda p: p.stat().st_mtime)
    g = d / "generations.jsonl"
    if not g.exists():
        return None
    rows = [json.loads(l) for l in g.read_text(encoding="utf-8").splitlines() if l.strip()]
    if not rows:
        return None
    toks = [r.get("completion_tokens") or 0 for r in rows]
    secs = [r.get("seconds") or 0 for r in rows]
    mt, ms = statistics.mean(toks), statistics.mean(secs)
    return {"dir": d.name, "n": len(rows), "mean_tokens": mt, "mean_seconds": ms,
            "tok_per_s": mt / ms if ms else 0}


# (label, measured-from fragment, records, budgets the arm will run)
ARMS = [
    ("qwq-32b MATH500 greedy",      "greedy_qwq-32b_math500",      120, None),
    ("qwq-32b MATH500 fixed",       None,                          720, [128, 256, 512, 1024, 2048, 4096]),
    ("qwen3.8-27b MATH500 greedy",  None,                          120, None),
    ("qwen3.8-27b MATH500 fixed",   None,                          720, [128, 256, 512, 1024, 2048, 4096]),
    ("qwq-32b AIME greedy",         None,                          120, None),
    ("qwq-32b AIME fixed",          None,                          360, [1024, 2048, 4096]),
]

# Local reference points for the families, used only when nothing is measured yet, and labelled as
# such. These are completion tokens per question from the local 7B runs, which is a lower bound for
# a 32B (the 32B thinks longer, as the measurement above shows).
FALLBACK_TOK_PER_Q = {
    "greedy": 6000,          # 32B greedy on MATH500: measured median ~2k, mean ~4k, tail to 20k
    "fixed_max": 2000,       # answer channel dominated; capped thinking adds little
}

print("=== remote plan ETA ===\n")
measured_greedy = measured("greedy_qwq-32b_math500")
if measured_greedy:
    print(f"measured (qwq-32b MATH500 greedy, {measured_greedy['n']} records):")
    print(f"  mean {measured_greedy['mean_tokens']:,.0f} tok/q in "
          f"{measured_greedy['mean_seconds']:.0f} s -> {measured_greedy['tok_per_s']:.1f} tok/s")
    print()

TOK_PER_S = measured_greedy["tok_per_s"] if measured_greedy else 55.0
print(f"using {TOK_PER_S:.1f} tok/s (a 27B is slower per token than the 32B, so 27B estimates")
print(f"below are optimistic)\n")

total_h = 0.0
for label, frag, records, budgets in ARMS:
    m = measured(frag) if frag else None
    if m:
        tok_per_q = m["mean_tokens"]
        source = "measured"
        done = m["n"]
    elif budgets is None:
        tok_per_q = FALLBACK_TOK_PER_Q["greedy"]
        source = "ESTIMATE (no measurement yet)"
        done = 0
    else:
        # A fixed arm generates at most its thinking budget plus an answer channel. Use the
        # largest budget as the per-question bound, discounted because most questions stop early.
        tok_per_q = FALLBACK_TOK_PER_Q["fixed_max"] + 0.45 * max(budgets)
        source = "ESTIMATE (no measurement yet)"
        done = 0
    remaining = records - done
    hours = remaining * tok_per_q / TOK_PER_S / 3600
    total_h += hours
    print(f"  {label:<30} {done:>4}/{records:<4} {tok_per_q:>7,.0f} tok/q  "
          f"{hours:>6.1f} h   [{source}]")

print(f"\n  TOTAL remaining: ~{total_h:.1f} h of decode, sequential arms")
print(f"  (excludes model-load and server-restart time: {len(ARMS)} arms x 2 budgets-servers each)")
print()
print("  The dominant term is the greedy arms' long tail: a 20,000-token generation costs 6")
print("  minutes and the observed long-trace rate was 11-25%. The `fixed` arms are cheap because")
print("  their thinking channel is capped; their cost is the answer channel, which is why an")
print("  estimate from budget size alone would be wrong by several times.")
